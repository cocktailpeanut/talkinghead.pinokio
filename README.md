# Talking Head for Pinokio

[![Install with Pinokio](https://badges.pinokio.co/install.svg)](https://pinokio.co/resolve?url=https://github.com/cocktailpeanut/talkinghead.pinokio)

Turn a portrait and speech into a lip-synced MP4. This launcher runs the [Ampixa Talking Head server](https://github.com/Ampixa/talkinghead) on `127.0.0.1` and adds local English text-to-speech with [sanoTTS heart-nano](https://github.com/Ampixa/sanoTTS) and [Piper LibriTTS](https://huggingface.co/rhasspy/piper-voices/blob/main/en/en_US/libritts/high/MODEL_CARD).

## Use in Pinokio

1. Click **Install**, then **Start**. Pinokio displays the local address under **Open Web UI**.
2. Pick or upload a portrait. Under **Choose audio**, select a sample recording, upload a recording, or record with your microphone. To generate speech, enter English under **Type what it should say**, choose a female or male voice under **Voice for typed text**, and click **generate speech**.
3. Click **make it talk**, then play or download the MP4.

The first use of each model may need internet access to download weights. Speech generation and video rendering run locally. Apple silicon uses Ampixa’s native Core ML path. On NVIDIA Windows and Linux systems, the launcher uses Pinokio’s GPU and driver detection to select a CUDA PyTorch build and checks that CUDA runs. Other configurations use PyTorch with CPU rendering available. Python 3.10 or newer and FFmpeg are supplied by Pinokio.

**Update** pulls the launcher’s tracked Git branch. Restart the app to load the updated code. **Reset** removes the project’s Python environment. Model caches are kept for the next install.

End-to-end rendering was tested on an Apple M1 Max and on Windows with an NVIDIA RTX A4500 using CUDA 13.0. Linux and CUDA 12.8 were checked for configuration selection.

## Local HTTP API

Use the address shown by Pinokio in place of `http://127.0.0.1:8000` in these examples. The same job API accepts image and audio file uploads as `face` and `audio`. `GET /api/examples` lists the bundled sample IDs.

| Request | Result |
|---|---|
| `POST /api/voice` | With JSON `{"text":"Hello from Talking Head.","voice":"male"}`, returns a WAV. Text is limited to 280 characters. Use `"female"` or omit `voice` for the default voice. |
| `POST /api/jobs` | With multipart `face` or `face_example` and `audio` or `audio_example`, queues a render. Reply includes the job ID. One render can run at a time. |
| `GET /api/jobs/current` | Reports the current job ID, status, and progress. |
| `GET /api/result` | Downloads the latest completed MP4. |

### JavaScript

Run in the browser console on the app page.

```javascript
const voice = await fetch('/api/voice', {
  method: 'POST',
  headers: {'Content-Type': 'application/json'},
  body: JSON.stringify({text: 'Hello from Talking Head.'}),
});
if (!voice.ok) throw new Error(await voice.text());
const form = new FormData();
form.set('face_example', 'face08');
form.set('audio', await voice.blob(), 'voice.wav');
const render = await fetch('/api/jobs', {method: 'POST', body: form});
if (!render.ok) throw new Error(await render.text());
console.log(await render.json());
```

### Python

This example uses `requests`.

```python
import requests

base = "http://127.0.0.1:8000"
voice = requests.post(f"{base}/api/voice", json={"text": "Hello from Talking Head."}, timeout=60)
voice.raise_for_status()
job = requests.post(
    f"{base}/api/jobs",
    data={"face_example": "face08"},
    files={"audio": ("voice.wav", voice.content, "audio/wav")},
    timeout=10,
)
job.raise_for_status()
print(job.json())
```

### curl

```sh
base=http://127.0.0.1:8000
curl -fsS "$base/api/voice" -H 'Content-Type: application/json' \
  -d '{"text":"Hello from Talking Head."}' -o voice.wav
curl -fsS "$base/api/jobs" -F face_example=face08 -F audio=@voice.wav
curl -fsS "$base/api/jobs/current"
# When the job reports complete:
curl -fsS "$base/api/result" -o talking-head.mp4
```

## License

Apache-2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE) for the launcher icon credit.
