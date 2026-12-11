# audio-ear-cli

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

A hybrid **DSP telemetry + multimodal AI** command-line audio analyzer that genuinely listens to tracks—combining EBU R128 LUFS/True Peak, FFT spectral balance, BPM/Key detection, section-by-section dynamics, and isolated forensic stems (<150 Hz low-end and Stereo Side L-R) with perspective-driven AI critique.

## Features

- **Review Perspectives / Lenses (--mode):** Choose how the AI critiques your audio interactively or via CLI: mix (EQ & separation), master (EBU R128 loudness & mono safety), beat (kick/808 tuning & drop bounce), game (loop continuity & SFX headroom), or listener (vibe & lossless check).
- **Ground-Truth DSP Telemetry:** Measures Integrated LUFS, Loudness Range (LRA), True Peak (dBTP), RMS, Crest Factor, estimated BPM & Musical Key, 6-band ASCII spectral energy bars, Mid/Side phase correlation, lossless high-frequency extension (>19 kHz), and section-by-section dynamics.
- **Forensic Stem Isolation:** Extracts temporary <150 Hz (Kick/808/Sub only) and Stereo Side (L-R) stems so the AI hears low-end masking and stereo tails in isolation.
- **A/B Reference & Version Diff (--ref / --diff):** Compare against a commercial reference track or audit v1 vs. v2 mix improvements and regressions with --diff.
- **Custom Rules (--rules) & Agent JSON (--json):** Inject custom .md/.txt review rules or emit structured JSON to stdout for AI coding agents.
- **Batch Folder Analysis:** Pass a directory path to analyze every track inside sequentially.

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
audio-ear output.wav --mode game --model gemini-3.8-flash --json
```

## Usage

```bash
# Interactive model & review lens picker
audio-ear track.flac --lang Turkish

# Beatmaker audit focused on 808/kick & drop bounce
audio-ear my_beat.wav --mode beat --lang Turkish --save

# Version progression check (v2 vs v1)
audio-ear beat_v2.wav --ref beat_v1.wav --diff --save

# Batch analyze an entire folder with custom rules
audio-ear ./beats_folder --rules my_rules.md --save
```

## Sample Output

```text
=== TARGET TRACK DSP (sample_track.flac) ===
Duration: 02:00 | Est. BPM: 132.0 | Est. Key: F Minor (conf: 0.84)
Integrated LUFS: -12.4 LUFS | LRA: 6.1 LU | True Peak: -0.2 dBTP | RMS: -12.6 dBFS | Crest Factor: 12.3 dB
Stereo Side/Mid Ratio: -5.2 dB | Phase Correlation: 0.54 (-1=out-of-phase, +1=mono)
High-Freq Extension: Full extension above 19 kHz (-16.0 dB roll-off; genuine high-frequency content)
6-Band Spectral Energy Share:
  Sub (20-60 Hz)        [█████████░░░░░░░░░░░]  27.7% ( -5.6 dB)
  Bass (60-250 Hz)      [████████████████░░░░]  50.4% ( -3.0 dB)
  Low-Mid (250-500 Hz)  [███░░░░░░░░░░░░░░░░░]   9.0% (-10.5 dB)
  Mid (500 Hz-2 kHz)    [███░░░░░░░░░░░░░░░░░]   8.1% (-10.9 dB)
  High-Mid (2-6 kHz)    [█░░░░░░░░░░░░░░░░░░░]   3.0% (-15.2 dB)
  Air/Highs (6-20 kHz)  [█░░░░░░░░░░░░░░░░░░░]   1.8% (-17.5 dB)
Section-by-Section Dynamics:
  - 00:00-00:26 [Low/Breakdown]: RMS -18.4 dBFS | <250Hz 61%
  - 00:26-01:06 [High/Drop]: RMS -11.3 dBFS | <250Hz 81%
  - 01:06-01:20 [Low/Breakdown]: RMS -16.8 dBFS | <250Hz 54%
  - 01:20-02:00 [High/Drop]: RMS -11.5 dBFS | <250Hz 80%
```

## CLI Flags

- --mode <lens>: Review perspective (mix, master, beat, game, listener).
- --ref <path>: Reference track (or earlier mix version when used with --diff).
- --diff: Compare target as a newer version against --ref (v1 -> v2 progression).
- --rules <path>: Custom .md/.txt rules file injected into the review prompt.
- --focus <text>: Specific engineering focus area.
- --lang <language>: Output language (default: English).
- --model <name>: Skip interactive model menu and use a specific Gemini model.
- --no-stems: Skip <150 Hz and Stereo Side stem isolation for faster runs.
- --json: Output structured JSON to stdout.
- --save: Export measured DSP telemetry and AI critique to analysis_<track>.md (or .json with --json).

## License

This project is licensed under the [MIT License](LICENSE).
