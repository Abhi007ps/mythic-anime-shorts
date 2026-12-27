#!/usr/bin/env python3
"""
Extract a deterministic per-frame RMS loudness curve and impact peak timestamps
from cleaned voiceover/SFX audio for the v4 Kinetic Manga Engine.
"""

import argparse
import json
import math
import struct
import subprocess
import wave
from pathlib import Path


def load_mono_pcm16(audio_path: Path):
    """Read audio as mono 16-bit signed PCM, falling back to ffmpeg for float/compressed formats."""
    try:
        with wave.open(str(audio_path), "rb") as wf:
            channels = wf.getnchannels()
            sampwidth = wf.getsampwidth()
            framerate = wf.getframerate()
            n_frames = wf.getnframes()
            if sampwidth == 2 and channels == 1:
                raw = wf.readframes(n_frames)
                samples = list(struct.unpack(f"<{n_frames}h", raw))
                return samples, framerate
    except wave.Error:
        pass

    target_sr = 16000
    cmd = [
        "ffmpeg", "-v", "error", "-i", str(audio_path),
        "-ac", "1", "-ar", str(target_sr), "-f", "s16le", "-"
    ]
    raw = subprocess.check_output(cmd)
    n_samples = len(raw) // 2
    samples = list(struct.unpack(f"<{n_samples}h", raw))
    return samples, target_sr


def compute_envelope(
    samples,
    sample_rate: int,
    fps: int = 30,
    peak_threshold: float = 0.72,
    min_peak_gap: float = 1.4,
) -> dict:
    samples_per_frame = max(1, int(round(sample_rate / fps)))
    total_frames = max(1, math.ceil(len(samples) / samples_per_frame))
    duration = round(len(samples) / sample_rate, 3)

    raw_rms = []
    for f in range(total_frames):
        start = f * samples_per_frame
        chunk = samples[start : start + samples_per_frame]
        if not chunk:
            raw_rms.append(0.0)
            continue
        mean_sq = sum(s * s for s in chunk) / len(chunk)
        raw_rms.append(math.sqrt(mean_sq) / 32768.0)

    sorted_vals = sorted(raw_rms)
    p98 = sorted_vals[min(len(sorted_vals) - 1, int(len(sorted_vals) * 0.98))] or 1e-6

    frames = []
    prev = 0.0
    for val in raw_rms:
        norm = min(1.0, val / p98)
        smoothed = norm if norm > prev else (prev * 0.65 + norm * 0.35)
        prev = smoothed
        frames.append(round(smoothed, 4))

    peaks = []
    last_peak_t = -999.0
    for i in range(1, len(frames) - 1):
        t = round(i / fps, 3)
        if (
            frames[i] >= peak_threshold
            and frames[i] >= frames[i - 1]
            and frames[i] >= frames[i + 1]
            and (t - last_peak_t) >= min_peak_gap
        ):
            peaks.append(t)
            last_peak_t = t

    return {
        "fps": fps,
        "duration": duration,
        "peak_threshold": peak_threshold,
        "peaks": peaks,
        "frames": frames,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate rms_curve.json for v4 Kinetic Manga beats.")
    parser.add_argument("audio", type=Path, help="Path to cleaned WAV/audio file")
    parser.add_argument("-o", "--output", type=Path, default=None, help="Output JSON path (default: rms_curve.json alongside audio)")
    parser.add_argument("--fps", type=int, default=30, help="Composition FPS (default: 30)")
    parser.add_argument("--threshold", type=float, default=0.72, help="Normalized peak threshold 0..1 (default: 0.72)")
    parser.add_argument("--min-gap", type=float, default=1.4, help="Minimum seconds between impact peaks (default: 1.4)")
    args = parser.parse_args()

    out_path = args.output or args.audio.with_name("rms_curve.json")
    samples, sr = load_mono_pcm16(args.audio)
    data = compute_envelope(samples, sr, fps=args.fps, peak_threshold=args.threshold, min_peak_gap=args.min_gap)

    out_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote {out_path} ({len(data['frames'])} frames @ {args.fps}fps, {len(data['peaks'])} peaks)")


if __name__ == "__main__":
    main()
