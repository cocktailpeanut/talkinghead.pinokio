import argparse
import io
import json
import logging
import wave
from http import HTTPStatus
from pathlib import Path
from threading import Lock
from urllib.parse import urlsplit

import numpy as np
import onnxruntime as ort
from ampixa_talkinghead import renderers
from ampixa_talkinghead.web.server import DemoHandler, DemoServer, STATIC_DIR
from huggingface_hub import hf_hub_download
from sanotts import FrontendError, SynthesisResult, Synthesizer
from sanotts.frontend import load_phoneme_table
from sanotts.piper_g2p import PiperG2PError, english_text_to_phoneme_ids

from render_progress import FrameProgressJobManager, configure_frame_progress


MALE_VOICE_MODEL = "en/en_US/libritts/high/en_US-libritts-high.onnx"
MALE_VOICE_REVISION = "7d1912925c997866f80a3948d2122926c87a6058"
MALE_VOICE_SPEAKER = "p4535"  # LibriTTS speaker 4535.
MAX_TEXT_LENGTH = 280
VOICES = ("female", "male")
VOICE_PREVIEWS = {
    f"/voice-previews/{voice}.wav": Path(__file__).with_name("voice_previews") / f"{voice}.wav"
    for voice in VOICES
}
VOICE_SECTION = '<div class="audio-row">'
VOICE_BUTTON_LABEL = 'b.textContent = `▶ ${item.label}`;'
CLEAR_AUDIO_EXAMPLE = "pressed($('voices'), null); checkRadio('audio_example', null);"


def configure_coreml_warp():
    if not renderers.apple_silicon() or renderers._device_name() != "Apple M1 Max":
        return

    # The pinned Ampixa renderer hardcodes ALL for the warp model.
    load_coreml_model = renderers._CoreMLModel

    def load_model(path, compute_units):
        if compute_units == "ALL" and Path(path).name == "warp.mlpackage":
            try:
                model = load_coreml_model(path, "CPU_AND_GPU")
            except RuntimeError as error:
                logging.warning("Core ML warp could not load on CPU_AND_GPU. Retrying with ALL. %s", error)
            else:
                logging.info("Core ML warp on CPU_AND_GPU (Apple M1 Max)")
                return model
        return load_coreml_model(path, compute_units)

    renderers._CoreMLModel = load_model


class MaleSynthesizer:
    def __init__(self):
        repo = "rhasspy/piper-voices"
        config_path = Path(hf_hub_download(repo, f"{MALE_VOICE_MODEL}.json", revision=MALE_VOICE_REVISION))
        model_path = hf_hub_download(repo, MALE_VOICE_MODEL, revision=MALE_VOICE_REVISION)
        config = json.loads(config_path.read_text(encoding="utf-8"))
        self.phoneme_table = load_phoneme_table(config_path)
        self.sample_rate = config["audio"]["sample_rate"]
        self.speaker = np.array([config["speaker_id_map"][MALE_VOICE_SPEAKER]], dtype=np.int64)
        inference = config["inference"]
        self.scales = np.array([inference[key] for key in ("noise_scale", "length_scale", "noise_w")], dtype=np.float32)
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        self.session = ort.InferenceSession(model_path, sess_options=options, providers=["CPUExecutionProvider"])

    def synthesize(self, text):
        phonemes, _ = english_text_to_phoneme_ids(text, self.phoneme_table)
        audio, = self.session.run(None, {
            "input": phonemes[None, :],
            "input_lengths": np.array([phonemes.size], dtype=np.int64),
            "scales": self.scales,
            "sid": self.speaker,
        })
        return SynthesisResult(audio=audio.reshape(-1), sample_rate=self.sample_rate)


class TalkingHeadHandler(DemoHandler):
    voice_lock = Lock()
    synthesizers = {}

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/":
            self._send_bytes(self.server.page, "text/html; charset=utf-8")
        elif path in VOICE_PREVIEWS:
            self._send_file(VOICE_PREVIEWS[path], "audio/wav")
        else:
            super().do_GET()

    def _input_or_example(self, fields, upload_name, example_name, example_kind, limit, allowed_suffixes):
        upload = fields.get(upload_name, {})
        if example_kind == "audio" and not (upload.get("data") and upload.get("filename")):
            voice = self._text(fields, example_name)
            if voice in VOICES:
                return {"path": VOICE_PREVIEWS[f"/voice-previews/{voice}.wav"], "suffix": ".wav"}
        return super()._input_or_example(fields, upload_name, example_name, example_kind, limit, allowed_suffixes)

    def do_POST(self):
        if urlsplit(self.path).path != "/api/voice":
            super().do_POST()
            return

        try:
            if self.headers.get_content_type() != "application/json":
                raise ValueError("Send a JSON object with a text field.")
            length = int(self.headers.get("Content-Length", 0))
            if not 0 < length <= 4096:
                raise ValueError("The voice request must be between 1 and 4096 bytes.")
            request = json.loads(self.rfile.read(length))
            text = request.get("text") if isinstance(request, dict) else None
            if not isinstance(text, str) or not 0 < len(text.strip()) <= MAX_TEXT_LENGTH:
                raise ValueError(f"Enter 1–{MAX_TEXT_LENGTH} characters of English text.")
            voice = request.get("voice", "female")
            if voice not in VOICES:
                raise ValueError('Choose "female" or "male" for voice.')
            with self.voice_lock:
                if voice not in self.synthesizers:
                    self.synthesizers[voice] = MaleSynthesizer() if voice == "male" else Synthesizer("heart-nano")
                result = self.synthesizers[voice].synthesize(text.strip())
            if not result.audio.size:
                raise ValueError("Enter some words for the voice to read.")
        except (ValueError, FrontendError, PiperG2PError) as error:
            self._send_json({"error": str(error)}, HTTPStatus.BAD_REQUEST)
            return
        except Exception:
            logging.exception("Voice generation failed")
            self._send_json(
                {"error": "Could not generate speech. See the Pinokio terminal for details."},
                HTTPStatus.INTERNAL_SERVER_ERROR,
            )
            return

        audio = io.BytesIO()
        with wave.open(audio, "wb") as output:
            output.setnchannels(1)
            output.setsampwidth(2)
            output.setframerate(result.sample_rate)
            output.writeframes((result.audio.clip(-1, 1) * 32767).astype("<i2").tobytes())
        self._send_bytes(audio.getvalue(), "audio/wav")


def main():
    parser = argparse.ArgumentParser(description="Run Talking Head on this computer.")
    parser.add_argument("--port", type=int, default=0, help="Local HTTP port (0 picks a free port)")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    configure_coreml_warp()
    configure_frame_progress()

    page = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    if (
        page.count(VOICE_SECTION) != 1
        or page.count(VOICE_BUTTON_LABEL) != 1
        or page.count(CLEAR_AUDIO_EXAMPLE) != 2
        or page.count(".then(renderExamples)") != 1
    ):
        raise RuntimeError("The installed Ampixa page does not match the typed voice extension.")
    presets = [
        {"id": voice, "label": f"English · {voice}", "url": f"/voice-previews/{voice}.wav"}
        for voice in VOICES
    ]
    page = page.replace(
        ".then(renderExamples)",
        f".then(data => renderExamples({{...data, audio: {json.dumps(presets)}}}))",
    )
    page = page.replace(VOICE_BUTTON_LABEL, f"b.value = item.id; {VOICE_BUTTON_LABEL}")
    # Keep the voice picked while uploaded, recorded, or generated audio replaces its preview.
    page = page.replace(CLEAR_AUDIO_EXAMPLE, "checkRadio('audio_example', null);")
    page = page.replace(
        "Runs on this machine with the native model: real time on Apple silicon and NVIDIA GPUs. "
        "Nothing leaves your computer.",
        "Speech and video are generated on this computer.",
    )
    page = page.replace(
        "setTimeout(() => pollJob(jobId), 1000)",
        "setTimeout(() => pollJob(jobId), job.frames_total - job.frames_rendered <= 12 ? 50 : 250)",
    )
    voice = Path(__file__).with_name("voice.html").read_text(encoding="utf-8")
    with DemoServer(("127.0.0.1", args.port), FrameProgressJobManager()) as server:
        server.page = page.replace(VOICE_SECTION, voice + VOICE_SECTION).encode("utf-8")
        server.RequestHandlerClass = TalkingHeadHandler
        logging.info("Talking Head is ready at http://127.0.0.1:%d", server.server_port)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
