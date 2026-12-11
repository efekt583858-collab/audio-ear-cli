import argparse
import io
import mimetypes
import os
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
1. Ground-truth mathematical DSP telemetry (measured via FFT, RMS/Crest Factor, Mid/Side phase correlation, and energy-jump detection).
2. Multiple audio streams: the full mix, an isolated <150 Hz low-end stem (pure kick/808/sub), and an isolated Stereo Side (L-R) stem (pure stereo width, reverb, delays, and wide instruments), plus an optional Reference Track.

RULES:
1. Ground every technical claim in the provided DSP measurements—never guess frequency numbers that contradict the measured band energies.
2. Use the isolated <150 Hz stream to judge kick-to-808 phase/masking, sub decay, and low-end mud.
3. Use the isolated Stereo Side (L-R) stream to judge spatial depth, reverb tail cleanliness, panning, and mono-compatibility risks.
4. Structure your critique clearly with MM:SS timestamps:
   - DSP & Mastering Health (Loudness/Crest Factor compression, Stereo Phase Correlation, Lossless/Brickwall cutoff status)
   - Low End (<150 Hz Forensic Breakdown: Kick vs. 808/Sub)
   - Midrange & Vocal/Sample Separation (250 Hz – 6 kHz balance, masking, vocal forwardness)
   - Highs & Stereo Field (Air band, sibilance, Side-channel width and atmosphere)
   - Timeline & Dynamic Transitions (Using the detected energy jumps + listening)
   - Actionable Mix/Production Fixes (Concrete EQ/compression/arrangement steps; if a Reference Track is provided, give an exact A/B delta prescription).
5. Do not output dry lyric summaries. Write with sharp, practical producer insight."""

MIME_TYPES = {
    ".mp3": "audio/mpeg",
    ".wav": "audio/wav",
    ".flac": "audio/flac",
    ".ogg": "audio/ogg",
    ".m4a": "audio/mp4",
    ".aac": "audio/aac",
}

TR_MAP = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")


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


def analyze_dsp(audio_path: Path, temp_dir: Path) -> dict | None:
    """Extracts true spectral, dynamic, stereo phase, and drop telemetry using ffmpeg + numpy."""
    if not (HAS_NUMPY and has_ffmpeg()):
        return None

    pcm_wav = temp_dir / f"dsp_{audio_path.stem}.wav"
    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-i", str(audio_path),
        "-t", "360",  # Cap DSP scan at 6 mins to keep mobile RAM usage light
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

    # Loudness & Crest Factor
    rms_val = float(np.sqrt(np.mean(mono ** 2)) + 1e-12)
    peak_val = float(np.max(np.abs(mono)) + 1e-12)
    rms_db = 20.0 * np.log10(rms_val)
    peak_db = 20.0 * np.log10(peak_val)
    crest_db = peak_db - rms_db

    # Stereo Width & Phase Correlation
    mid_rms = rms_val
    side_rms = float(np.sqrt(np.mean(side ** 2)) + 1e-12)
    side_to_mid_db = 20.0 * np.log10(side_rms / mid_rms)
    if np.std(left) > 1e-8 and np.std(right) > 1e-8:
        phase_corr = float(np.corrcoef(left, right)[0, 1])
    else:
        phase_corr = 1.0

    # FFT Spectral Analysis (Hann-windowed block averaging)
    fft_size = 8192
    hop = 4096
    if len(mono) >= fft_size:
        n_blocks = (len(mono) - fft_size) // hop + 1
        # Sample up to 300 blocks evenly for fast execution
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

    # Lossless / Brickwall Shelf Check (15-16 kHz vs 19-21 kHz)
    m_15k = (freqs >= 15000) & (freqs < 16000)
    m_19k = (freqs >= 19000) & (freqs < 21000)
    p_15k = float(np.mean(avg_power[m_15k]) + 1e-18)
    p_19k = float(np.mean(avg_power[m_19k]) + 1e-18)
    hf_drop_db = 10.0 * np.log10(p_19k / p_15k)
    if hf_drop_db < -28.0:
        spectral_ceiling = f"Sharp shelf around 16-18 kHz ({hf_drop_db:.1f} dB drop; likely lossy-sourced or heavily filtered)"
    else:
        spectral_ceiling = f"Full extension above 19 kHz ({hf_drop_db:.1f} dB roll-off; genuine high-frequency content)"

    # Dynamic Timeline & Drop / Energy Jump Detection (2-second windows)
    win_samples = sample_rate * 2
    n_win = len(mono) // win_samples
    jumps = []
    if n_win >= 4:
        win_rms = []
        for i in range(n_win):
            seg = mono[i * win_samples:(i + 1) * win_samples]
            r = 20.0 * np.log10(float(np.sqrt(np.mean(seg ** 2)) + 1e-12))
            win_rms.append(r)
        win_rms = np.array(win_rms)
        deltas = np.diff(win_rms)
        # Find top 5 positive energy surges
        top_idx = np.argsort(deltas)[::-1][:5]
        for idx in sorted(top_idx):
            if deltas[idx] >= 2.0:
                ts = fmt_time((idx + 1) * 2.0)
                jumps.append(f"{ts} (+{deltas[idx]:.1f} dB surge -> {win_rms[idx + 1]:.1f} dBFS)")

    return {
        "duration": fmt_time(duration_sec),
        "rms_db": round(rms_db, 1),
        "peak_db": round(peak_db, 1),
        "crest_db": round(crest_db, 1),
        "side_to_mid_db": round(side_to_mid_db, 1),
        "phase_corr": round(phase_corr, 2),
        "spectral_ceiling": spectral_ceiling,
        "bands": band_stats,
        "energy_jumps": jumps,
    }


def format_dsp_report(title: str, stats: dict) -> str:
    lines = [
        f"=== {title} ===",
        f"Duration: {stats['duration']} | Integrated RMS: {stats['rms_db']} dBFS | Peak: {stats['peak_db']} dBFS | Crest Factor: {stats['crest_db']} dB",
        f"Stereo Side/Mid Ratio: {stats['side_to_mid_db']} dB | Phase Correlation: {stats['phase_corr']} (-1=out-of-phase, +1=mono)",
        f"High-Freq Extension: {stats['spectral_ceiling']}",
        "6-Band Spectral Energy Share:",
    ]
    for band, vals in stats["bands"].items():
        lines.append(f"  - {band}: {vals['share_pct']}% ({vals['rel_db']} dB rel)")
    if stats["energy_jumps"]:
        lines.append("Detected Dynamic Surges / Drops: " + ", ".join(stats["energy_jumps"]))
    else:
        lines.append("Detected Dynamic Surges / Drops: Steady dynamics (no abrupt >2 dB surges)")
    return "\n".join(lines)


def format_ab_delta(target: dict, ref: dict) -> str:
    lines = [
        "=== A/B REFERENCE COMPARISON (TARGET minus REFERENCE) ===",
        f"Loudness (RMS) Delta: {target['rms_db'] - ref['rms_db']:+.1f} dB",
        f"Dynamic Punch (Crest Factor) Delta: {target['crest_db'] - ref['crest_db']:+.1f} dB",
        f"Stereo Width (Side/Mid) Delta: {target['side_to_mid_db'] - ref['side_to_mid_db']:+.1f} dB",
        "Spectral Band Balance Delta (rel dB):",
    ]
    for band in target["bands"]:
        diff = target["bands"][band]["rel_db"] - ref["bands"][band]["rel_db"]
        lines.append(f"  - {band}: {diff:+.1f} dB")
    return "\n".join(lines)


def extract_forensic_stems(audio_path: Path, temp_dir: Path) -> dict[str, Path]:
    """Creates isolated <150 Hz low-end and Stereo Side (L-R) FLAC stems via ffmpeg."""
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


def get_api_key() -> str:
    load_dotenv()
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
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


def choose_model(client: genai.Client) -> str:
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


def main():
    parser = argparse.ArgumentParser(
        description="Hybrid DSP + Multimodal AI audio analyzer with isolated low-end/stereo stem listening and A/B reference comparison."
    )
    parser.add_argument("audio_file", help="Path to the target audio file (.mp3, .wav, .flac, .ogg)")
    parser.add_argument("--ref", default="", help="Optional path to a reference track for A/B mix comparison")
    parser.add_argument("--focus", default="", help="Specific focus area (e.g., '808 and kick balance' or 'vocal mix')")
    parser.add_argument("--lang", default="English", help="Output language for the analysis (default: English)")
    parser.add_argument("--model", default="", help="Gemini model name (if omitted, lists available models to choose)")
    parser.add_argument("--no-stems", action="store_true", help="Skip <150 Hz and Stereo Side stem isolation for faster runs")
    parser.add_argument("--save", action="store_true", help="Save the analysis + DSP report as a Markdown file")
    args = parser.parse_args()

    audio_path = Path(args.audio_file)
    if not audio_path.exists():
        print(f"Error: File '{audio_path}' not found.")
        sys.exit(1)

    ref_path = Path(args.ref) if args.ref else None
    if ref_path and not ref_path.exists():
        print(f"Error: Reference file '{ref_path}' not found.")
        sys.exit(1)

    api_key = get_api_key()
    client = genai.Client(api_key=api_key)

    selected_model = args.model.strip() if args.model else choose_model(client)
    print(f"Selected model: {selected_model}\n")

    uploaded_refs = []
    try:
        with tempfile.TemporaryDirectory() as tmp:
            temp_dir = Path(tmp)

            # 1. Local DSP Telemetry
            print("Running local FFT & dynamic DSP scan...")
            target_dsp = analyze_dsp(audio_path, temp_dir)
            ref_dsp = analyze_dsp(ref_path, temp_dir) if ref_path else None

            dsp_blocks = []
            if target_dsp:
                target_report = format_dsp_report(f"TARGET TRACK DSP ({audio_path.name})", target_dsp)
                print("\n" + target_report + "\n")
                dsp_blocks.append(target_report)
            else:
                print("Note: Install 'ffmpeg' and 'numpy' for local FFT/RMS telemetry.\n")

            if ref_dsp:
                ref_report = format_dsp_report(f"REFERENCE TRACK DSP ({ref_path.name})", ref_dsp)
                ab_report = format_ab_delta(target_dsp, ref_dsp)
                print(ab_report + "\n")
                dsp_blocks.extend([ref_report, ab_report])

            # 2. Forensic Stem Extraction (<150 Hz & Stereo Side)
            stems = {}
            if not args.no_stems:
                print("Extracting forensic <150 Hz low-end & Stereo Side (L-R) stems...")
                stems = extract_forensic_stems(audio_path, temp_dir)

            # 3. Upload Audio Streams
            contents_payload = []

            print(f"Uploading full target track: {audio_path.name} ...")
            f_main = upload_audio_stream(client, audio_path, to_ascii_filename(audio_path, "full"))
            uploaded_refs.append(f_main)
            contents_payload.extend(["[AUDIO STREAM 1: TARGET FULL MIX]", f_main])

            if "low_end" in stems:
                print("Uploading isolated <150 Hz low-end stem...")
                f_low = upload_audio_stream(client, stems["low_end"], to_ascii_filename(stems["low_end"], "sub150hz"))
                uploaded_refs.append(f_low)
                contents_payload.extend(["[AUDIO STREAM 2: TARGET ISOLATED <150 Hz LOW-END (KICK/808/SUB ONLY)]", f_low])

            if "stereo_side" in stems:
                print("Uploading isolated Stereo Side (L-R) stem...")
                f_side = upload_audio_stream(client, stems["stereo_side"], to_ascii_filename(stems["stereo_side"], "sideLR"))
                uploaded_refs.append(f_side)
                contents_payload.extend(["[AUDIO STREAM 3: TARGET ISOLATED STEREO SIDE CHANNEL (L-R)]", f_side])

            if ref_path:
                print(f"Uploading reference track: {ref_path.name} ...")
                f_ref = upload_audio_stream(client, ref_path, to_ascii_filename(ref_path, "reference"))
                uploaded_refs.append(f_ref)
                contents_payload.extend(["[AUDIO STREAM 4: REFERENCE TRACK FULL MIX]", f_ref])

            # 4. Build Final Prompt
            prompt_parts = [
                f"Analyze the target audio using all provided audio streams and the measured DSP telemetry below. Write the entire response in {args.lang}."
            ]
            if dsp_blocks:
                prompt_parts.append("\n\nMEASURED DSP TELEMETRY:\n" + "\n\n".join(dsp_blocks))
            if args.focus:
                prompt_parts.append(f"\n\nSPECIAL USER FOCUS: {args.focus}")

            contents_payload.append("\n".join(prompt_parts))

            print(f"\nListening across all streams and synthesizing analysis ({selected_model})...\n")
            response = client.models.generate_content(
                model=selected_model,
                contents=contents_payload,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_PROMPT,
                    temperature=0.35,
                ),
            )
            result_text = response.text
            print("=" * 60)
            print(result_text)
            print("=" * 60)

            if args.save:
                out_name = f"analysis_{audio_path.stem}.md"
                with open(out_name, "w", encoding="utf-8") as f:
                    f.write(f"# Forensic Audio Analysis: {audio_path.name}\n\n")
                    if dsp_blocks:
                        f.write("## Measured DSP Telemetry\n\n```text\n" + "\n\n".join(dsp_blocks) + "\n```\n\n")
                    f.write("## AI Acoustic & Mix Breakdown\n\n" + result_text + "\n")
                print(f"\nAnalysis saved to: {out_name}")

    finally:
        for f_obj in uploaded_refs:
            try:
                client.files.delete(name=f_obj.name)
            except Exception:
                pass


if __name__ == "__main__":
    main()
