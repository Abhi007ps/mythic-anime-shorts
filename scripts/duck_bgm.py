#!/usr/bin/env python3
"""
Sidechain-duck background music against a cleaned voiceover using FFmpeg.
Uses ONLY Python's standard library + FFmpeg/FFprobe CLI.

Produces a ready-to-wire BGM file (default: bgm_ducked.mp3) with volume,
speech-triggered ducking, loop/trim, and fade-in/fade-out baked in so root
index.html can wire it at data-volume="1.0".
"""

import argparse
import subprocess
import sys
from pathlib import Path


BASE_BGM_VOLUME = 0.24
FADE_IN_SEC = 0.4
FADE_OUT_SEC = 0.8
LOOP_FADE_OUT_SEC = 0.15
DROP_DURATION_SEC = 0.55
DROP_RAMP_SEC = 0.025
SAMPLE_RATE = 48000


def probe_duration(input_path: Path) -> float:
    """Return audio duration in seconds using ffprobe."""
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(input_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    raw = res.stdout.strip()
    if not raw:
        raise RuntimeError(f"Could not determine duration for {input_path}")
    duration = float(raw)
    if duration <= 0:
        raise RuntimeError(f"Invalid duration {duration} for {input_path}")
    return duration


def build_beat_drop_filters(drop_at: list[float], target_dur: float) -> str:
    """
    Build click-free FFmpeg volume filters for crisp 0.55s beat-drop/mutes
    right before each timestamp in drop_at, followed by a clean punch-in.
    """
    valid = sorted(set(round(t, 4) for t in drop_at if 0.0 < t <= target_dur))
    if not valid:
        return ""

    filters: list[str] = []
    for t_punch in valid:
        t_start = max(0.0, t_punch - DROP_DURATION_SEC)
        t_hold_start = min(t_punch, t_start + DROP_RAMP_SEC)
        t_hold_end = max(t_hold_start, t_punch - DROP_RAMP_SEC)
        # Linear ramp down -> silence -> linear punch-in back to 1.0
        expr = (
            f"if(lt(t,{t_start:.4f}),1,"
            f"if(lt(t,{t_hold_start:.4f}),max(0,1-(t-{t_start:.4f})/{DROP_RAMP_SEC:.4f}),"
            f"if(lt(t,{t_hold_end:.4f}),0,"
            f"if(lt(t,{t_punch:.4f}),min(1,(t-{t_hold_end:.4f})/{DROP_RAMP_SEC:.4f}),1))))"
        )
        filters.append(f"volume='{expr}':eval=frame")
    return "," + ",".join(filters)


def duck_bgm(
    voice_path: Path,
    bgm_path: Path,
    out_path: Path,
    tail: float = 0.05,
    loop: bool = True,
    drop_at: list[float] | None = None,
) -> tuple[float, float, float, list[float]]:
    """
    Loop/trim BGM to voice duration + tail, sidechain-duck with voiceover,
    optionally apply 0.55s beat-drops before --drop-at timestamps,
    apply 0.4s fade-in and fade-out (0.15s in loop mode, 0.8s otherwise),
    and write to out_path.
    Returns (voice_duration, target_duration, fade_out, applied_drops).
    """
    voice_dur = probe_duration(voice_path)
    target_dur = voice_dur + max(0.0, tail)

    fade_in = min(FADE_IN_SEC, target_dur * 0.25)
    raw_fade_out = LOOP_FADE_OUT_SEC if loop else FADE_OUT_SEC
    fade_out = min(raw_fade_out, target_dur * 0.5)
    fade_out_start = max(0.0, target_dur - fade_out)

    applied_drops = sorted(set(round(t, 4) for t in (drop_at or []) if 0.0 < t <= target_dur))
    drop_chain = build_beat_drop_filters(applied_drops, target_dur)

    # [0:a] is looped BGM; [1:a] is voiceover sidechain key.
    # Base BGM level 0.24; threshold=0.0316 (-30dB), ratio=2.2 ducks -16 LUFS speech
    # by ~7.6 dB (0.24 -> ~0.10) with 25ms attack and 300ms release.
    filter_complex = (
        f"[0:a]aformat=sample_rates={SAMPLE_RATE}:channel_layouts=stereo,"
        f"asetpts=PTS-STARTPTS,"
        f"apad=whole_dur={target_dur:.6f},"
        f"atrim=0:{target_dur:.6f},asetpts=PTS-STARTPTS,"
        f"volume={BASE_BGM_VOLUME}[bgm];"
        f"[1:a]aformat=sample_rates={SAMPLE_RATE}:channel_layouts=stereo,"
        f"asetpts=PTS-STARTPTS,"
        f"apad=whole_dur={target_dur:.6f},"
        f"atrim=0:{target_dur:.6f},asetpts=PTS-STARTPTS[vo];"
        "[bgm][vo]sidechaincompress="
        "threshold=0.0316:ratio=2.2:attack=25:release=300:"
        "makeup=1:knee=4:detection=rms:level_sc=1"
        f"{drop_chain},"
        f"apad=whole_dur={target_dur:.6f},"
        f"atrim=0:{target_dur:.6f},asetpts=PTS-STARTPTS,"
        f"afade=t=in:st=0:d={fade_in:.6f},"
        f"afade=t=out:st={fade_out_start:.6f}:d={fade_out:.6f}[out]"
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    ext = out_path.suffix.lower()
    if ext == ".wav":
        codec_args = ["-c:a", "pcm_s16le"]
    else:
        codec_args = ["-c:a", "libmp3lame", "-b:a", "192k"]

    cmd = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-stream_loop",
        "-1",
        "-i",
        str(bgm_path),
        "-i",
        str(voice_path),
        "-filter_complex",
        filter_complex,
        "-map",
        "[out]",
        "-ar",
        str(SAMPLE_RATE),
        *codec_args,
        str(out_path),
    ]
    subprocess.run(cmd, check=True)
    return voice_dur, target_dur, fade_out, applied_drops


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Loop/trim BGM and sidechain-duck it against voiceover_clean.wav."
    )
    parser.add_argument(
        "--voice",
        required=True,
        help="Path to cleaned voiceover WAV (e.g. episodes/ep01/voiceover_clean.wav).",
    )
    parser.add_argument(
        "--bgm",
        required=True,
        help="Path to source BGM track (e.g. shared/bgm/bgm-heroic.mp3).",
    )
    parser.add_argument(
        "--out",
        required=True,
        help="Output path (e.g. episodes/ep01/assets/bgm_ducked.mp3).",
    )
    parser.add_argument(
        "--tail",
        type=float,
        default=None,
        help="Extra tail padding in seconds after voiceover ends (default: 0.05 with --loop, 0.5 with --no-loop).",
    )
    parser.add_argument(
        "--loop",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Keep final BGM fade minimal (0.15s) for seamless Short looping (default: enabled).",
    )
    parser.add_argument(
        "--drop-at",
        type=float,
        nargs="+",
        action="extend",
        default=[],
        help="Optional timestamp(s) in seconds for a crisp 0.55s musical beat-drop/mute before a punch-in.",
    )
    args = parser.parse_args()

    voice_path = Path(args.voice).resolve()
    bgm_path = Path(args.bgm).resolve()
    out_path = Path(args.out).resolve()

    if not voice_path.exists():
        print(f"Error: Voiceover file not found: {voice_path}", file=sys.stderr)
        return 1
    if not bgm_path.exists():
        print(f"Error: BGM file not found: {bgm_path}", file=sys.stderr)
        return 1

    tail = args.tail if args.tail is not None else (0.05 if args.loop else 0.5)
    voice_dur, target_dur, fade_out, applied_drops = duck_bgm(
        voice_path, bgm_path, out_path, tail=tail, loop=args.loop, drop_at=args.drop_at
    )
    out_dur = probe_duration(out_path)

    print("=== Sidechain BGM Ducking Summary ===")
    print(f"Voiceover: {voice_path} ({voice_dur:.2f}s)")
    print(f"BGM Input: {bgm_path}")
    print(f"Output:    {out_path} ({out_dur:.2f}s, target {target_dur:.2f}s)")
    print(
        f"Settings:  base=0.24, duck~0.10, attack=25ms, release=300ms, "
        f"fade-in=0.4s, fade-out={fade_out:.2f}s (loop={'on' if args.loop else 'off'})"
    )
    if applied_drops:
        drops_str = ", ".join(f"{max(0.0, t - DROP_DURATION_SEC):.2f}s->{t:.2f}s" for t in applied_drops)
        print(f"BeatDrops: {len(applied_drops)} x 0.55s mute+punch-in ({drops_str})")
    print('HTML Wire: <audio ... src="assets/bgm_ducked.mp3" data-volume="1.0">')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
