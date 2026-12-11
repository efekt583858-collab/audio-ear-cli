# audio-ear-cli

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

A hybrid **DSP telemetry + multimodal AI** command-line audio analyzer that genuinely listens to tracks—combining mathematical FFT/RMS/Mid-Side measurements and isolated forensic stems (<150 Hz low-end and Stereo Side L-R) with acoustic AI critique.

## Features

- **Ground-Truth DSP Telemetry:** Measures Integrated RMS (dBFS), Peak, Crest Factor, 6-band spectral energy distribution, Mid/Side stereo ratio, phase correlation (-1 to +1), high-frequency lossless shelf extension (>19 kHz), and abrupt energy surges/drops.
- **Forensic Stem Isolation:** Extracts temporary <150 Hz (Kick/808/Sub only) and Stereo Side (L-R) stems so the AI hears low-end masking and stereo tails in isolation.
- **A/B Reference Comparison (--ref):** Compares your mix or beat against a reference track with exact dB deltas across loudness, punch, stereo width, and frequency bands.
- **Batch Folder Analysis:** Pass an entire directory path to analyze every track inside sequentially.
- **Agent-Ready JSON Mode (--json):** Emits structured JSON to stdout (with logs routed to stderr) for AI coding agents and automated scripts.
- **Interactive Model Selection:** Automatically fetches available audio-capable Gemini models for your API key when --model is omitted.

## Installation Guides

### 1. Global CLI Command (audio-ear)
```bash
git clone https://github.com/efekt583858-collab/audio-ear-cli.git
cd audio-ear-cli
pip install --no-build-isolation -e .
```

### 2. Desktop Terminals (macOS & Linux)
```bash
# macOS (Homebrew)
brew install python ffmpeg

# Ubuntu / Debian
sudo apt update && sudo apt install -y python3 python3-pip ffmpeg

git clone https://github.com/efekt583858-collab/audio-ear-cli.git
cd audio-ear-cli
pip install -r requirements.txt
```

### 3. Windows (PowerShell / Windows Terminal)
```powershell
winget install Python.Python.3.12 Gyan.FFmpeg
git clone https://github.com/efekt583858-collab/audio-ear-cli.git
cd audio-ear-cli
pip install -r requirements.txt
```

### 4. Cloud Terminals (GitHub Codespaces & Google Cloud Shell)
```bash
sudo apt update && sudo apt install -y ffmpeg
git clone https://github.com/efekt583858-collab/audio-ear-cli.git
cd audio-ear-cli
pip install -r requirements.txt
export GEMINI_API_KEY="your_api_key_here"
```

### 5. Mobile Terminal (Android / Termux)
```bash
pkg update && pkg install -y python ffmpeg python-numpy git
git clone https://github.com/efekt583858-collab/audio-ear-cli.git
cd audio-ear-cli
pip install --no-build-isolation -e .
```

### 6. AI Coding Terminals (Claude Code / Gemini CLI)
```bash
audio-ear output.wav --model gemini-3.8-flash --json
```

## Usage

```bash
# Single track with interactive model picker
audio-ear track.flac --lang Turkish

# Analyze an entire folder of beats/tracks and export Markdown reports
audio-ear ./my_beats_folder --model gemini-3.8-flash --save

# A/B compare your beat/mix against a reference track
audio-ear my_beat.wav --ref reference_track.flac --save

# Structured JSON output for scripts and AI agents
audio-ear track.mp3 --json
```

## Sample Output

```text
=== TARGET TRACK DSP (sample_track.flac) ===
Duration: 02:00 | Integrated RMS: -12.6 dBFS | Peak: -0.3 dBFS | Crest Factor: 12.3 dB
Stereo Side/Mid Ratio: -5.2 dB | Phase Correlation: 0.54 (-1=out-of-phase, +1=mono)
High-Freq Extension: Full extension above 19 kHz (-16.0 dB roll-off; genuine high-frequency content)
6-Band Spectral Energy Share:
  - Sub (20-60 Hz): 27.7% (-5.6 dB rel)
  - Bass (60-250 Hz): 50.4% (-3.0 dB rel)
  - Low-Mid (250-500 Hz): 9.0% (-10.5 dB rel)
  - Mid (500 Hz-2 kHz): 8.1% (-10.9 dB rel)
  - High-Mid (2-6 kHz): 3.0% (-15.2 dB rel)
  - Air/Highs (6-20 kHz): 1.8% (-17.5 dB rel)
Detected Dynamic Surges / Drops: 00:10 (+4.9 dB surge), 00:24 (+2.2 dB surge), 00:26 (+5.6 dB surge)
```

## CLI Flags

- --ref <path>: Reference track for A/B comparison.
- --focus <text>: Custom engineering focus area.
- --lang <language>: Output language (default: English).
- --model <name>: Skip interactive menu and use a specific Gemini model.
- --no-stems: Skip <150 Hz and Stereo Side stem extraction for faster runs.
- --json: Output structured JSON to stdout.
- --save: Export measured DSP telemetry and AI critique to analysis_<track>.md (or .json with --json).

## License

This project is licensed under the [MIT License](LICENSE).
