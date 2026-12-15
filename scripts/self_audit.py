#!/usr/bin/env python3
"""
Fast, CPU-friendly deterministic pre-render self-audit for mythic-anime-shorts.
Uses ONLY Python's standard library + FFmpeg/FFprobe CLI.

Checks:
1. Timeline & Transition Continuity (zero gaps, 0.25s-0.40s alternating-track
   overlaps, increasing z-index, smooth GSAP eases on whip/zoom curves).
2. GSAP & Asset Integrity (no Math.random(), no repeat: -1, no <audio> inside
   compositions/*.html, all local image/audio/font paths exist).
3. Text Collision & Overflow (On-screen stamps vs lower-third VO captions never
   share vertical zones; Devanagari containers enforce line-height >= 1.35 and
   padding-block >= 10px).
4. Loop Seam Audio (when Loop Check: is present, voiceover_clean.wav combined
   start+end silence <= 0.15s).
"""

from __future__ import annotations

import argparse
import html.parser
import json
import re
import subprocess
import sys
from pathlib import Path

DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
URL_CSS_RE = re.compile(r"url\(\s*['\"]?([^'\")]+)['\"]?\s*\)", re.IGNORECASE)
ATTR_SRC_RE = re.compile(r"""(?:src|data-composition-src)\s*=\s*["']([^"']+)["']""", re.IGNORECASE)
ZINDEX_RE = re.compile(r"z-index\s*:\s*(-?\d+)", re.IGNORECASE)
LINEAR_EASE_RE = re.compile(r"""ease\s*:\s*["'](?:none|linear)["']""", re.IGNORECASE)
WHIP_ZOOM_RE = re.compile(r"(?:scale\s*:\s*1\.[3-9]|scale\s*:\s*[2-9]|clipPath|whip|zoom)", re.IGNORECASE)


class IndexClipParser(html.parser.HTMLParser):
    """Parse scene clips with line numbers from root index.html."""

    def __init__(self) -> None:
        super().__init__()
        self.scenes: list[dict] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag != "div":
            return
        attr_map = dict(attrs)
        comp_id = attr_map.get("data-composition-id")
        if not comp_id:
            return
        kind = (attr_map.get("data-track-kind") or "").lower()
        if comp_id == "main" or comp_id.startswith("vfx-") or comp_id == "captions" or kind == "captions":
            return
        try:
            start = float(attr_map.get("data-start") or 0.0)
            duration = float(attr_map.get("data-duration") or 0.0)
        except ValueError:
            return
        track_raw = attr_map.get("data-track-index")
        track_idx = int(track_raw) if track_raw and track_raw.lstrip("-").isdigit() else None
        style = attr_map.get("style") or ""
        m_z = ZINDEX_RE.search(style)
        z_index = int(m_z.group(1)) if m_z else None
        line, _ = self.getpos()
        self.scenes.append(
            {
                "id": comp_id,
                "src": attr_map.get("data-composition-src") or "",
                "start": round(start, 4),
                "duration": round(duration, 4),
                "end": round(start + duration, 4),
                "track_index": track_idx,
                "z_index": z_index,
                "line": line,
            }
        )


def add_issue(
    issues: list[dict],
    check: str,
    severity: str,
    file_path: Path,
    episode_dir: Path,
    line: int | None,
    message: str,
    fix: str,
) -> None:
    try:
        rel = str(file_path.relative_to(episode_dir)).replace("\\", "/")
    except ValueError:
        rel = str(file_path).replace("\\", "/")
    issues.append(
        {
            "check": check,
            "severity": severity,
            "file": rel,
            "line": line,
            "message": message,
            "fix": fix,
        }
    )


def check_timeline_and_transitions(episode_dir: Path, issues: list[dict]) -> dict:
    index_path = episode_dir / "index.html"
    if not index_path.exists():
        add_issue(
            issues,
            "timeline_continuity",
            "error",
            index_path,
            episode_dir,
            None,
            "Missing root index.html",
            "Create episodes/<ep>/index.html with alternating scene tracks.",
        )
        return {"passed": False, "scene_count": 0}

    parser = IndexClipParser()
    parser.feed(index_path.read_text(encoding="utf-8"))
    scenes = sorted(parser.scenes, key=lambda s: s["start"])

    if not scenes:
        add_issue(
            issues,
            "timeline_continuity",
            "error",
            index_path,
            episode_dir,
            1,
            "No scene compositions found in index.html.",
            "Add beat compositions on data-track-index='1' and '2'.",
        )
        return {"passed": False, "scene_count": 0}

    for i in range(len(scenes) - 1):
        prev = scenes[i]
        curr = scenes[i + 1]
        gap = round(curr["start"] - prev["end"], 4)
        overlap = round(prev["end"] - curr["start"], 4)

        if gap > 0.001:
            add_issue(
                issues,
                "timeline_continuity",
                "error",
                index_path,
                episode_dir,
                curr["line"],
                f"Gap of {gap:.3f}s between {prev['id']} (ends {prev['end']:.2f}s) and {curr['id']} (starts {curr['start']:.2f}s).",
                f"Set {curr['id']} data-start to {prev['end'] - 0.30:.2f} for a 0.30s overlap.",
            )
        elif overlap < 0.24 or overlap > 0.41:
            add_issue(
                issues,
                "timeline_continuity",
                "error",
                index_path,
                episode_dir,
                curr["line"],
                f"Overlap between {prev['id']} and {curr['id']} is {overlap:.3f}s (must be 0.25s-0.40s).",
                f"Adjust {curr['id']} data-start or {prev['id']} data-duration so overlap is 0.25s-0.40s.",
            )

        if prev["track_index"] is not None and curr["track_index"] is not None:
            if prev["track_index"] == curr["track_index"]:
                alt = 2 if prev["track_index"] == 1 else 1
                add_issue(
                    issues,
                    "timeline_continuity",
                    "error",
                    index_path,
                    episode_dir,
                    curr["line"],
                    f"{prev['id']} and {curr['id']} share data-track-index='{curr['track_index']}' (must alternate 1 and 2).",
                    f"Change {curr['id']} data-track-index to '{alt}'.",
                )

        if prev["z_index"] is not None and curr["z_index"] is not None:
            if curr["z_index"] <= prev["z_index"]:
                add_issue(
                    issues,
                    "timeline_continuity",
                    "error",
                    index_path,
                    episode_dir,
                    curr["line"],
                    f"Incoming {curr['id']} z-index ({curr['z_index']}) must be greater than outgoing {prev['id']} ({prev['z_index']}).",
                    f"Set style='z-index: {prev['z_index'] + 10};' on {curr['id']}.",
                )

    # Check whip/zoom transition curves inside scene compositions
    comp_dir = episode_dir / "compositions"
    if comp_dir.exists():
        for html_file in sorted(comp_dir.glob("*.html")):
            if html_file.name == "captions.html":
                continue
            lines = html_file.read_text(encoding="utf-8").splitlines()
            for idx, line in enumerate(lines, start=1):
                if LINEAR_EASE_RE.search(line) and WHIP_ZOOM_RE.search(line):
                    add_issue(
                        issues,
                        "timeline_continuity",
                        "error",
                        html_file,
                        episode_dir,
                        idx,
                        "Raw linear ease ('none'/'linear') detected on whip/zoom/clipPath transition curve.",
                        "Replace with a smooth GSAP ease such as 'power3.inOut', 'power4.out', or 'expo.inOut'.",
                    )

    has_err = any(x["check"] == "timeline_continuity" and x["severity"] == "error" for x in issues)
    return {"passed": not has_err, "scene_count": len(scenes)}


def check_gsap_and_assets(episode_dir: Path, issues: list[dict]) -> dict:
    html_files: list[Path] = []
    index_path = episode_dir / "index.html"
    if index_path.exists():
        html_files.append(index_path)
    comp_dir = episode_dir / "compositions"
    if comp_dir.exists():
        html_files.extend(sorted(comp_dir.glob("*.html")))

    checked_assets: set[str] = set()
    missing_assets = 0

    for html_file in html_files:
        is_subcomp = html_file.parent.name == "compositions"
        lines = html_file.read_text(encoding="utf-8").splitlines()
        for idx, line in enumerate(lines, start=1):
            if "Math.random(" in line:
                add_issue(
                    issues,
                    "gsap_and_assets",
                    "error",
                    html_file,
                    episode_dir,
                    idx,
                    "Non-deterministic Math.random() detected.",
                    "Replace Math.random() with deterministic mulberry32(seed).",
                )
            if re.search(r"repeat\s*:\s*-1\b", line):
                add_issue(
                    issues,
                    "gsap_and_assets",
                    "error",
                    html_file,
                    episode_dir,
                    idx,
                    "Infinite GSAP repeat: -1 detected (unsafe for seek/render).",
                    "Use finite timeline duration or explicit iteration count.",
                )
            if is_subcomp and re.search(r"<\s*audio\b", line, re.IGNORECASE):
                add_issue(
                    issues,
                    "gsap_and_assets",
                    "error",
                    html_file,
                    episode_dir,
                    idx,
                    "<audio> tag placed inside scene sub-composition (must be in root index.html only).",
                    "Move this <audio> tag to root index.html.",
                )

            # Check local asset paths (src, data-composition-src, CSS url(...))
            refs = ATTR_SRC_RE.findall(line) + URL_CSS_RE.findall(line)
            for ref in refs:
                ref_clean = ref.split("?")[0].split("#")[0].strip()
                if not ref_clean or ref_clean.startswith(("http://", "https://", "data:", "blob:")):
                    continue
                if ref_clean in checked_assets:
                    continue
                checked_assets.add(ref_clean)
                # HyperFrames resolves composition asset paths relative to episode_dir
                target = (episode_dir / ref_clean).resolve()
                if not target.exists():
                    # Also check relative to html_file.parent
                    alt_target = (html_file.parent / ref_clean).resolve()
                    if not alt_target.exists():
                        missing_assets += 1
                        add_issue(
                            issues,
                            "gsap_and_assets",
                            "error",
                            html_file,
                            episode_dir,
                            idx,
                            f"Missing local asset path: '{ref_clean}'.",
                            f"Place the asset at {episode_dir / ref_clean} or fix the path.",
                        )

    has_err = any(x["check"] == "gsap_and_assets" and x["severity"] == "error" for x in issues)
    return {
        "passed": not has_err,
        "files_scanned": len(html_files),
        "assets_checked": len(checked_assets),
        "missing_assets": missing_assets,
    }


def check_text_collision_and_overflow(episode_dir: Path, issues: list[dict]) -> dict:
    comp_dir = episode_dir / "compositions"
    if not comp_dir.exists():
        return {"passed": True, "devanagari_files": 0}

    dev_files = 0
    for html_file in sorted(comp_dir.glob("*.html")):
        text = html_file.read_text(encoding="utf-8")
        if not DEVANAGARI_RE.search(text):
            continue
        dev_files += 1
        is_captions = html_file.name == "captions.html"

        # Check line-height >= 1.35
        lh_matches = [float(m) for m in re.findall(r"line-height\s*:\s*([0-9]+(?:\.[0-9]+)?)", text)]
        if not lh_matches or max(lh_matches) < 1.35:
            add_issue(
                issues,
                "text_collision_and_overflow",
                "error",
                html_file,
                episode_dir,
                1,
                f"Devanagari text container missing line-height >= 1.35 (found: {lh_matches or 'none'}).",
                "Add 'line-height: 1.35;' to all Devanagari text containers to prevent matra clipping.",
            )

        # Check padding-block >= 10px (or padding-top + padding-bottom >= 10px)
        pb_matches = [float(m) for m in re.findall(r"padding-block\s*:\s*([0-9]+(?:\.[0-9]+)?)px", text)]
        pt_matches = [float(m) for m in re.findall(r"padding-top\s*:\s*([0-9]+(?:\.[0-9]+)?)px", text)]
        p_bottom_matches = [float(m) for m in re.findall(r"padding-bottom\s*:\s*([0-9]+(?:\.[0-9]+)?)px", text)]
        has_pad = (pb_matches and max(pb_matches) >= 10.0) or (
            pt_matches and p_bottom_matches and min(max(pt_matches), max(p_bottom_matches)) >= 10.0
        )
        if not has_pad:
            add_issue(
                issues,
                "text_collision_and_overflow",
                "error",
                html_file,
                episode_dir,
                1,
                "Devanagari text container missing 'padding-block: 10px' (shirorekha/matra clipping risk).",
                "Add 'padding-block: 10px;' to all Devanagari text containers.",
            )

        # Zone collision check
        if is_captions:
            bottom_vals = [float(m) for m in re.findall(r"bottom\s*:\s*([0-9]+(?:\.[0-9]+)?)px", text)]
            if not bottom_vals or not any(430.0 <= b <= 510.0 for b in bottom_vals):
                add_issue(
                    issues,
                    "text_collision_and_overflow",
                    "error",
                    html_file,
                    episode_dir,
                    1,
                    f"Lower-third captions must be placed in bottom: 430px-510px (found: {bottom_vals}).",
                    "Set '.cap-group { bottom: 505px; }' (within 430px-510px safe zone).",
                )
        else:
            # Beat composition with Devanagari On-screen text stamp
            bottom_vals = [float(m) for m in re.findall(r"bottom\s*:\s*([0-9]+(?:\.[0-9]+)?)px", text)]
            top_vals = [float(m) for m in re.findall(r"top\s*:\s*([0-9]+(?:\.[0-9]+)?)px", text)]
            for b in bottom_vals:
                if 400.0 <= b <= 560.0:
                    add_issue(
                        issues,
                        "text_collision_and_overflow",
                        "error",
                        html_file,
                        episode_dir,
                        1,
                        f"On-screen text stamp uses bottom: {b}px, colliding with lower-third VO caption zone (430px-510px).",
                        "Move On-screen text stamp to upper-mid safe zone: top: 240px-360px.",
                    )
            for t in top_vals:
                if 1300.0 <= t <= 1550.0:
                    add_issue(
                        issues,
                        "text_collision_and_overflow",
                        "error",
                        html_file,
                        episode_dir,
                        1,
                        f"On-screen text stamp uses top: {t}px, colliding with lower-third VO caption zone.",
                        "Move On-screen text stamp to upper-mid safe zone: top: 240px-360px.",
                    )

    has_err = any(x["check"] == "text_collision_and_overflow" and x["severity"] == "error" for x in issues)
    return {"passed": not has_err, "devanagari_files": dev_files}


def check_loop_seam_audio(episode_dir: Path, issues: list[dict]) -> dict:
    parsed_path = episode_dir / "parsed_script.json"
    script_path = episode_dir / "script.txt"
    has_loop_check = False

    if parsed_path.exists():
        try:
            pdata = json.loads(parsed_path.read_text(encoding="utf-8"))
            has_loop_check = bool(pdata.get("has_loop_check"))
        except Exception:
            pass
    elif script_path.exists():
        has_loop_check = bool(re.search(r"^Loop\s*Check\s*:", script_path.read_text(encoding="utf-8"), re.IGNORECASE | re.MULTILINE))

    if not has_loop_check:
        return {"passed": True, "loop_check_present": False, "skipped": True}

    vo_candidates = [episode_dir / "voiceover_clean.wav", episode_dir / "assets" / "voiceover_clean.wav"]
    vo_path = next((p for p in vo_candidates if p.exists()), None)
    if vo_path is None:
        add_issue(
            issues,
            "loop_seam_audio",
            "error",
            episode_dir / "voiceover_clean.wav",
            episode_dir,
            None,
            "Loop Check is present in script, but voiceover_clean.wav was not found.",
            "Run python scripts/clean_audio.py <raw_vo> --loop",
        )
        return {"passed": False, "loop_check_present": True}

    dur_res = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(vo_path)],
        capture_output=True,
        text=True,
        check=True,
    )
    dur = float(dur_res.stdout.strip())

    sil_res = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", str(vo_path), "-af", "silencedetect=noise=-35dB:d=0.01", "-f", "null", "-"],
        capture_output=True,
        text=True,
        check=True,
    )
    silences: list[tuple[float, float]] = []
    cur_start: float | None = None
    for line in sil_res.stderr.splitlines():
        ms = re.search(r"silence_start:\s*([0-9.+-eE]+)", line)
        if ms:
            cur_start = max(0.0, float(ms.group(1)))
            continue
        me = re.search(r"silence_end:\s*([0-9.+-eE]+)", line)
        if me and cur_start is not None:
            silences.append((cur_start, min(dur, float(me.group(1)))))
            cur_start = None
    if cur_start is not None and dur > cur_start:
        silences.append((cur_start, dur))

    lead_sil = silences[0][1] if (silences and silences[0][0] <= 0.02) else 0.0
    trail_sil = max(0.0, dur - silences[-1][0]) if (silences and silences[-1][1] >= dur - 0.02) else 0.0
    combined = round(lead_sil + trail_sil, 4)

    if combined > 0.15:
        add_issue(
            issues,
            "loop_seam_audio",
            "error",
            vo_path,
            episode_dir,
            None,
            f"Combined loop-seam silence is {combined:.3f}s ({combined*1000:.1f}ms), exceeding strict 0.15s limit.",
            "Re-run python scripts/clean_audio.py <raw_vo> --loop (enforces <= 0.12s).",
        )
        return {"passed": False, "loop_check_present": True, "combined_silence_sec": combined}

    return {"passed": True, "loop_check_present": True, "combined_silence_sec": combined}


def main() -> int:
    parser = argparse.ArgumentParser(description="Run fast deterministic pre-render self-audit on an episode.")
    parser.add_argument("episode", help="Path to episode directory (e.g. episodes/ep07)")
    parser.add_argument("--out", default=None, help="Optional path to write JSON report")
    args = parser.parse_args()

    episode_dir = Path(args.episode).resolve()
    if not episode_dir.exists():
        print(json.dumps({"error": f"Episode directory not found: {episode_dir}"}), file=sys.stderr)
        return 1

    issues: list[dict] = []
    c1 = check_timeline_and_transitions(episode_dir, issues)
    c2 = check_gsap_and_assets(episode_dir, issues)
    c3 = check_text_collision_and_overflow(episode_dir, issues)
    c4 = check_loop_seam_audio(episode_dir, issues)

    passed = all(c["passed"] for c in (c1, c2, c3, c4))
    report = {
        "episode": episode_dir.name,
        "passed": passed,
        "issue_count": len(issues),
        "checks": {
            "timeline_continuity": c1,
            "gsap_and_assets": c2,
            "text_collision_and_overflow": c3,
            "loop_seam_audio": c4,
        },
        "issues": issues,
    }

    report_json = json.dumps(report, ensure_ascii=False, indent=2)
    if args.out:
        out_path = Path(args.out).resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(report_json, encoding="utf-8")

    print(report_json)
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
