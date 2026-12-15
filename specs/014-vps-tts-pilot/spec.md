# VPS speech synthesis pilot

Evaluate a CPU speech engine for natural Spanish replies shared by desktop and
future mobile clients. Compare voices using fixed synthetic replies before
adding a production synthesis endpoint.

- **FR-001** Generate Spanish WAV samples on the VPS without calling a hosted
  synthesis API or spending provider credits.
- **FR-002** Compare startup time, request time and peak resident memory with the
  same voices, phrases and CPU allocation. Save the measurements and audio for
  listening tests.
- **FR-003** Run the pilot in a separate environment, with no listener or
  application wiring. Keep model weights, output and local reports out of Git.

## Setup

The pilot lives at `/opt/mole-tts-pilot`. Python 3.12.3 runs
[`kokoro-onnx==0.6.1`](https://pypi.org/project/kokoro-onnx/0.6.1/) in `.venv`
with ONNX Runtime 1.32.0. Use the three files from the upstream
[model release](https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.1)
under `models/`. Verify the downloads with `sha256sum` before running them.

```text
beb0d1848dee9a49da392cc3df26958d46cfa35d321edf434f52949153f0df3a  kokoro-v1.0.onnx
ae315a79b623f244700e4afb9246c46a26066782e049ba174bf3ba433970ee9c  kokoro-v1.0.int8.onnx
bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d  voices-v1.0.bin
```

Copy `scripts/tts_pilot.py` to the pilot directory. From that directory, run each
variant sequentially as the unprivileged user with write access to `output/`.
Choose two CPU IDs from the server's allowed affinity list.

```bash
taskset -c 0,1 .venv/bin/python tts_pilot.py --precision fp32
taskset -c 0,1 .venv/bin/python tts_pilot.py --precision int8
```

## Results

The 2026-12-14 run used two of the six vCPUs on the AMD EPYC-Milan VPS, with
FastAPI active and the OpenClaw container healthy afterward. Each run generated
15 clips and grouped them into three mono 24 kHz, 16-bit PCM WAV files, one per
voice. The per-phrase timings and texts are in `output/kokoro-*.json`.

| Variant | Model load | First phrase after load | Warm median | Slowest phrase | Peak RSS |
| --- | ---: | ---: | ---: | ---: | ---: |
| FP32 | 0.724 s | 0.577 s | 0.887 s | 1.436 s | 570.2 MiB |
| INT8 | 0.775 s | 1.253 s | 2.171 s | 3.665 s | 421.9 MiB |

These are offline synthesis times, excluding network and playback. FP32 is the
recommended starting point on this VPS because it produces replies faster while
remaining within the measured memory headroom. The selection among `ef_dora`,
`em_alex` and `em_santa` depends on a listening comparison for pronunciation,
accent and naturalness. Measure concurrency and live response latency in a
separate production integration.
