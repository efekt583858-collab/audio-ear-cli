# audio-ear-cli

A hybrid **DSP telemetry + multimodal AI** command-line audio analyzer that genuinely listens to tracks—combining mathematical FFT/RMS/Mid-Side measurements and isolated forensic stems (`<150 Hz` low-end and `Stereo Side L-R`) with acoustic AI critique.

## Features

- **Ground-Truth DSP Telemetry:** Measures Integrated RMS (`dBFS`), Peak, Crest Factor, 6-band spectral energy distribution, Mid/Side stereo ratio, phase correlation (`-1` to `+1`), high-frequency lossless shelf extension (`>19 kHz`), and abrupt energy surges/drops.
- **Forensic Stem Isolation:** Extracts temporary `<150 Hz` (Kick/808/Sub only) and `Stereo Side (L-R)` stems so the AI hears low-end masking and stereo tails in isolation.
- **A/B Reference Comparison (`--ref`):** Compares your mix or beat against a reference track with exact dB deltas across loudness, punch, stereo width, and frequency bands.
- **Interactive Model Selection:** Automatically lists available audio-capable Gemini models for your API key when `--model` is omitted.

## Installation Guides

### 1. Desktop Terminals (macOS & Linux)
```bash
# macOS (Homebrew)
brew install python ffmpeg

# Ubuntu / Debian
sudo apt update && sudo apt install -y python3 python3-pip ffmpeg

# Clone & install
git clone [https://github.com/efekt583858-collab/audio-ear-cli.git](https://github.com/efekt583858-collab/audio-ear-cli.git)
cd audio-ear-cli
pip install -r requirements.txt
```

### 2. Windows (PowerShell / Windows Terminal)
```powershell
winget install Python.Python.3.12 Gyan.FFmpeg
git clone [https://github.com/efekt583858-collab/audio-ear-cli.git](https://github.com/efekt583858-collab/audio-ear-cli.git)
cd audio-ear-cli
pip install -r requirements.txt
```

### 3. Cloud Terminals (GitHub Codespaces & Google Cloud Shell)
Run directly in the browser with zero local setup:
```bash
sudo apt update && sudo apt install -y ffmpeg
git clone [https://github.com/efekt583858-collab/audio-ear-cli.git](https://github.com/efekt583858-collab/audio-ear-cli.git)
cd audio-ear-cli
pip install -r requirements.txt
export GEMINI_API_KEY="your_api_key_here"
```

### 4. Mobile Terminal (Android / Termux)
```bash
pkg update && pkg install -y python ffmpeg python-numpy git
git clone [https://github.com/efekt583858-collab/audio-ear-cli.git](https://github.com/efekt583858-collab/audio-ear-cli.git)
cd audio-ear-cli
pip install -r requirements.txt
```

### 5. AI Coding Terminals (Claude Code / Gemini CLI)
Give terminal AI agents forensic hearing capabilities during audio/DSP or game-audio workflows:
```bash
# Example prompt inside Claude Code or any agentic CLI:
# "Run python listen.py output.wav --save and fix the low-end muddiness reported in analysis_output.md"
python listen.py output.wav --model gemini-3.8-flash --save
```

## Usage

```bash
# Interactive model selection
python listen.py track.flac --lang Turkish

# A/B compare your beat/mix against a reference track & export Markdown report
python listen.py my_beat.wav --ref reference_track.flac --save

# Target a specific mix issue
python listen.py track.mp3 --model gemini-3.8-flash --focus "kick and 808 phase masking"
```

## CLI Flags

- `--ref <path>`: Reference track for A/B comparison.
- `--focus <text>`: Custom engineering focus area.
- `--lang <language>`: Output language (default: `English`).
- `--model <name>`: Skip interactive menu and use a specific Gemini model.
- `--no-stems`: Skip `<150 Hz` and `Stereo Side` stem extraction for faster runs.
- `--save`: Export measured DSP telemetry and AI critique to `analysis_<track>.md`.
