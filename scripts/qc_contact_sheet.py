#!/usr/bin/env python3
"""
Automated Visual Contact-Sheet QC generator for HyperFrames episodes.
Uses ONLY Python standard library, Pillow (.venv), FFmpeg CLI, and HyperFrames CLI.

Captures Frame 0 (0.0s), beat midpoints, transition overlap frames, and the final
frame (duration - 0.05s) into a stamped contact sheet at episodes/<ep>/qc_sheet.png.
"""

import argparse
import html.parser
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def ensure_pillow():
    """Import Pillow, re-execing with .venv Python if invoked from a system Python without PIL."""
    try:
        from PIL import Image, ImageDraw, ImageFont
        return Image, ImageDraw, ImageFont
    except ImportError:
        repo_root = Path(__file__).resolve().parent.parent
        venv_py = repo_root / ".venv" / "Scripts" / "python.exe"
        if not venv_py.exists():
            venv_py = repo_root / ".venv" / "bin" / "python"
        if venv_py.exists() and Path(sys.executable).resolve() != venv_py.resolve():
            res = subprocess.run([str(venv_py), *sys.argv])
            sys.exit(res.returncode)
        raise RuntimeError(
            "Pillow is required. Run with .venv\\Scripts\\python.exe scripts/qc_contact_sheet.py"
        )


class ClipParser(html.parser.HTMLParser):
    """Extract composition clips and durations from root index.html."""

    def __init__(self) -> None:
        super().__init__()
        self.beats: list[dict] = []
        self.max_end: float = 0.0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag != "div":
            return
        attr_map = dict(attrs)
        comp_id = attr_map.get("data-composition-id")
        if not comp_id:
            return
        try:
            start = float(attr_map.get("data-start") or 0.0)
            duration = float(attr_map.get("data-duration") or 0.0)
        except ValueError:
            return
        end = start + duration
        if end > self.max_end:
            self.max_end = end

        kind = attr_map.get("data-track-kind", "")
        if comp_id == "main" or comp_id.startswith("vfx-") or kind == "captions" or comp_id == "captions":
            return
        if duration > 0:
            self.beats.append(
                {
                    "id": comp_id,
                    "start": start,
                    "duration": duration,
                    "end": end,
                }
            )


def parse_episode_timeline(episode_dir: Path) -> tuple[list[dict], float]:
    """Parse beats and total duration from index.html."""
    index_path = episode_dir / "index.html"
    if not index_path.exists():
        raise FileNotFoundError(f"index.html not found in {episode_dir}")
    parser = ClipParser()
    parser.feed(index_path.read_text(encoding="utf-8"))
    beats = sorted(parser.beats, key=lambda b: b["start"])
    total_dur = parser.max_end if parser.max_end > 0 else (beats[-1]["end"] if beats else 10.0)
    return beats, total_dur


def build_sample_plan(beats: list[dict], total_dur: float) -> list[tuple[float, str]]:
    """
    Build up to 12 deterministic sample timestamps:
    - Tile 1: Frame 0 (0.0s) Cold Open (always pinned)
    - Middle 10 tiles: beat midpoints, transition overlaps, and evenly spaced samples
    - Final tile (Tile 12): Final frame (max(0.0, duration - 0.05)) Loop End (always pinned)
    """
    first_sample = (0.0, "Cold Open")
    end_t = round(max(0.0, total_dur - 0.05), 3)
    last_sample = (end_t, "Loop End")

    if end_t < 0.03:
        return [first_sample]

    candidates: list[tuple[float, str]] = []
    for idx, beat in enumerate(beats):
        mid = beat["start"] + beat["duration"] * 0.5
        candidates.append((round(mid, 3), f"{beat['id']} Mid"))
        if idx + 1 < len(beats):
            nxt = beats[idx + 1]
            if nxt["start"] < beat["end"]:
                trans_t = (nxt["start"] + beat["end"]) * 0.5
            else:
                trans_t = nxt["start"]
            candidates.append((round(trans_t, 3), f"Cut -> {nxt['id']}"))

    # Deduplicate middle candidates and exclude anything too close to pinned endpoints
    candidates.sort(key=lambda x: x[0])
    middle: list[tuple[float, str]] = []
    for t, label in candidates:
        if abs(t - first_sample[0]) < 0.03 or abs(t - last_sample[0]) < 0.03:
            continue
        if middle and abs(t - middle[-1][0]) < 0.03:
            continue
        middle.append((t, label))

    if len(middle) > 10:
        selected_indices = [round(i * (len(middle) - 1) / 9.0) for i in range(10)]
        middle = [middle[i] for i in selected_indices]
    elif len(middle) < 10 and end_t >= 0.4:
        # Backfill with evenly spaced timestamps so standard sheets have 10 middle tiles
        for i in range(1, 11):
            if len(middle) >= 10:
                break
            even_t = round(end_t * (i / 11.0), 3)
            if abs(even_t - first_sample[0]) < 0.03 or abs(even_t - last_sample[0]) < 0.03:
                continue
            if any(abs(even_t - existing_t) < 0.03 for existing_t, _ in middle):
                continue
            middle.append((even_t, f"Sample {even_t:.2f}s"))
        middle.sort(key=lambda x: x[0])

    return [first_sample, *middle[:10], last_sample]


def build_transitions_plan(
    episode_dir: Path, beats: list[dict], total_dur: float
) -> list[tuple[float, str]]:
    """
    Build transition-audit sample plan:
    - Frame 0 (0.00s)
    - 3-frame micro-burst (cut - 0.12s, cut, cut + 0.12s) at key scene boundaries
    - Every (On-screen text:) beat from captions_locked.json / parsed_script.json
    - Final frame (duration - 0.05s)
    """
    samples: list[tuple[float, str]] = [(0.0, "Frame 0 (Cold Open)")]

    boundaries: list[tuple[float, str]] = []
    for idx in range(len(beats) - 1):
        prev_b = beats[idx]
        next_b = beats[idx + 1]
        if next_b["start"] < prev_b["end"]:
            cut = (next_b["start"] + prev_b["end"]) * 0.5
        else:
            cut = next_b["start"]
        boundaries.append((cut, next_b["id"]))

    # Select up to 6 key boundaries (always including first and last) to keep grid readable
    if len(boundaries) > 6:
        step = (len(boundaries) - 1) / 5.0
        selected_indices = sorted(set(round(i * step) for i in range(6)))
        boundaries = [boundaries[i] for i in selected_indices]

    max_t = max(0.0, total_dur - 0.05)
    for cut, next_id in boundaries:
        samples.append((round(max(0.0, cut - 0.12), 3), f"{next_id} -0.12s"))
        samples.append((round(min(max_t, cut), 3), f"{next_id} Cut"))
        samples.append((round(min(max_t, cut + 0.12), 3), f"{next_id} +0.12s"))

    # Add every (On-screen text:) beat
    cap_locked = episode_dir / "captions_locked.json"
    parsed_script = episode_dir / "parsed_script.json"
    on_screen_items: list[tuple[float, str]] = []
    if cap_locked.exists():
        try:
            data = json.loads(cap_locked.read_text(encoding="utf-8"))
            for trig in data.get("on_screen_triggers", []):
                t = float(trig.get("trigger_time", trig.get("section_start", 0.0))) + 0.15
                txt = str(trig.get("text", "Stamp"))[:18]
                on_screen_items.append((round(min(max_t, t), 3), f"Stamp: {txt}"))
        except Exception:
            pass
    elif parsed_script.exists():
        try:
            data = json.loads(parsed_script.read_text(encoding="utf-8"))
            for beat in data.get("on_screen_beats", []):
                t = float(beat.get("section_start", 0.0)) + 0.25
                txt = str(beat.get("text", "Stamp"))[:18]
                on_screen_items.append((round(min(max_t, t), 3), f"Stamp: {txt}"))
        except Exception:
            pass

    samples.extend(on_screen_items)
    samples.append((round(max_t, 3), "Final Frame (Loop)"))
    return samples


def capture_via_hyperframes(
    episode_dir: Path, samples: list[tuple[float, str]], tmp_dir: Path
) -> list[Path] | None:
    """Capture exact timestamps using `npx hyperframes snapshot --at ... --no-end --json`."""
    npx_cmd = "npx.cmd" if os.name == "nt" else "npx"
    at_arg = ",".join(f"{t:.3f}".rstrip("0").rstrip(".") or "0" for t, _ in samples)
    cmd = [
        npx_cmd,
        "hyperframes",
        "snapshot",
        "--at",
        at_arg,
        "--no-end",
        "--out",
        str(tmp_dir),
        "--json",
    ]
    res = subprocess.run(cmd, cwd=str(episode_dir), capture_output=True, text=True)
    if res.returncode != 0:
        return None

    # Parse JSON envelope from stdout (fallback to scanning PNGs sorted by name/time)
    try:
        data = json.loads(res.stdout)
        frames = data.get("frames") or data.get("files") or []
        paths = [Path(f["path"] if isinstance(f, dict) else f) for f in frames]
        if len(paths) == len(samples) and all(p.exists() for p in paths):
            return paths
    except Exception:
        pass

    pngs = sorted(tmp_dir.glob("*.png"))
    if len(pngs) == len(samples):
        return pngs
    return None


def capture_via_ffmpeg(
    episode_dir: Path, samples: list[tuple[float, str]], tmp_dir: Path
) -> list[Path]:
    """Fallback: extract frames from the latest rendered MP4 using FFmpeg."""
    renders_dir = episode_dir / "renders"
    mp4s = sorted(renders_dir.glob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True) if renders_dir.exists() else []
    if not mp4s:
        raise RuntimeError(
            f"HyperFrames snapshot failed and no rendered MP4 found in {renders_dir}."
        )
    mp4_path = mp4s[0]
    out_paths: list[Path] = []
    for idx, (t, _) in enumerate(samples):
        out_png = tmp_dir / f"frame_{idx:02d}.png"
        cmd = [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-ss",
            f"{t:.3f}",
            "-i",
            str(mp4_path),
            "-frames:v",
            "1",
            str(out_png),
        ]
        subprocess.run(cmd, check=True)
        out_paths.append(out_png)
    return out_paths


def build_contact_sheet(
    episode_name: str,
    samples: list[tuple[float, str]],
    frame_paths: list[Path],
    out_path: Path,
    title_prefix: str = "QC Contact Sheet",
    cols_override: int | None = None,
) -> None:
    """Assemble stamped contact sheet PNG using Pillow."""
    Image, ImageDraw, ImageFont = ensure_pillow()

    n = len(frame_paths)
    cols = cols_override if cols_override else (4 if n > 9 else 3)
    rows = math.ceil(n / cols)

    tile_w, tile_h = 360, 640
    pad = 18
    header_h = 54
    sheet_w = cols * tile_w + (cols + 1) * pad
    sheet_h = header_h + rows * tile_h + (rows + 1) * pad

    sheet = Image.new("RGB", (sheet_w, sheet_h), (11, 10, 18))
    draw = ImageDraw.Draw(sheet)

    try:
        font_header = ImageFont.truetype("arialbd.ttf", 22)
        font_label = ImageFont.truetype("arialbd.ttf", 16)
    except OSError:
        font_header = ImageFont.load_default()
        font_label = ImageFont.load_default()

    draw.text(
        (pad, 14),
        f"{title_prefix} — {episode_name} ({n} key frames)",
        fill=(255, 210, 74),
        font=font_header,
    )

    for idx, ((t, label), img_path) in enumerate(zip(samples, frame_paths)):
        r = idx // cols
        c = idx % cols
        x0 = pad + c * (tile_w + pad)
        y0 = header_h + pad + r * (tile_h + pad)

        with Image.open(img_path) as im:
            tile = im.convert("RGB").resize((tile_w, tile_h), Image.Resampling.LANCZOS)
        sheet.paste(tile, (x0, y0))

        # Crisp border around tile
        draw.rectangle([x0 - 1, y0 - 1, x0 + tile_w, y0 + tile_h], outline=(58, 52, 82), width=2)

        # Stamp timestamp + beat label pill
        stamp = f"{t:.2f}s | {label}"
        bbox = draw.textbbox((0, 0), stamp, font=font_label)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        pill_x1 = min(x0 + tile_w - 8, x0 + 8 + tw + 16)
        draw.rectangle([x0 + 8, y0 + 8, pill_x1, y0 + 8 + th + 12], fill=(10, 9, 16))
        draw.rectangle([x0 + 8, y0 + 8, pill_x1, y0 + 8 + th + 12], outline=(255, 210, 74), width=1)
        draw.text((x0 + 16, y0 + 13), stamp, fill=(255, 245, 210), font=font_label)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, format="PNG")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate a stamped QC contact sheet (qc_sheet.png) for an episode."
    )
    parser.add_argument("episode", help="Path to episode directory (e.g. episodes/ep01).")
    parser.add_argument(
        "--out",
        default=None,
        help="Optional output PNG path (default: <episode>/qc_sheet.png or qc_transitions.png).",
    )
    parser.add_argument(
        "--transitions",
        action="store_true",
        help="Capture 3-frame micro-bursts (cut-0.12s, cut, cut+0.12s) at scene boundaries + Frame 0, Final, and On-screen text beats into qc_transitions.png.",
    )
    args = parser.parse_args()

    episode_dir = Path(args.episode).resolve()
    if not episode_dir.exists():
        print(f"Error: Episode directory not found: {episode_dir}", file=sys.stderr)
        return 1

    default_name = "qc_transitions.png" if args.transitions else "qc_sheet.png"
    out_path = Path(args.out).resolve() if args.out else (episode_dir / default_name)
    beats, total_dur = parse_episode_timeline(episode_dir)
    if args.transitions:
        samples = build_transitions_plan(episode_dir, beats, total_dur)
        title_prefix = "QC Transition Micro-Bursts"
        cols_override = 3
    else:
        samples = build_sample_plan(beats, total_dur)
        title_prefix = "QC Contact Sheet"
        cols_override = None

    tmp_dir = Path(tempfile.mkdtemp(prefix="hf_qc_"))
    try:
        frame_paths = capture_via_hyperframes(episode_dir, samples, tmp_dir)
        source = "hyperframes snapshot"
        if frame_paths is None:
            frame_paths = capture_via_ffmpeg(episode_dir, samples, tmp_dir)
            source = "ffmpeg mp4 fallback"

        build_contact_sheet(
            episode_dir.name,
            samples,
            frame_paths,
            out_path,
            title_prefix=title_prefix,
            cols_override=cols_override,
        )
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)

    print(f"=== {title_prefix} Generated ===")
    print(f"Episode:  {episode_dir}")
    print(f"Source:   {source}")
    print(f"Samples:  {len(samples)} frames (0.00s -> {total_dur - 0.05:.2f}s)")
    print(f"Output:   {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
