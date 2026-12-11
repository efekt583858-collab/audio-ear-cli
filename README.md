# audio-ear-cli

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue.svg)
![FFmpeg](https://img.shields.io/badge/DSP-FFmpeg%20%2B%20NumPy-orange.svg)

A hybrid **DSP telemetry + multimodal AI** command-line forensic audio analyzer that genuinely listens to tracks—combining EBU R128 loudness, phase-locked BPM/Key detection, section-by-section spectral dynamics, and isolated forensic stems (<150 Hz low-end and Stereo Side L-R) with perspective-driven engineering critique.

> **Why audio-ear-cli?** Standard AI audio wrappers guess numbers and miss low-end masking. audio-ear first extracts ground-truth DSP metrics via ffmpeg + numpy, isolates the <150 Hz sub channel and L-R stereo side channel, and feeds all streams together to Gemini so every timestamped fix is anchored in real measurements.

## Real-World Example Output

```text
=== TARGET TRACK DSP (#işbirliği - Yung Ouzo.flac) ===
Duration: 01:59 | Est. BPM: 144.9 | Est. Key: C# Major (conf: 0.43)
Integrated LUFS: -10.3 LUFS | LRA: 9.6 LU | True Peak: 1.1 dBTP | RMS: -12.6 dBFS | Crest Factor: 12.3 dB
Stereo Side/Mid Ratio: -5.2 dB | Phase Correlation: 0.54 (-1=out-of-phase, +1=mono)
High-Freq Extension: Full extension above 19 kHz (-16.0 dB roll-off; genuine high-frequency content)
6-Band Spectral Energy Share:
  Sub (20-60 Hz)        [█████████░░░░░░░░░░░]  27.7% ( -5.6 dB)
  Bass (60-250 Hz)      [████████████████░░░░]  50.4% ( -3.0 dB)
  Low-Mid (250-500 Hz)  [███░░░░░░░░░░░░░░░░░]   9.0% (-10.4 dB)
  Mid (500 Hz-2 kHz)    [███░░░░░░░░░░░░░░░░░]   8.1% (-10.9 dB)
  High-Mid (2-6 kHz)    [█░░░░░░░░░░░░░░░░░░░]   3.0% (-15.3 dB)
  Air/Highs (6-20 kHz)  [█░░░░░░░░░░░░░░░░░░░]   1.8% (-17.5 dB)
Section-by-Section Dynamics:
  - 00:00-00:10 [Low/Breakdown]: RMS -24.6 dBFS | <250Hz 2%
  - 00:10-00:24 [Low/Breakdown]: RMS -19.1 dBFS | <250Hz 18%
  - 00:24-01:59 [Mid/Groove]: RMS -11.8 dBFS | <250Hz 84%
Detected Dynamic Surges / Drops: 00:10 (+4.9 dB surge -> -21.4 dBFS), 00:24 (+2.2 dB surge -> -17.1 dBFS), 00:26 (+5.6 dB surge -> -11.6 dBFS)
```

**Sample AI Forensic Breakdown:**
- **Loudness & Headroom (-10.3 LUFS / +1.1 dBTP):** Competitive club loudness with 9.6 LU dynamic range; pulling the master limiter ceiling down to -1.0 dBTP prevents inter-sample clipping during lossy streaming transcoding.
- **Low-End Balance (27.7% Sub / 50.4% Bass):** Well-proportioned trap low-end where 60-250 Hz punch leads over 20-60 Hz sub energy, keeping kick and 808 harmonics articulate across both headphones and small speakers.
- **Stereo Imaging & Drop Arc (-5.2 dB Side/Mid | 0.54 Phase):** Wide spatial spread on melodic layers while keeping low-end energy anchored, with clean dynamic surges at 00:10 and 00:24-00:26 framing the main drop.

---

## Core Features

- **5 Review Perspectives / Lenses (--mode):** Choose how the AI critiques your audio interactively or via CLI:
  - mix — Instrument separation, EQ masking, vocal placement, and stereo width.
  - master — EBU R128 loudness targets, True Peak ceiling safety, limiter health, and mono compatibility.
  - beat — Kick/808 tuning & phase, drop bounce, groove, and vocal pockets.
  - game — Seamless loop boundaries, SFX midrange headroom, and mobile speaker translation.
  - listener — Jargon-free sonic atmosphere, emotional transitions, and lossless quality verification.
- **Ground-Truth DSP Engine:** Measures Integrated LUFS, Loudness Range (LRA), True Peak (dBTP), RMS, Crest Factor, phase-locked beat-grid BPM, Krumhansl-Schmuckler Musical Key, 6-band ASCII spectral bars, Mid/Side phase correlation, lossless high-frequency extension (>19 kHz), and section-by-section dynamics.
- **Forensic Stem Isolation:** Extracts temporary <150 Hz (Kick/808/Sub only) and Stereo Side (L-R) streams so the AI hears low-end masking and reverb tails in isolation.
- **Smart Upload Optimization:** Automatically prepares lightweight 128k temporary streams for API transport so large .flac and .wav masters upload fast without timeouts while local DSP runs on the full lossless file.
- **A/B Reference & Version Diff (--ref / --diff):** Benchmark against commercial reference tracks or audit v1 -> v2 mix improvements and regressions with --diff.
- **Custom Rules (--rules), Batch Folders & Agent JSON (--json):** Inject custom .md/.txt review checklists, scan entire directories, or emit structured JSON for AI coding agents.

---

## Installation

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
pip install --no-build-isolation -e .
```

### 3. Windows (PowerShell / Windows Terminal)
```powershell
winget install Python.Python.3.12 Gyan.FFmpeg
git clone https://github.com/efekt583858-collab/audio-ear-cli.git
cd audio-ear-cli
pip install --no-build-isolation -e .
```

### 4. Mobile Terminal (Android / Termux)
```bash
pkg update && pkg install -y python ffmpeg python-numpy git
git clone https://github.com/efekt583858-collab/audio-ear-cli.git
cd audio-ear-cli
pip install --no-build-isolation -e .
```

### 5. AI Coding Terminals (Claude Code / Gemini CLI)
```bash
export GEMINI_API_KEY="your_api_key_here"
audio-ear output.wav --mode game --model gemini-3.8-flash --json
```

---

## Usage Examples

```bash
# Interactive model & review lens picker
audio-ear track.flac --lang Turkish

# Beatmaker audit focused on 808/kick & drop bounce (exports Markdown report)
audio-ear my_beat.wav --mode beat --save

# Version progression audit (compare v2 mix against v1)
audio-ear beat_v2.wav --ref beat_v1.wav --diff --mode beat

# Commercial A/B reference comparison
audio-ear my_master.wav --ref reference_track.flac --mode master

# Batch analyze an entire folder with custom rules
audio-ear ./beats_folder --rules my_rules.md --save
```

## CLI Flags

| Flag | Description |
| :--- | :--- |
| --mode <lens> | Review perspective: mix, master, beat, game, or listener. |
| --ref <path> | Reference track (or earlier mix version when paired with --diff). |
| --diff | Compare target as a newer version against --ref (v1 -> v2 progression). |
| --rules <path> | Path to a custom .md/.txt checklist injected into the prompt. |
| --focus <text> | Specific engineering focus area (e.g., "kick/808 phase and vocal pocket"). |
| --lang <language> | Output language for the analysis (default: English). |
| --model <name> | Skip interactive model menu and use a specific Gemini model. |
| --no-stems | Skip <150 Hz and Stereo Side stem isolation for faster runs. |
| --json | Emit structured JSON to stdout (ideal for AI agents and scripts). |
| --save | Save DSP telemetry and AI critique to analysis_<track>.md (or .json with --json). |

## License

This project is licensed under the [MIT License](LICENSE).
