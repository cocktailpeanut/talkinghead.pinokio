import argparse
import io
import json
import logging
import wave
from http import HTTPStatus
from pathlib import Path
from threading import Lock
from urllib.parse import urlsplit

from ampixa_talkinghead import renderers
from ampixa_talkinghead.web.server import DemoHandler, DemoServer, STATIC_DIR
from sanotts import FrontendError, Synthesizer

from render_progress import FrameProgressJobManager, configure_frame_progress


VOICE = "heart-nano"
MAX_TEXT_LENGTH = 280
SAMPLE_AUDIO = '<div class="voices" id="voices"></div>'
VOICE_SECTION = '<div class="audio-row">'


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


class TalkingHeadHandler(DemoHandler):
    voice_lock = Lock()
    synthesizer = None

    def do_GET(self):
        if urlsplit(self.path).path == "/":
            self._send_bytes(self.server.page, "text/html; charset=utf-8")
        else:
            super().do_GET()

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
            with self.voice_lock:
                handler = type(self)
                if handler.synthesizer is None:
                    handler.synthesizer = Synthesizer(VOICE)
                result = handler.synthesizer.synthesize(text.strip())
            if not result.audio.size:
                raise ValueError("Enter some words for the voice to read.")
        except (ValueError, FrontendError) as error:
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
    if page.count(SAMPLE_AUDIO) != 1 or page.count(VOICE_SECTION) != 1:
        raise RuntimeError("The installed Ampixa page does not match the typed voice extension.")
    page = page.replace("<i>2</i>pick a voice", "<i>2</i>choose audio")
    page = page.replace(
        SAMPLE_AUDIO,
        '<p id="sampleAudioLabel" style="margin:0 0 8px;font:12px/1.5 var(--mono)">'
        'Sample recordings</p>\n'
        '<div class="voices" id="voices" role="group" aria-labelledby="sampleAudioLabel"></div>',
    )
    page = page.replace("use your own audio</span>", "upload a recording</span>")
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
