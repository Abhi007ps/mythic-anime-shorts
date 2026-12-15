#!/usr/bin/env python3
"""
Post-render YouTube Shorts loudness mastering for rendered MP4 videos.
Uses ONLY Python's standard library + FFmpeg CLI.

Copies the video stream without re-encoding (-c:v copy) and runs two-pass
FFmpeg loudnorm (I=-14:TP=-1.0:LRA=9) + soft safety limiter (alimiter=limit=0.95)
on the audio track (AAC 192k, 48kHz), writing <input>_mastered.mp4.
"""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path


TARGET_I = -14.0
TARGET_TP = -1.0
TARGET_LRA = 9.0


def extract_loudnorm_json(stderr: str) -> dict[str, str]:
    """Extract the JSON stats block emitted by FFmpeg loudnorm=print_format=json."""
    matches = re.findall(r"\{[^{}]*\"input_i\"[^{}]*\}", stderr, re.DOTALL)
    if not matches:
        raise RuntimeError("Could not parse loudnorm JSON from FFmpeg output.")
    return json.loads(matches[-1])


def master_video(input_path: Path, output_path: Path) -> tuple[dict[str, str], dict[str, str]]:
    """
    Run two-pass loudnorm + alimiter on the audio track while copying video (-c:v copy).
    Returns (pass1_stats, pass2_stats).
    """
    loudnorm_base = f"loudnorm=I={TARGET_I:g}:TP={TARGET_TP:g}:LRA={TARGET_LRA:g}"

    # Pass 1: Analyze audio loudness
    pass1_cmd = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-i",
        str(input_path),
        "-vn",
        "-af",
        f"{loudnorm_base}:print_format=json",
        "-f",
        "null",
        "-",
    ]
    pass1_res = subprocess.run(pass1_cmd, capture_output=True, text=True, check=True)
    pass1_stats = extract_loudnorm_json(pass1_res.stderr)

    # Pass 2: Linear two-pass loudnorm + soft safety limiter, copying video stream
    af_pass2 = (
        f"{loudnorm_base}"
        f":measured_I={pass1_stats['input_i']}"
        f":measured_TP={pass1_stats['input_tp']}"
        f":measured_LRA={pass1_stats['input_lra']}"
        f":measured_thresh={pass1_stats['input_thresh']}"
        f":offset={pass1_stats['target_offset']}"
        ":linear=true:print_format=json,"
        "alimiter=limit=0.95"
    )
    pass2_cmd = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-i",
        str(input_path),
        "-c:v",
        "copy",
        "-af",
        af_pass2,
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-ar",
        "48000",
        "-movflags",
        "+faststart",
        str(output_path),
    ]
    pass2_res = subprocess.run(pass2_cmd, capture_output=True, text=True, check=True)
    pass2_stats = extract_loudnorm_json(pass2_res.stderr)
    return pass1_stats, pass2_stats


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Master rendered MP4 audio to YouTube Shorts loudness (-14 LUFS) without re-encoding video."
    )
    parser.add_argument(
        "input",
        help="Path to rendered MP4 file (outputs <input>_mastered.mp4).",
    )
    args = parser.parse_args()

    input_path = Path(args.input).resolve()
    if not input_path.exists():
        print(f"Error: Input file not found: {input_path}", file=sys.stderr)
        return 1

    output_path = input_path.with_name(f"{input_path.stem}_mastered{input_path.suffix}")
    if output_path == input_path:
        print("Error: Output path matches input path.", file=sys.stderr)
        return 1

    pass1_stats, pass2_stats = master_video(input_path, output_path)

    print("=== Video Audio Mastering Summary ===")
    print(f"Input:    {input_path}")
    print(f"Output:   {output_path}")
    print("Video:    stream-copied (-c:v copy)")
    print("Audio:    AAC 192k, 48kHz, two-pass loudnorm (I=-14, TP=-1.0, LRA=9) + alimiter=0.95")
    print(
        f"Loudness: {pass1_stats.get('input_i', '?')} LUFS (TP {pass1_stats.get('input_tp', '?')} dBTP) -> "
        f"{pass2_stats.get('output_i', '?')} LUFS (TP {pass2_stats.get('output_tp', '?')} dBTP)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
