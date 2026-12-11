# audio-ear-cli

A hybrid **DSP telemetry + multimodal AI** command-line audio analyzer that genuinely listens to tracks—combining mathematical FFT/RMS/Mid-Side measurements and isolated forensic stems (<150 Hz low-end and Stereo Side L-R) with acoustic AI critique.

## Features

- **Ground-Truth DSP Telemetry:** Measures Integrated RMS (dBFS), Peak, Crest Factor, 6-band spectral energy distribution, Mid/Side stereo ratio, phase correlation (-1 to +1), high-frequency lossless shelf extension (>19 kHz), and abrupt energy surges/drops.
- **Forensic Stem Isolation:** Extracts temporary <150 Hz (Kick/808/Sub only) and Stereo Side (L-R) stems so the AI hears low-end masking and stereo tails in isolation.
- **A/B Reference Comparison (--ref):** Compares your mix or beat against a reference track with exact dB deltas across loudness, punch, stereo width, and frequency bands.
- **Interactive Model Selection:** Automatically lists available audio-capable Gemini models for your API key when --model is omitted.

## Requirements

- Python 3.10+
- ffmpeg installed and available in PATH
- A Gemini API Key (GEMINI_API_KEY)

## Installation

```bash
git clone [https://github.com/efekt583858-collab/audio-ear-cli.git](https://github.com/efekt583858-collab/audio-ear-cli.git)
cd audio-ear-cli
pip install -r requirements.txt
```

On Termux/Android: `pkg install python ffmpeg python-numpy -y`

## Usage

```bash
python listen.py track.flac --lang Turkish
python listen.py my_beat.wav --ref reference_track.flac --save
python listen.py track.mp3 --model gemini-3.8-flash --focus "kick and 808 phase masking"
```
