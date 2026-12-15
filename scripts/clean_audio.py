#!/usr/bin/env python3
"""
Automatic dead-pause removal & voice polish for episode voiceovers.
Uses ONLY Python's standard library + FFmpeg/FFprobe CLI.

Outputs `voiceover_clean.wav` in the same folder as the input file
(never overwrites the original raw voiceover).
"""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path


PACE_TARGETS = {
    "fast": 0.16,
    "story": 0.25,
}
LEAD_IN_PAD = 0.06
TAIL_PAD = 0.10
LOOP_LEAD_PAD = 0.05
LOOP_TAIL_PAD = 0.05
LOOP_MAX_COMBINED_SILENCE = 0.12
CROSSFADE_SEC = 0.015
EDGE_EPS = 0.05


def normalize_threshold(value: str) -> str:
    """Normalize threshold string like '-35' or '-35dB' to '-35dB'."""
    v = value.strip()
    if not v.lower().endswith("db"):
        v = f"{v}dB"
    return v


def probe_audio(input_path: Path) -> tuple[float, int]:
    """Return (duration_seconds, sample_rate) using ffprobe."""
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-select_streams",
        "a:0",
        "-show_entries",
        "stream=sample_rate:format=duration",
        "-of",
        "default=noprint_wrappers=1",
        str(input_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    duration = None
    sample_rate = 48000
    for line in res.stdout.splitlines():
        if line.startswith("duration="):
            duration = float(line.split("=", 1)[1].strip())
        elif line.startswith("sample_rate="):
            val = line.split("=", 1)[1].strip()
            if val.isdigit():
                sample_rate = int(val)
    if duration is None or duration <= 0:
        raise RuntimeError(f"Could not determine audio duration for {input_path}")
    return duration, sample_rate


def detect_silences(
    input_path: Path, threshold: str, min_silence: float, total_duration: float
) -> list[tuple[float, float]]:
    """Run FFmpeg silencedetect and return list of (start, end) silence intervals."""
    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-i",
        str(input_path),
        "-af",
        f"silencedetect=noise={threshold}:d={min_silence}",
        "-f",
        "null",
        "-",
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)

    silences: list[tuple[float, float]] = []
    current_start: float | None = None

    start_re = re.compile(r"silence_start:\s*([0-9.+-eE]+)")
    end_re = re.compile(r"silence_end:\s*([0-9.+-eE]+)")

    for line in res.stderr.splitlines():
        m_start = start_re.search(line)
        if m_start:
            current_start = max(0.0, float(m_start.group(1)))
            continue
        m_end = end_re.search(line)
        if m_end and current_start is not None:
            end_val = min(total_duration, float(m_end.group(1)))
            if end_val > current_start:
                silences.append((current_start, end_val))
            current_start = None

    if current_start is not None and total_duration > current_start:
        silences.append((current_start, total_duration))

    return silences


def build_speech_segments(
    silences: list[tuple[float, float]],
    total_duration: float,
    target_pause: float,
    min_silence: float,
    loop: bool = True,
) -> tuple[list[tuple[float, float]], int, bool, bool]:
    """
    Convert detected silence intervals into padded speech segments.
    Returns (segments, pauses_tightened, trimmed_leading, trimmed_trailing).
    """
    if not silences:
        return [(0.0, total_duration)], 0, False, False

    remaining = list(silences)
    trimmed_leading = False
    trimmed_trailing = False

    audio_start = 0.0
    lead_pad_edge = LOOP_LEAD_PAD if loop else LEAD_IN_PAD
    if remaining and remaining[0][0] <= EDGE_EPS:
        _, lead_end = remaining.pop(0)
        audio_start = max(0.0, lead_end - lead_pad_edge)
        trimmed_leading = True

    end_tail_pad = LOOP_TAIL_PAD if loop else TAIL_PAD
    audio_end = total_duration
    if remaining and remaining[-1][1] >= total_duration - EDGE_EPS:
        trail_start, _ = remaining.pop()
        audio_end = min(total_duration, trail_start + end_tail_pad)
        trimmed_trailing = True

    if audio_end <= audio_start:
        raise RuntimeError("No speech detected after trimming leading/trailing silence.")

    mid_silences = [
        (s, e)
        for (s, e) in remaining
        if s > audio_start and e < audio_end and (e - s) >= min_silence
    ]

    if not mid_silences:
        return [(audio_start, audio_end)], 0, trimmed_leading, trimmed_trailing

    # Distribute any extra pause beyond (TAIL_PAD + LEAD_IN_PAD - CROSSFADE_SEC)
    # evenly into tail and lead-in so acrossfade leaves exact `target_pause`.
    base_gap = LEAD_IN_PAD + TAIL_PAD - CROSSFADE_SEC
    extra = max(0.0, target_pause - base_gap)
    tail_pad = TAIL_PAD + extra / 2.0
    lead_pad = LEAD_IN_PAD + extra / 2.0

    segments: list[tuple[float, float]] = []
    cur_start = audio_start
    pauses_tightened = 0

    for s_start, s_end in mid_silences:
        seg_end = s_start + tail_pad
        next_start = s_end - lead_pad
        if seg_end >= next_start:
            # Silence is shorter than desired padding+crossfade; skip tightening
            continue
        if seg_end > cur_start + 0.02:
            segments.append((cur_start, seg_end))
            cur_start = next_start
            pauses_tightened += 1

    if audio_end > cur_start + 0.02:
        segments.append((cur_start, audio_end))

    return segments, pauses_tightened, trimmed_leading, trimmed_trailing


def build_polish_chain(denoise: bool) -> list[str]:
    """Build the vocal polish filter chain (excluding loudnorm)."""
    filters: list[str] = []
    if denoise:
        filters.append("afftdn=nf=-25")
    filters.extend(
        [
            "highpass=f=80",
            "equalizer=f=3000:t=q:w=1.2:g=2.5",
            "acompressor=threshold=-18dB:ratio=2.5:attack=10:release=120",
        ]
    )
    return filters


def extract_loudnorm_json(stderr: str) -> dict[str, str]:
    """Extract the JSON stats block emitted by FFmpeg loudnorm=print_format=json."""
    matches = re.findall(r"\{[^{}]*\"input_i\"[^{}]*\}", stderr, re.DOTALL)
    if not matches:
        raise RuntimeError("Could not parse loudnorm JSON from FFmpeg output.")
    return json.loads(matches[-1])


def render_cleaned_audio(
    input_path: Path,
    output_path: Path,
    segments: list[tuple[float, float]],
    sample_rate: int,
    denoise: bool = True,
) -> dict[str, str]:
    """Trim, crossfade, polish, and two-pass normalize (-16 LUFS) into output_path."""
    lines: list[str] = []
    for idx, (start, end) in enumerate(segments):
        lines.append(
            f"[0:a]atrim=start={start:.6f}:end={end:.6f},asetpts=PTS-STARTPTS[s{idx}]"
        )

    if len(segments) == 1:
        last_label = "s0"
    else:
        prev = "s0"
        for idx in range(1, len(segments)):
            out_label = f"a{idx}"
            lines.append(
                f"[{prev}][s{idx}]acrossfade=d={CROSSFADE_SEC:.3f}:c1=tri:c2=tri[{out_label}]"
            )
            prev = out_label
        last_label = prev

    polish = ",".join(build_polish_chain(denoise=denoise))

    # Pass 1: Measure loudness after trimming + vocal polish
    pass1_filter = "; ".join(
        lines + [f"[{last_label}]{polish},loudnorm=I=-16:TP=-1.5:LRA=11:print_format=json[out]"]
    )
    pass1_cmd = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-i",
        str(input_path),
        "-filter_complex",
        pass1_filter,
        "-map",
        "[out]",
        "-ar",
        str(sample_rate),
        "-f",
        "null",
        "-",
    ]
    pass1_res = subprocess.run(pass1_cmd, capture_output=True, text=True, check=True)
    stats = extract_loudnorm_json(pass1_res.stderr)

    # Pass 2: Apply linear two-pass normalization to exact -16 LUFS
    loudnorm_pass2 = (
        "loudnorm=I=-16:TP=-1.5:LRA=11"
        f":measured_I={stats['input_i']}"
        f":measured_TP={stats['input_tp']}"
        f":measured_LRA={stats['input_lra']}"
        f":measured_thresh={stats['input_thresh']}"
        f":offset={stats['target_offset']}"
        ":linear=true:print_format=json"
    )
    pass2_filter = "; ".join(lines + [f"[{last_label}]{polish},{loudnorm_pass2}[out]"])
    pass2_cmd = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-i",
        str(input_path),
        "-filter_complex",
        pass2_filter,
        "-map",
        "[out]",
        "-ar",
        str(sample_rate),
        "-c:a",
        "pcm_s16le",
        str(output_path),
    ]
    pass2_res = subprocess.run(pass2_cmd, capture_output=True, text=True, check=True)
    return extract_loudnorm_json(pass2_res.stderr)


def measure_edge_silences(
    audio_path: Path, threshold: str, duration: float
) -> tuple[float, float]:
    """Measure (leading_silence, trailing_silence) in seconds on rendered audio."""
    silences = detect_silences(audio_path, threshold, 0.01, duration)
    lead_sil = 0.0
    trail_sil = 0.0
    if silences and silences[0][0] <= 0.02:
        lead_sil = silences[0][1]
    if silences and silences[-1][1] >= duration - 0.02:
        trail_sil = max(0.0, duration - silences[-1][0])
    return lead_sil, trail_sil


def enforce_loop_seam(
    output_path: Path, threshold: str, sample_rate: int
) -> tuple[float, float, float]:
    """
    Ensure leading_silence + trailing_silence <= LOOP_MAX_COMBINED_SILENCE (0.12s).
    Returns (leading_silence, trailing_silence, new_duration).
    """
    dur, _ = probe_audio(output_path)
    lead_sil, trail_sil = measure_edge_silences(output_path, threshold, dur)
    combined = lead_sil + trail_sil
    if combined > LOOP_MAX_COMBINED_SILENCE and dur > combined + 0.1:
        trim_start = max(0.0, lead_sil - LOOP_LEAD_PAD) if lead_sil > LOOP_LEAD_PAD else 0.0
        trim_end = dur - max(0.0, trail_sil - LOOP_TAIL_PAD) if trail_sil > LOOP_TAIL_PAD else dur
        # If still over 0.12s (e.g. one side was 0.08s and other 0.05s), trim proportionally
        if (lead_sil - trim_start) + (dur - trim_end) > LOOP_MAX_COMBINED_SILENCE:
            half = LOOP_MAX_COMBINED_SILENCE / 2.0
            trim_start = max(0.0, lead_sil - half)
            trim_end = dur - max(0.0, trail_sil - half)
        if trim_end > trim_start + 0.1:
            tmp_path = output_path.with_name(f"{output_path.stem}_seam_tmp{output_path.suffix}")
            cmd = [
                "ffmpeg",
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-i",
                str(output_path),
                "-af",
                f"atrim=start={trim_start:.6f}:end={trim_end:.6f},asetpts=PTS-STARTPTS",
                "-ar",
                str(sample_rate),
                "-c:a",
                "pcm_s16le",
                str(tmp_path),
            ]
            subprocess.run(cmd, check=True)
            tmp_path.replace(output_path)
            dur, _ = probe_audio(output_path)
            lead_sil, trail_sil = measure_edge_silences(output_path, threshold, dur)
    return lead_sil, trail_sil, dur


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Remove dead pauses and polish voiceover audio using FFmpeg."
    )
    parser.add_argument(
        "input",
        help="Path to raw voiceover (.wav or .mp3) inside an episode folder.",
    )
    parser.add_argument(
        "--pace",
        choices=["fast", "story"],
        default="fast",
        help="Target pause duration: 'fast' (0.16s, default) or 'story' (0.25s).",
    )
    parser.add_argument(
        "--threshold",
        default="-35dB",
        help="Silence threshold in dB (default: -35dB).",
    )
    parser.add_argument(
        "--min-silence",
        type=float,
        default=0.35,
        help="Minimum silence duration in seconds to tighten (default: 0.35).",
    )
    parser.add_argument(
        "--no-denoise",
        action="store_true",
        help="Skip afftdn=nf=-25 noise reduction (use if raw audio is already studio-clean).",
    )
    parser.add_argument(
        "--loop",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Trim trailing silence tightly (max 0.05s tail) for seamless Short looping (default: enabled).",
    )
    args = parser.parse_args()

    input_path = Path(args.input).resolve()
    if not input_path.exists():
        print(f"Error: Input file not found: {input_path}", file=sys.stderr)
        return 1

    output_path = input_path.parent / "voiceover_clean.wav"
    if input_path == output_path:
        print(
            "Error: Input is already 'voiceover_clean.wav'. Pass the raw voiceover file so it is never overwritten.",
            file=sys.stderr,
        )
        return 1

    threshold = normalize_threshold(args.threshold)
    target_pause = PACE_TARGETS[args.pace]
    denoise = not args.no_denoise

    orig_duration, sample_rate = probe_audio(input_path)
    detect_min = 0.02 if args.loop else min(0.05, args.min_silence)
    silences = detect_silences(input_path, threshold, detect_min, orig_duration)
    segments, pauses_tightened, trimmed_lead, trimmed_trail = build_speech_segments(
        silences, orig_duration, target_pause, args.min_silence, loop=args.loop
    )

    loud_stats = render_cleaned_audio(
        input_path, output_path, segments, sample_rate, denoise=denoise
    )
    clean_duration, _ = probe_audio(output_path)

    lead_sil = 0.0
    trail_sil = 0.0
    if args.loop:
        lead_sil, trail_sil, clean_duration = enforce_loop_seam(
            output_path, threshold, sample_rate
        )
    else:
        lead_sil, trail_sil = measure_edge_silences(output_path, threshold, clean_duration)
    combined_ms = (lead_sil + trail_sil) * 1000.0

    dead_air_removed = max(0.0, orig_duration - clean_duration)
    pct_removed = (dead_air_removed / orig_duration * 100.0) if orig_duration > 0 else 0.0

    print("=== Voiceover Cleanup Summary ===")
    print(f"Input:            {input_path}")
    print(f"Output:           {output_path}")
    print(f"Pace Mode:        {args.pace} (target pause: {target_pause:.2f}s, threshold: {threshold})")
    print(f"Vocal Polish:     denoise={'on (afftdn=-25)' if denoise else 'off'}, highpass=80Hz, eq=3kHz(+2.5dB), comp=-18dB")
    print(f"Loudness:         {loud_stats.get('input_i', '?')} LUFS -> {loud_stats.get('output_i', '?')} LUFS (TP: {loud_stats.get('output_tp', '?')} dBTP)")
    print(f"Duration:         {orig_duration:.2f}s -> {clean_duration:.2f}s")
    print(f"Dead Air Removed: {dead_air_removed:.2f}s ({pct_removed:.1f}%)")
    print(f"Pauses Tightened: {pauses_tightened} (leading trimmed: {trimmed_lead}, trailing trimmed: {trimmed_trail})")
    print(f"Loop Seam Gap:    {combined_ms:.1f} ms (lead: {lead_sil*1000:.1f} ms + tail: {trail_sil*1000:.1f} ms, loop={'on <=120ms' if args.loop else 'off'})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
