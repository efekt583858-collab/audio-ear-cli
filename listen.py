from contextlib import contextmanager
from pathlib import Path
import subprocess
import tempfile

from contextlib import contextmanager
from pathlib import Path
import subprocess
import tempfile

LOSSY_CONVERT_EXTS = {".flac", ".wav"}


@contextmanager
def mp3_for_upload(src_path: Path | None, bitrate: str = "128k"):
    if src_path is None:
        yield None
        return

    src = Path(src_path)
    if src.suffix.lower() not in LOSSY_CONVERT_EXTS:
        yield src
        return

    with tempfile.TemporaryDirectory(prefix="audio_ear_mp3_") as tmp_dir:
        tmp_mp3 = Path(tmp_dir) / f"{src.stem}.mp3"
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-loglevel",
                "error",
                "-i",
                str(src),
                "-vn",
                "-ac",
                "2",
                "-b:a",
                bitrate,
                str(tmp_mp3),
            ],
            check=True,
        )
        yield tmp_mp3


CONVERT_EXTS = {".flac", ".wav"}


@contextmanager
def prepare_api_audio(audio_path: str | Path, bitrate: str = "128k"):
    src = Path(audio_path)
    if src.suffix.lower() not in CONVERT_EXTS:
        yield src
        return

    with tempfile.TemporaryDirectory(prefix="audio_ear_") as tmp_dir:
        tmp_mp3 = Path(tmp_dir) / f"{src.stem}.mp3"
        cmd = [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-i",
            str(src),
            "-vn",
            "-ac",
            "2",
            "-b:a",
            bitrate,
            str(tmp_mp3),
        ]
        subprocess.run(cmd, check=True)
        yield tmp_mp3
import argparse
import io
import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unicodedata
import wave
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types

try:
    import numpy as np
    HAS_NUMPY = True
except ImportError:
    HAS_NUMPY = False

SYSTEM_PROMPT = """You are a senior mastering/mixing engineer, music producer, and forensic audio analyst.
You are given BOTH:
1. Ground-truth mathematical DSP telemetry (measured via FFT, EBU R128 LUFS/True Peak, Crest Factor, Mid/Side phase correlation, BPM/Key detection, section-by-section dynamics, and energy-jump detection).
2. Multiple audio streams: the full mix, an isolated <150 Hz low-end stem (pure kick/808/sub), and an isolated Stereo Side (L-R) stem (pure stereo width, reverb, delays, and wide instruments), plus an optional Reference Track.

RULES:
1. Ground every technical claim in the provided DSP measurements—never guess frequency numbers, LUFS, BPM, or Key values that contradict the telemetry.
2. Adapt your depth, terminology, and priorities strictly to the requested REVIEW LENS / MODE and any CUSTOM USER RULES.
3. Use the isolated <150 Hz stream to judge kick-to-808 tuning/phase/masking, sub decay, and low-end mud.
4. Use the isolated Stereo Side (L-R) stream to judge spatial depth, reverb tail cleanliness, panning, and mono-compatibility risks.
5. Include concrete MM:SS timestamps throughout your critique and end with actionable, prioritized fixes (or a version-by-version progression breakdown if --diff mode is active)."""

MODES = {
    "mix": {
        "label": "Mix & Frequency Balance",
        "desc": "Instrument separation, EQ masking, vocal/sample placement, and stereo width.",
        "instruction": "Focus on frequency balance, EQ masking between instruments, vocal/lead clarity, transient punch, and Mid/Side stereo imaging.",
    },
    "master": {
        "label": "Mastering & Release Health",
        "desc": "EBU R128 LUFS/True Peak loudness targets, limiter headroom, phase & mono safety.",
        "instruction": "Focus on streaming/club loudness (LUFS & LRA), True Peak ceiling safety, limiter distortion/pumping, mono phase compatibility, and lossless spectral integrity.",
    },
    "beat": {
        "label": "Beatmaker & Production",
        "desc": "Kick/808 tuning & phase, groove, drop impact, and arrangement pockets.",
        "instruction": "Focus on kick-to-808 fundamental alignment (using the detected Key), drum bounce/groove, drop energy impact, arrangement spacing for vocals, and sound selection.",
    },
    "game": {
        "label": "Game Audio & Loop",
        "desc": "Seamless loop boundaries, SFX headroom, dynamic layering, and mobile speaker translation.",
        "instruction": "Focus on loop start/end continuity, midrange space left open for UI/SFX cues, fatigue-free repetition, and translation on small mobile/handheld speakers.",
    },
    "listener": {
        "label": "Listener & Quality Check",
        "desc": "Accessible acoustic feel, atmosphere, emotional transitions, and lossless verification.",
        "instruction": "Avoid dense studio jargon. Describe the sonic atmosphere, emotional arc across timestamps, clarity, and whether the file has genuine lossless high-frequency detail.",
    },
}

MIME_TYPES = {
    ".mp3": "audio/mpeg",
    ".wav": "audio/wav",
    ".flac": "audio/flac",
    ".ogg": "audio/ogg",
    ".m4a": "audio/mp4",
    ".aac": "audio/aac",
}

SUPPORTED_EXTS = set(MIME_TYPES.keys())
TR_MAP = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")


def log(msg: str, json_mode: bool = False):
    if json_mode:
        print(msg, file=sys.stderr)
    else:
        print(msg)


def get_mime_type(path: Path) -> str:
    ext = path.suffix.lower()
    if ext in MIME_TYPES:
        return MIME_TYPES[ext]
    guessed, _ = mimetypes.guess_type(path.name)
    return guessed or "audio/mpeg"


def to_ascii_filename(path: Path, suffix_tag: str = "") -> str:
    mapped = path.stem.translate(TR_MAP)
    normalized = unicodedata.normalize("NFKD", mapped)
    ascii_stem = normalized.encode("ascii", "ignore").decode("ascii").strip()
    if not ascii_stem:
        ascii_stem = "audio_track"
    tag = f"_{suffix_tag}" if suffix_tag else ""
    return f"{ascii_stem}{tag}{path.suffix.lower()}"


def fmt_time(seconds: float) -> str:
    mins = int(seconds // 60)
    secs = int(seconds % 60)
    return f"{mins:02d}:{secs:02d}"


def has_ffmpeg() -> bool:
    return shutil.which("ffmpeg") is not None


def collect_audio_files(target: Path) -> list[Path]:
    if target.is_file():
        return [target]
    if target.is_dir():
        return sorted(
            [p for p in target.iterdir() if p.is_file() and p.suffix.lower() in SUPPORTED_EXTS],
            key=lambda x: x.name.lower(),
        )
    return []

def measure_ebur128(audio_path: Path) -> dict | None:
    """Measures Integrated LUFS, Loudness Range (LRA), and True Peak (dBTP) via ffmpeg ebur128."""
    if not has_ffmpeg():
        return None
    cmd = [
        "ffmpeg", "-nostats", "-t", "360",
        "-i", str(audio_path),
        "-filter_complex", "ebur128=peak=true",
        "-f", "null", "-",
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        return None
    idx = res.stderr.rfind("Summary:")
    if idx == -1:
        return None
    summary = res.stderr[idx:]
    m_i = re.search(r"I:\s*([-\d.]+)\s*LUFS", summary)
    m_lra = re.search(r"LRA:\s*([-\d.]+)\s*LU", summary)
    m_tp = re.search(r"True peak:[\s\S]*?Peak:\s*([-\d.]+)\s*dBFS", summary)
    if not m_i:
        return None
    return {
        "lufs_i": round(float(m_i.group(1)), 1),
        "lra_lu": round(float(m_lra.group(1)), 1) if m_lra else None,
        "true_peak_dbtp": round(float(m_tp.group(1)), 1) if m_tp else None,
    }


def estimate_bpm_and_key(mono: "np.ndarray", sample_rate: int, freqs: "np.ndarray", avg_power: "np.ndarray") -> tuple[float | None, str | None]:
    """Estimates tempo (BPM) via multi-band spectral flux + phase-locked beat-grid comb filter, and musical key via chroma profiles."""
    bpm = None
    hop = 256
    n_fft = 1024
    if len(mono) > sample_rate * 6:
        n_frames = (len(mono) - n_fft) // hop + 1
        if n_frames > 32:
            idx = np.arange(n_fft)[None, :] + (np.arange(n_frames)[:, None] * hop)
            win = np.hanning(n_fft).astype(np.float32)
            frames = mono[idx] * win[None, :]
            mag = np.log1p(10.0 * np.abs(np.fft.rfft(frames, axis=1)))
            flux = np.maximum(0.0, np.diff(mag, axis=0))

            stft_freqs = np.fft.rfftfreq(n_fft, d=1.0 / sample_rate)
            low_mask = (stft_freqs >= 30.0) & (stft_freqs <= 160.0)
            mid_mask = (stft_freqs >= 250.0) & (stft_freqs <= 1800.0)
            high_mask = (stft_freqs >= 2500.0) & (stft_freqs <= 11000.0)

            f_low = np.mean(flux[:, low_mask], axis=1) if np.any(low_mask) else np.mean(flux, axis=1)
            f_mid = np.mean(flux[:, mid_mask], axis=1) if np.any(mid_mask) else f_low
            f_high = np.mean(flux[:, high_mask], axis=1) if np.any(high_mask) else f_low

            f_low = (f_low - np.mean(f_low)) / (np.std(f_low) + 1e-8)
            f_mid = (f_mid - np.mean(f_mid)) / (np.std(f_mid) + 1e-8)
            f_high = (f_high - np.mean(f_high)) / (np.std(f_high) + 1e-8)
            onset = np.maximum(0.0, 0.45 * f_low + 0.30 * f_mid + 0.25 * f_high)

            kernel = np.ones(16, dtype=np.float32) / 16.0
            local_mean = np.convolve(onset, kernel, mode="same")
            onset = np.maximum(0.0, onset - local_mean)

            env_rate = sample_rate / hop

            # Focus on high-energy active sections (e.g. drops/verses) for clean transient grid
            win_len = int(round(12.0 * env_rate))
            win_step = int(round(6.0 * env_rate))
            active_segments = []
            seg_energies = []
            for start in range(0, max(1, len(onset) - win_len + 1), win_step):
                seg = onset[start:start + win_len]
                if len(seg) >= int(6.0 * env_rate):
                    active_segments.append(seg)
                    seg_energies.append(float(np.mean(seg ** 2)))

            if active_segments:
                med_en = float(np.median(seg_energies))
                # Step 1: Coarse candidate search via autocorrelation in 72..180 BPM
                cand_bpm_grid = np.linspace(72.0, 180.0, 1081)  # 0.1 BPM resolution
                scores = np.zeros_like(cand_bpm_grid)

                for seg, en in zip(active_segments, seg_energies):
                    if en < med_en * 0.4:
                        continue
                    # Evaluate phase-locked beat grid energy (1x beats + 0.5x half-beat subdivisions)
                    n_s = len(seg)
                    t_frames = np.arange(n_s, dtype=np.float64)
                    seg_scores = np.zeros_like(cand_bpm_grid)
                    for i, b in enumerate(cand_bpm_grid):
                        period = (60.0 / b) * env_rate
                        # Test 16 phase offsets within one beat period and take max phase alignment
                        phases = np.linspace(0.0, period, 16, endpoint=False)
                        # Cosine pulse train at beat (1x) and eighth-note (2x) grid
                        # cos(2*pi*(t - phi)/period) peaks at every beat; squared/rectified sharpens transients
                        arg1 = (2.0 * np.pi / period) * (t_frames[:, None] - phases[None, :])
                        pulse = np.maximum(0.0, np.cos(arg1)) ** 4 + 0.35 * (np.maximum(0.0, np.cos(2.0 * arg1)) ** 4)
                        seg_scores[i] = float(np.max(seg @ pulse)) / n_s
                    scores += seg_scores * en

                if np.max(scores) > 0:
                    # Resolve half-time / double-time ambiguity: compare B vs 2*B
                    best_idx = int(np.argmax(scores))
                    best_b = float(cand_bpm_grid[best_idx])

                    # If best_b < 105, check if 2*best_b is within [115, 175] and has strong grid support
                    if best_b < 105.0 and (best_b * 2.0) <= 178.0:
                        dbl_idx = int(np.argmin(np.abs(cand_bpm_grid - (best_b * 2.0))))
                        if scores[dbl_idx] >= scores[best_idx] * 0.88:
                            best_idx = dbl_idx
                            best_b = float(cand_bpm_grid[best_idx])

                    # Fine local parabolic refinement around best_idx
                    if 0 < best_idx < len(scores) - 1:
                        y0, y1, y2 = scores[best_idx - 1], scores[best_idx], scores[best_idx + 1]
                        denom = y0 - 2.0 * y1 + y2
                        if abs(denom) > 1e-12:
                            delta = 0.5 * (y0 - y2) / denom
                            best_b += float(np.clip(delta, -0.5, 0.5)) * 0.1

                    bpm = round(best_b, 1)

    key_str = None
    valid = (freqs >= 55.0) & (freqs <= 2500.0)
    if np.any(valid):
        v_freqs = freqs[valid]
        v_pow = avg_power[valid]
        midi_notes = np.round(12.0 * np.log2(v_freqs / 440.0) + 69.0).astype(int)
        pitch_classes = midi_notes % 12
        chroma = np.zeros(12, dtype=np.float64)
        for pc in range(12):
            chroma[pc] = float(np.sum(v_pow[pitch_classes == pc]))
        if np.std(chroma) > 1e-12:
            major_prof = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
            minor_prof = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])
            note_names = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
            best_corr = -2.0
            best_name = ""
            for shift in range(12):
                c_maj = float(np.corrcoef(chroma, np.roll(major_prof, shift))[0, 1])
                if c_maj > best_corr:
                    best_corr = c_maj
                    best_name = f"{note_names[shift]} Major"
                c_min = float(np.corrcoef(chroma, np.roll(minor_prof, shift))[0, 1])
                if c_min > best_corr:
                    best_corr = c_min
                    best_name = f"{note_names[shift]} Minor"
            if best_name:
                key_str = f"{best_name} (conf: {best_corr:.2f})"

    return bpm, key_str

def analyze_sections(mono: "np.ndarray", sample_rate: int, jump_secs: list[float], track_rms_db: float) -> list[str]:
    """Computes full-section RMS loudness and <250 Hz low-end share across structural sections."""
    total_sec = len(mono) / sample_rate
    if total_sec < 12.0:
        return []
    cuts = [0.0]
    for t in sorted(jump_secs):
        if t - cuts[-1] >= 10.0 and total_sec - t >= 8.0:
            cuts.append(t)
    if len(cuts) == 1:
        step = total_sec / 4.0
        cuts = [0.0, step, step * 2.0, step * 3.0]
    cuts.append(total_sec)

    sections = []
    fft_size = 8192
    hop = 4096
    win = np.hanning(fft_size).astype(np.float32)
    f_bins = np.fft.rfftfreq(fft_size, d=1.0 / sample_rate)
    low_mask = (f_bins >= 20.0) & (f_bins < 250.0)

    for i in range(len(cuts) - 1):
        s_start, s_end = cuts[i], cuts[i + 1]
        seg = mono[int(s_start * sample_rate):int(s_end * sample_rate)]
        if len(seg) < sample_rate:
            continue
        sec_rms = 20.0 * np.log10(float(np.sqrt(np.mean(seg ** 2)) + 1e-12))

        if len(seg) >= fft_size:
            n_blk = (len(seg) - fft_size) // hop + 1
            step_blk = max(1, n_blk // 60)
            acc_pwr = np.zeros(fft_size // 2 + 1, dtype=np.float64)
            for b in range(0, n_blk, step_blk):
                chunk = seg[b * hop:b * hop + fft_size] * win
                acc_pwr += np.abs(np.fft.rfft(chunk)) ** 2
            low_pct = (float(np.sum(acc_pwr[low_mask])) / float(np.sum(acc_pwr) + 1e-18)) * 100.0
        else:
            spec = np.fft.rfft(seg * np.hanning(len(seg)))
            pwr = np.abs(spec) ** 2
            fb = np.fft.rfftfreq(len(seg), d=1.0 / sample_rate)
            low_pct = (float(np.sum(pwr[(fb >= 20.0) & (fb < 250.0)])) / float(np.sum(pwr) + 1e-18)) * 100.0

        diff = sec_rms - track_rms_db
        tag = "High/Drop" if diff >= 1.2 else ("Low/Breakdown" if diff <= -3.5 else "Mid/Groove")
        sections.append(f"{fmt_time(s_start)}-{fmt_time(s_end)} [{tag}]: RMS {sec_rms:.1f} dBFS | <250Hz {low_pct:.0f}%")
    return sections

def analyze_dsp(audio_path: Path, temp_dir: Path) -> dict | None:
    if not (HAS_NUMPY and has_ffmpeg()):
        return None

    pcm_wav = temp_dir / f"dsp_{abs(hash(audio_path.name))}.wav"
    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-i", str(audio_path),
        "-t", "360",
        "-ac", "2",
        "-ar", "44100",
        "-f", "wav",
        str(pcm_wav),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0 or not pcm_wav.exists():
        return None

    with wave.open(str(pcm_wav), "rb") as wf:
        n_channels = wf.getnchannels()
        sample_rate = wf.getframerate()
        n_frames = wf.getnframes()
        raw = wf.readframes(n_frames)

    if n_frames == 0:
        return None

    samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    stereo = samples.reshape(-1, n_channels)
    left = stereo[:, 0]
    right = stereo[:, 1] if n_channels > 1 else left
    mono = 0.5 * (left + right)
    side = 0.5 * (left - right)

    duration_sec = len(mono) / sample_rate

    rms_val = float(np.sqrt(np.mean(mono ** 2)) + 1e-12)
    peak_val = float(np.max(np.abs(mono)) + 1e-12)
    rms_db = 20.0 * np.log10(rms_val)
    peak_db = 20.0 * np.log10(peak_val)
    crest_db = peak_db - rms_db

    ebur = measure_ebur128(audio_path)

    mid_rms = rms_val
    side_rms = float(np.sqrt(np.mean(side ** 2)) + 1e-12)
    side_to_mid_db = 20.0 * np.log10(side_rms / mid_rms)
    if np.std(left) > 1e-8 and np.std(right) > 1e-8:
        phase_corr = float(np.corrcoef(left, right)[0, 1])
    else:
        phase_corr = 1.0

    fft_size = 8192
    hop = 4096
    if len(mono) >= fft_size:
        n_blocks = (len(mono) - fft_size) // hop + 1
        indices = np.linspace(0, n_blocks - 1, min(n_blocks, 300), dtype=int)
        window = np.hanning(fft_size).astype(np.float32)
        win_norm = float(np.sum(window ** 2))
        acc_power = np.zeros(fft_size // 2 + 1, dtype=np.float64)
        for idx in indices:
            start = idx * hop
            chunk = mono[start:start + fft_size] * window
            spec = np.fft.rfft(chunk)
            acc_power += (np.abs(spec) ** 2) / win_norm
        avg_power = acc_power / len(indices)
    else:
        spec = np.fft.rfft(mono)
        avg_power = (np.abs(spec) ** 2) / max(len(mono), 1)

    freqs = np.fft.rfftfreq(fft_size if len(mono) >= fft_size else len(mono), d=1.0 / sample_rate)
    total_power = float(np.sum(avg_power) + 1e-18)

    bpm, key_str = estimate_bpm_and_key(mono, sample_rate, freqs, avg_power)

    bands_def = [
        ("Sub (20-60 Hz)", 20, 60),
        ("Bass (60-250 Hz)", 60, 250),
        ("Low-Mid (250-500 Hz)", 250, 500),
        ("Mid (500 Hz-2 kHz)", 500, 2000),
        ("High-Mid (2-6 kHz)", 2000, 6000),
        ("Air/Highs (6-20 kHz)", 6000, 20000),
    ]

    band_stats = {}
    for label, f_lo, f_hi in bands_def:
        mask = (freqs >= f_lo) & (freqs < f_hi)
        b_pow = float(np.sum(avg_power[mask]))
        share_pct = (b_pow / total_power) * 100.0
        rel_db = 10.0 * np.log10((b_pow / total_power) + 1e-12)
        band_stats[label] = {"share_pct": round(share_pct, 1), "rel_db": round(rel_db, 1)}

    m_15k = (freqs >= 15000) & (freqs < 16000)
    m_19k = (freqs >= 19000) & (freqs < 21000)
    p_15k = float(np.mean(avg_power[m_15k]) + 1e-18)
    p_19k = float(np.mean(avg_power[m_19k]) + 1e-18)
    hf_drop_db = 10.0 * np.log10(p_19k / p_15k)
    if hf_drop_db < -28.0:
        spectral_ceiling = f"Sharp shelf around 16-18 kHz ({hf_drop_db:.1f} dB drop; likely lossy-sourced or heavily filtered)"
    else:
        spectral_ceiling = f"Full extension above 19 kHz ({hf_drop_db:.1f} dB roll-off; genuine high-frequency content)"

    win_samples = sample_rate * 2
    n_win = len(mono) // win_samples
    jumps = []
    jump_secs = []
    if n_win >= 4:
        win_rms = []
        for i in range(n_win):
            seg = mono[i * win_samples:(i + 1) * win_samples]
            r = 20.0 * np.log10(float(np.sqrt(np.mean(seg ** 2)) + 1e-12))
            win_rms.append(r)
        win_rms = np.array(win_rms)
        deltas = np.diff(win_rms)
        top_idx = np.argsort(deltas)[::-1][:5]
        for idx in sorted(top_idx):
            if deltas[idx] >= 2.0:
                sec_mark = (idx + 1) * 2.0
                jump_secs.append(sec_mark)
                ts = fmt_time(sec_mark)
                jumps.append(f"{ts} (+{deltas[idx]:.1f} dB surge -> {win_rms[idx + 1]:.1f} dBFS)")

    sections = analyze_sections(mono, sample_rate, jump_secs, rms_db)

    return {
        "duration": fmt_time(duration_sec),
        "bpm": bpm,
        "key": key_str,
        "lufs_i": ebur["lufs_i"] if ebur else None,
        "lra_lu": ebur["lra_lu"] if ebur else None,
        "true_peak_dbtp": ebur["true_peak_dbtp"] if ebur else None,
        "rms_db": round(rms_db, 1),
        "peak_db": round(peak_db, 1),
        "crest_db": round(crest_db, 1),
        "side_to_mid_db": round(side_to_mid_db, 1),
        "phase_corr": round(phase_corr, 2),
        "spectral_ceiling": spectral_ceiling,
        "bands": band_stats,
        "energy_jumps": jumps,
        "sections": sections,
    }

def render_ascii_spectrum(bands: dict) -> list[str]:
    lines = ["6-Band Spectral Energy Share:"]
    bar_width = 20
    for band, vals in bands.items():
        pct = vals["share_pct"]
        filled = max(0, min(bar_width, int(round((pct / 100.0) * bar_width * 1.6))))
        if pct > 0 and filled == 0:
            filled = 1
        bar = "█" * filled + "░" * (bar_width - filled)
        lines.append(f"  {band:<21} [{bar}] {pct:>5.1f}% ({vals['rel_db']:>5.1f} dB)")
    return lines


def format_dsp_report(title: str, stats: dict) -> str:
    meta_parts = [f"Duration: {stats['duration']}"]
    if stats.get("bpm"):
        meta_parts.append(f"Est. BPM: {stats['bpm']}")
    if stats.get("key"):
        meta_parts.append(f"Est. Key: {stats['key']}")

    loud_parts = []
    if stats.get("lufs_i") is not None:
        loud_parts.append(f"Integrated LUFS: {stats['lufs_i']} LUFS")
    if stats.get("lra_lu") is not None:
        loud_parts.append(f"LRA: {stats['lra_lu']} LU")
    if stats.get("true_peak_dbtp") is not None:
        loud_parts.append(f"True Peak: {stats['true_peak_dbtp']} dBTP")
    loud_parts.extend([
        f"RMS: {stats['rms_db']} dBFS",
        f"Crest Factor: {stats['crest_db']} dB",
    ])

    lines = [
        f"=== {title} ===",
        " | ".join(meta_parts),
        " | ".join(loud_parts),
        f"Stereo Side/Mid Ratio: {stats['side_to_mid_db']} dB | Phase Correlation: {stats['phase_corr']} (-1=out-of-phase, +1=mono)",
        f"High-Freq Extension: {stats['spectral_ceiling']}",
    ]
    lines.extend(render_ascii_spectrum(stats["bands"]))

    if stats.get("sections"):
        lines.append("Section-by-Section Dynamics:")
        for sec in stats["sections"]:
            lines.append(f"  - {sec}")

    if stats["energy_jumps"]:
        lines.append("Detected Dynamic Surges / Drops: " + ", ".join(stats["energy_jumps"]))
    else:
        lines.append("Detected Dynamic Surges / Drops: Steady dynamics (no abrupt >2 dB surges)")
    return "\n".join(lines)


def get_ab_delta_dict(target: dict, ref: dict) -> dict:
    band_deltas = {}
    for band in target["bands"]:
        band_deltas[band] = round(target["bands"][band]["rel_db"] - ref["bands"][band]["rel_db"], 1)
    lufs_delta = None
    if target.get("lufs_i") is not None and ref.get("lufs_i") is not None:
        lufs_delta = round(target["lufs_i"] - ref["lufs_i"], 1)
    return {
        "lufs_delta": lufs_delta,
        "loudness_rms_delta_db": round(target["rms_db"] - ref["rms_db"], 1),
        "crest_factor_delta_db": round(target["crest_db"] - ref["crest_db"], 1),
        "stereo_width_delta_db": round(target["side_to_mid_db"] - ref["side_to_mid_db"], 1),
        "band_deltas_db": band_deltas,
    }


def format_ab_delta(delta: dict, is_version_diff: bool = False) -> str:
    header = (
        "=== VERSION PROGRESSION COMPARISON (NEW TARGET minus PREVIOUS VERSION) ==="
        if is_version_diff
        else "=== A/B REFERENCE COMPARISON (TARGET minus REFERENCE) ==="
    )
    lines = [header]
    if delta.get("lufs_delta") is not None:
        lines.append(f"Integrated LUFS Delta: {delta['lufs_delta']:+.1f} LUFS")
    lines.extend([
        f"Loudness (RMS) Delta: {delta['loudness_rms_delta_db']:+.1f} dB",
        f"Dynamic Punch (Crest Factor) Delta: {delta['crest_factor_delta_db']:+.1f} dB",
        f"Stereo Width (Side/Mid) Delta: {delta['stereo_width_delta_db']:+.1f} dB",
        "Spectral Band Balance Delta (rel dB):",
    ])
    for band, diff in delta["band_deltas_db"].items():
        lines.append(f"  - {band}: {diff:+.1f} dB")
    return "\n".join(lines)


def extract_forensic_stems(audio_path: Path, temp_dir: Path) -> dict[str, Path]:
    stems = {}
    if not has_ffmpeg():
        return stems

    low_path = temp_dir / "isolated_low_end.flac"
    side_path = temp_dir / "isolated_stereo_side.flac"

    low_cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-i", str(audio_path),
        "-af", "lowpass=f=150,lowpass=f=150",
        "-ar", "16000",
        "-ac", "1",
        str(low_path),
    ]
    side_cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-i", str(audio_path),
        "-af", "pan=mono|c0=0.5*c0-0.5*c1",
        "-ar", "22050",
        str(side_path),
    ]

    if subprocess.run(low_cmd, capture_output=True).returncode == 0 and low_path.exists():
        stems["low_end"] = low_path
    if subprocess.run(side_cmd, capture_output=True).returncode == 0 and side_path.exists():
        stems["stereo_side"] = side_path

    return stems


def upload_audio_stream(client: genai.Client, path: Path, display_name: str):
    mime_type = get_mime_type(path)
    stream = io.BytesIO(path.read_bytes())
    uploaded = client.files.upload(
        file=stream,
        config={"mime_type": mime_type, "display_name": display_name},
    )
    while uploaded.state.name == "PROCESSING":
        time.sleep(2)
        uploaded = client.files.get(name=uploaded.name)
    if uploaded.state.name != "ACTIVE":
        raise RuntimeError(f"Upload processing failed for {display_name} (State: {uploaded.state.name})")
    return uploaded

def get_api_key(json_mode: bool = False) -> str:
    load_dotenv()
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        if json_mode:
            print(json.dumps({"error": "GEMINI_API_KEY not found in environment or .env"}))
            sys.exit(1)
        api_key = input("Enter your Gemini API Key (GEMINI_API_KEY): ").strip()
        if not api_key:
            print("Error: API key cannot be empty.")
            sys.exit(1)
        save = input("Save this key to .env for future runs? (y/n): ").strip().lower()
        if save == "y":
            with open(".env", "w", encoding="utf-8") as f:
                f.write(f"GEMINI_API_KEY={api_key}\n")
            print("Saved to .env.\n")
    return api_key


def choose_model(client: genai.Client, json_mode: bool = False) -> str:
    if json_mode:
        return "gemini-3.8-flash"

    print("Fetching available Gemini models...")
    models = []
    try:
        for m in client.models.list():
            name = getattr(m, "name", "") or ""
            short_name = name.replace("models/", "")
            actions = getattr(m, "supported_actions", None) or []

            if "gemini" not in short_name.lower():
                continue
            if any(x in short_name.lower() for x in ("embedding", "aqa", "tts", "image", "nano-banana", "robotics", "computer-use", "transcribe")):
                continue
            if actions and "generateContent" not in actions:
                continue

            display = getattr(m, "display_name", "") or short_name
            models.append((short_name, display))
    except Exception as e:
        print(f"Warning: Could not fetch model list ({e}).")
        manual = input("Enter model name manually (e.g., gemini-3.8-flash): ").strip()
        return manual or "gemini-3.8-flash"

    if not models:
        manual = input("No models listed. Enter model name manually: ").strip()
        return manual or "gemini-3.8-flash"

    print("\nAvailable Audio-Capable Models:")
    for idx, (short_name, display) in enumerate(models, start=1):
        label = f" ({display})" if display and display.lower() != short_name.lower() else ""
        print(f"  [{idx}] {short_name}{label}")

    while True:
        choice = input(f"\nSelect a model [1-{len(models)}] (Enter for 1): ").strip()
        if not choice:
            return models[0][0]
        if choice.isdigit():
            num = int(choice)
            if 1 <= num <= len(models):
                return models[num - 1][0]
            print(f"Please enter a number between 1 and {len(models)}.")
        else:
            return choice


def choose_mode(json_mode: bool = False) -> str:
    if json_mode:
        return "mix"
    mode_keys = list(MODES.keys())
    print("\nSelect Review Lens / Perspective:")
    for idx, key in enumerate(mode_keys, start=1):
        print(f"  [{idx}] {key:<8} - {MODES[key]['label']} ({MODES[key]['desc']})")
    while True:
        choice = input(f"\nSelect a lens [1-{len(mode_keys)}] (Enter for 1 - mix): ").strip().lower()
        if not choice:
            return "mix"
        if choice in MODES:
            return choice
        if choice.isdigit():
            num = int(choice)
            if 1 <= num <= len(mode_keys):
                return mode_keys[num - 1]
        print(f"Please enter 1-{len(mode_keys)} or a mode name ({', '.join(mode_keys)}).")


def analyze_single_track(
    client: genai.Client,
    selected_model: str,
    selected_mode: str,
    custom_rules: str,
    audio_path: Path,
    ref_path: Path | None,
    ref_dsp: dict | None,
    args,
) -> dict:
    uploaded_refs = []
    try:
        with tempfile.TemporaryDirectory() as tmp:
            temp_dir = Path(tmp)

            log(f"Running local FFT, EBU R128 LUFS & BPM/Key scan for {audio_path.name}...", args.json)
            target_dsp = analyze_dsp(audio_path, temp_dir)

            dsp_blocks = []
            ab_delta = None
            if target_dsp:
                target_report = format_dsp_report(f"TARGET TRACK DSP ({audio_path.name})", target_dsp)
                log("\n" + target_report + "\n", args.json)
                dsp_blocks.append(target_report)
            else:
                log("Note: Install ffmpeg and numpy for local FFT/LUFS telemetry.\n", args.json)

            if target_dsp and ref_dsp and ref_path:
                ref_label = "PREVIOUS VERSION DSP" if args.diff else "REFERENCE TRACK DSP"
                ref_report = format_dsp_report(f"{ref_label} ({ref_path.name})", ref_dsp)
                ab_delta = get_ab_delta_dict(target_dsp, ref_dsp)
                ab_report = format_ab_delta(ab_delta, is_version_diff=args.diff)
                log(ab_report + "\n", args.json)
                dsp_blocks.extend([ref_report, ab_report])

            stems = {}
            if not args.no_stems:
                log("Extracting forensic <150 Hz low-end & Stereo Side (L-R) stems...", args.json)
                stems = extract_forensic_stems(audio_path, temp_dir)

            contents_payload = []

            with mp3_for_upload(audio_path, bitrate="128k") as up_main_path, mp3_for_upload(
                ref_path if ref_path else None, bitrate="128k"
            ) as up_ref_path:
                log(f"Uploading full target track: {audio_path.name} ...", args.json)
                f_main = upload_audio_stream(client, up_main_path, to_ascii_filename(audio_path, "full"))
                uploaded_refs.append(f_main)
                contents_payload.extend(["[AUDIO STREAM 1: TARGET FULL MIX]", f_main])

                if "low_end" in stems:
                    log("Uploading isolated <150 Hz low-end stem...", args.json)
                    f_low = upload_audio_stream(client, stems["low_end"], to_ascii_filename(stems["low_end"], "sub150hz"))
                    uploaded_refs.append(f_low)
                    contents_payload.extend(["[AUDIO STREAM 2: TARGET ISOLATED <150 Hz LOW-END (KICK/808/SUB ONLY)]", f_low])

                if "stereo_side" in stems:
                    log("Uploading isolated Stereo Side (L-R) stem...", args.json)
                    f_side = upload_audio_stream(client, stems["stereo_side"], to_ascii_filename(stems["stereo_side"], "sideLR"))
                    uploaded_refs.append(f_side)
                    contents_payload.extend(["[AUDIO STREAM 3: TARGET ISOLATED STEREO SIDE CHANNEL (L-R)]", f_side])

                if ref_path and up_ref_path:
                    stream_tag = "[AUDIO STREAM 4: PREVIOUS VERSION FULL MIX]" if args.diff else "[AUDIO STREAM 4: REFERENCE TRACK FULL MIX]"
                    log(f"Uploading comparison track: {ref_path.name} ...", args.json)
                    f_ref = upload_audio_stream(client, up_ref_path, to_ascii_filename(ref_path, "reference"))
                    uploaded_refs.append(f_ref)
                    contents_payload.extend([stream_tag, f_ref])

            mode_cfg = MODES[selected_mode]
            prompt_parts = [
                f"Analyze the target audio using all provided audio streams and the measured DSP telemetry below. Write the entire response in {args.lang}.",
                f"\nREVIEW LENS / MODE: {mode_cfg['label']} ({selected_mode})\nLENS DIRECTIVE: {mode_cfg['instruction']}",
            ]
            if args.diff and ref_path:
                prompt_parts.append(
                    "\nVERSION DIFF MODE ACTIVE: Compare the new target mix against Stream 4 (previous version). Explicitly break down: (1) What improved, (2) What regressed or new issues introduced, and (3) Remaining surgical fixes."
                )
            if custom_rules:
                prompt_parts.append(f"\nCUSTOM USER RULES & CRITERIA:\n{custom_rules}")
            if dsp_blocks:
                prompt_parts.append("\n\nMEASURED DSP TELEMETRY:\n" + "\n\n".join(dsp_blocks))
            if args.focus:
                prompt_parts.append(f"\n\nSPECIAL USER FOCUS: {args.focus}")

            contents_payload.append("\n".join(prompt_parts))

            log(f"\nListening across all streams [{selected_mode} lens] ({selected_model})...\n", args.json)
            response = client.models.generate_content(
                model=selected_model,
                contents=contents_payload,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_PROMPT,
                    temperature=0.35,
                ),
            )
            result_text = response.text

            result_record = {
                "file": audio_path.name,
                "path": str(audio_path),
                "model": selected_model,
                "mode": selected_mode,
                "dsp_telemetry": target_dsp,
                "reference_file": ref_path.name if ref_path else None,
                "version_diff": args.diff,
                "ab_delta": ab_delta,
                "analysis": result_text,
            }

            if not args.json:
                print("=" * 60)
                print(result_text)
                print("=" * 60)

            if args.save:
                if args.json:
                    out_name = f"analysis_{audio_path.stem}.json"
                    with open(out_name, "w", encoding="utf-8") as f:
                        json.dump(result_record, f, ensure_ascii=False, indent=2)
                else:
                    out_name = f"analysis_{audio_path.stem}.md"
                    with open(out_name, "w", encoding="utf-8") as f:
                        f.write(f"# Forensic Audio Analysis ({mode_cfg['label']}): {audio_path.name}\n\n")
                        if dsp_blocks:
                            f.write("## Measured DSP Telemetry\n\n```text\n" + "\n\n".join(dsp_blocks) + "\n```\n\n")
                        f.write("## AI Acoustic & Mix Breakdown\n\n" + result_text + "\n")
                log(f"\nAnalysis saved to: {out_name}", args.json)

            return result_record
    finally:
        for f_obj in uploaded_refs:
            try:
                client.files.delete(name=f_obj.name)
            except Exception:
                pass


def main():
    parser = argparse.ArgumentParser(
        description="Hybrid DSP (LUFS/FFT/BPM/Key) + Multimodal AI audio analyzer with review lenses, isolated stems, batch folder support, and JSON output."
    )
    parser.add_argument("target", help="Path to an audio file or a directory containing audio files")
    parser.add_argument("--mode", default="", choices=["", *MODES.keys()], help="Review perspective: mix, master, beat, game, or listener")
    parser.add_argument("--ref", default="", help="Optional path to a reference track (or previous mix version with --diff)")
    parser.add_argument("--diff", action="store_true", help="Treat --ref as an earlier version and report v1->v2 progression & regressions")
    parser.add_argument("--rules", default="", help="Path to a custom .md/.txt rules file to inject into the review prompt")
    parser.add_argument("--focus", default="", help="Specific focus area (e.g., kick/808 balance or vocal mix)")
    parser.add_argument("--lang", default="English", help="Output language for the analysis (default: English)")
    parser.add_argument("--model", default="", help="Gemini model name (if omitted, lists available models to choose)")
    parser.add_argument("--no-stems", action="store_true", help="Skip <150 Hz and Stereo Side stem isolation for faster runs")
    parser.add_argument("--json", action="store_true", help="Output structured JSON to stdout (ideal for AI agents and scripts)")
    parser.add_argument("--save", action="store_true", help="Save each analysis report as Markdown (or JSON with --json)")
    args = parser.parse_args()

    target_path = Path(args.target)
    if not target_path.exists():
        msg = f"Error: Path '{target_path}' not found."
        print(json.dumps({"error": msg}) if args.json else msg)
        sys.exit(1)

    audio_files = collect_audio_files(target_path)
    if not audio_files:
        msg = f"Error: No supported audio files found in '{target_path}'."
        print(json.dumps({"error": msg}) if args.json else msg)
        sys.exit(1)

    ref_path = Path(args.ref) if args.ref else None
    if ref_path and not ref_path.is_file():
        msg = f"Error: Reference file '{ref_path}' not found."
        print(json.dumps({"error": msg}) if args.json else msg)
        sys.exit(1)

    custom_rules = ""
    if args.rules:
        rules_path = Path(args.rules)
        if not rules_path.is_file():
            msg = f"Error: Rules file '{rules_path}' not found."
            print(json.dumps({"error": msg}) if args.json else msg)
            sys.exit(1)
        custom_rules = rules_path.read_text(encoding="utf-8").strip()

    api_key = get_api_key(args.json)
    client = genai.Client(api_key=api_key)

    selected_model = args.model.strip() if args.model else choose_model(client, args.json)
    selected_mode = args.mode.strip() if args.mode else choose_mode(args.json)
    log(f"Selected model: {selected_model} | Review lens: {selected_mode}\n", args.json)

    if len(audio_files) > 1:
        log(f"Batch mode: found {len(audio_files)} audio tracks in {target_path}\n", args.json)

    ref_dsp = None
    if ref_path:
        with tempfile.TemporaryDirectory() as ref_tmp:
            ref_dsp = analyze_dsp(ref_path, Path(ref_tmp))

    results = []
    for idx, audio_file in enumerate(audio_files, start=1):
        if len(audio_files) > 1:
            log(f"\n[{idx}/{len(audio_files)}] Processing: {audio_file.name}", args.json)
        record = analyze_single_track(client, selected_model, selected_mode, custom_rules, audio_file, ref_path, ref_dsp, args)
        results.append(record)

    if args.json:
        if target_path.is_dir():
            print(json.dumps({"directory": str(target_path), "count": len(results), "results": results}, ensure_ascii=False, indent=2))
        else:
            print(json.dumps(results[0], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
