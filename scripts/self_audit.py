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
5. Cutout Opacity Leak (flags CHAR cutout images with steady-state/held opacity
   between 0.05 and 0.95).
6. Cutout Repetition (flags any single CHAR image filename referenced in > 2
   scenes, excluding Frame 0 / Final Loop pair).
7. Root Caption Mounting (flags if lower-third VO captions are rendered inside
   scene sub-files instead of the persistent root overlay in index.html).
8. Hook Stamp Latency (flags if the first On-screen text stamp starts > 0.40s).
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
        # Ignore Devanagari inside HTML/JS comments, <script>, and <style> blocks
        visible_text = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)
        visible_text = re.sub(r"<script\b[^>]*>.*?</script>", "", visible_text, flags=re.DOTALL | re.IGNORECASE)
        visible_text = re.sub(r"<style\b[^>]*>.*?</style>", "", visible_text, flags=re.DOTALL | re.IGNORECASE)
        if not DEVANAGARI_RE.search(visible_text):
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


CHAR_IMG_RE = re.compile(r"""<img\b([^>]*?)>""", re.IGNORECASE | re.DOTALL)
CHAR_FILE_RE = re.compile(
    r"(?:^|[\\/])((?:char[_-][^\\/\"'?#]+|[^\\/\"'?#]+[_-]cutout)\.(?:png|webp|jpg|jpeg))",
    re.IGNORECASE,
)
STYLE_BLOCK_RE = re.compile(r"<style\b[^>]*>(.*?)</style>", re.IGNORECASE | re.DOTALL)
GSAP_CALL_RE = re.compile(
    r"""(?:tl|gsap)\s*\.\s*(set|to|fromTo)\s*\(\s*([^,]+?)\s*,\s*\{([^}]*)\}(?:\s*,\s*\{([^}]*)\})?(?:\s*,\s*([0-9]+(?:\.[0-9]+)?))?""",
    re.DOTALL,
)


def _extract_attr(attrs_str: str, name: str) -> str | None:
    m = re.search(rf"""\b{name}\s*=\s*["']([^"']*)["']""", attrs_str, re.IGNORECASE)
    return m.group(1) if m else None


def check_cutout_opacity_leak(episode_dir: Path, issues: list[dict]) -> dict:
    """Flag any CHAR cutout image whose steady-state/held opacity sits between 0.05 and 0.95."""
    comp_dir = episode_dir / "compositions"
    if not comp_dir.exists():
        return {"passed": True, "char_files_scanned": 0}

    char_files_scanned = 0
    for html_file in sorted(comp_dir.glob("*.html")):
        if html_file.name == "captions.html":
            continue
        text = html_file.read_text(encoding="utf-8")

        # Find all CHAR <img> tags and their IDs / inline styles
        char_ids: set[str] = set()
        has_char = False
        for m in CHAR_IMG_RE.finditer(text):
            attrs = m.group(1)
            src = _extract_attr(attrs, "src") or ""
            if not CHAR_FILE_RE.search(src):
                continue
            has_char = True
            char_files_scanned += 1
            img_id = _extract_attr(attrs, "id")
            if img_id:
                char_ids.add(img_id)
            inline_style = _extract_attr(attrs, "style") or ""
            m_op = re.search(r"opacity\s*:\s*([0-9]+(?:\.[0-9]+)?)", inline_style)
            if m_op:
                op = float(m_op.group(1))
                if 0.05 < op < 0.95:
                    line_no = text[: m.start()].count("\n") + 1
                    add_issue(
                        issues,
                        "cutout_opacity_leak",
                        "error",
                        html_file,
                        episode_dir,
                        line_no,
                        f"CHAR cutout '{Path(src).name}' has inline opacity {op} (between 0.05 and 0.95, causes background bleed-through).",
                        "Set steady-state CHAR cutout opacity to 1.0.",
                    )

        if not has_char:
            continue

        # Also include wrapper IDs that directly wrap a CHAR <img>
        for wm in re.finditer(
            r"""<div\b[^>]*\bid\s*=\s*["']([^"']+)["'][^>]*>\s*<img\b[^>]*src\s*=\s*["'][^"']*char[_-][^"']*["']""",
            text,
            re.IGNORECASE | re.DOTALL,
        ):
            char_ids.add(wm.group(1))

        # Check CSS <style> rules for those char IDs
        for sm in STYLE_BLOCK_RE.finditer(text):
            css_text = sm.group(1)
            for cid in char_ids:
                for rule in re.finditer(rf"#{re.escape(cid)}(?:\s+img)?\s*\{{([^}}]*)\}}", css_text):
                    m_op = re.search(r"opacity\s*:\s*([0-9]+(?:\.[0-9]+)?)", rule.group(1))
                    if m_op:
                        op = float(m_op.group(1))
                        if 0.05 < op < 0.95:
                            add_issue(
                                issues,
                                "cutout_opacity_leak",
                                "error",
                                html_file,
                                episode_dir,
                                1,
                                f"CSS rule for '#{cid}' sets opacity: {op} (between 0.05 and 0.95, causes ghosting).",
                                "Set steady-state CHAR cutout opacity to 1.0.",
                            )

        # Map JS variables bound to char_ids
        char_vars: set[str] = set()
        for cid in char_ids:
            for vm in re.finditer(
                rf"""(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*document\.(?:getElementById\(\s*["']{re.escape(cid)}["']\s*\)|querySelector\(\s*["']#{re.escape(cid)}["']\s*\))""",
                text,
            ):
                char_vars.add(vm.group(1))

        # Check GSAP calls targeting char_vars or #char_ids
        for gm in GSAP_CALL_RE.finditer(text):
            method, target_raw, vars1, vars2, _pos = gm.groups()
            target_clean = target_raw.strip().strip("\"'")
            is_char_target = target_clean in char_vars or any(
                target_clean == f"#{cid}" or target_clean == cid for cid in char_ids
            )
            if not is_char_target:
                continue
            held_vars = vars2 if (method == "fromTo" and vars2 is not None) else vars1
            m_op = re.search(r"\bopacity\s*:\s*([0-9]+(?:\.[0-9]+)?)", held_vars)
            if m_op:
                op = float(m_op.group(1))
                if 0.05 < op < 0.95:
                    line_no = text[: gm.start()].count("\n") + 1
                    add_issue(
                        issues,
                        "cutout_opacity_leak",
                        "error",
                        html_file,
                        episode_dir,
                        line_no,
                        f"GSAP .{method}({target_raw.strip()}) sets held CHAR opacity to {op} (between 0.05 and 0.95, causes ghosting).",
                        "Use opacity: 1.0 for steady-state CHAR cutouts (0 -> 1 for reveals).",
                    )

    has_err = any(x["check"] == "cutout_opacity_leak" and x["severity"] == "error" for x in issues)
    return {"passed": not has_err, "char_files_scanned": char_files_scanned}


def check_cutout_repetition(episode_dir: Path, issues: list[dict]) -> dict:
    """Flag any single CHAR image filename referenced in > 2 scenes (excluding Frame 0 / Final Loop pair)."""
    index_path = episode_dir / "index.html"
    if not index_path.exists():
        return {"passed": True, "unique_chars": 0}

    parser = IndexClipParser()
    parser.feed(index_path.read_text(encoding="utf-8"))
    scenes = sorted(parser.scenes, key=lambda s: s["start"])
    if not scenes:
        return {"passed": True, "unique_chars": 0}

    first_id = scenes[0]["id"]
    last_id = scenes[-1]["id"]
    char_scenes: dict[str, list[str]] = {}

    for sc in scenes:
        src_rel = sc.get("src") or ""
        if not src_rel:
            continue
        sc_path = (episode_dir / src_rel).resolve()
        if not sc_path.exists():
            continue
        text = sc_path.read_text(encoding="utf-8")
        found_in_scene: set[str] = set()
        for m in CHAR_IMG_RE.finditer(text):
            src = _extract_attr(m.group(1), "src") or ""
            cm = CHAR_FILE_RE.search(src)
            if cm:
                found_in_scene.add(cm.group(1).lower())
        for cname in found_in_scene:
            char_scenes.setdefault(cname, []).append(sc["id"])

    for cname, sc_ids in sorted(char_scenes.items()):
        effective = len(sc_ids)
        if len(scenes) >= 2 and first_id != last_id and first_id in sc_ids and last_id in sc_ids:
            effective -= 1  # Frame 0 <-> Final Loop bookend pair counts as 1
        if effective > 2:
            add_issue(
                issues,
                "cutout_repetition",
                "error",
                index_path,
                episode_dir,
                None,
                f"CHAR cutout '{cname}' is used in {effective} scenes ({', '.join(sc_ids)}), exceeding the Max 2 Uses Rule.",
                "Generate >= 2 distinct angles/expressions or vary framing dramatically; cap each CHAR asset at 2 uses.",
            )

    has_err = any(x["check"] == "cutout_repetition" and x["severity"] == "error" for x in issues)
    return {"passed": not has_err, "unique_chars": len(char_scenes)}


def check_root_caption_mounting(episode_dir: Path, issues: list[dict]) -> dict:
    """Flag if lower-third VO captions are rendered inside scene sub-files instead of persistent root overlay."""
    index_path = episode_dir / "index.html"
    comp_dir = episode_dir / "compositions"
    root_has_captions = False

    if index_path.exists():
        idx_text = index_path.read_text(encoding="utf-8")
        root_has_captions = bool(
            re.search(r"""data-composition-id\s*=\s*["']captions["']|data-track-kind\s*=\s*["']captions["']""", idx_text, re.IGNORECASE)
        )
        if not root_has_captions:
            add_issue(
                issues,
                "root_caption_mounting",
                "error",
                index_path,
                episode_dir,
                1,
                "Missing persistent root-level captions overlay in index.html.",
                "Mount compositions/captions.html on root index.html above all scene tracks.",
            )

    if comp_dir.exists():
        for html_file in sorted(comp_dir.glob("*.html")):
            if html_file.name == "captions.html":
                continue
            text = html_file.read_text(encoding="utf-8")
            if re.search(r"""class\s*=\s*["'][^"']*\bcap-group\b|data-layout-allow-caption-zone|\bid\s*=\s*["']cap-\d+["']""", text, re.IGNORECASE):
                add_issue(
                    issues,
                    "root_caption_mounting",
                    "error",
                    html_file,
                    episode_dir,
                    1,
                    "Lower-third VO captions rendered inside scene sub-composition instead of root captions.html.",
                    "Move all lower-third VO captions to persistent root compositions/captions.html.",
                )

    has_err = any(x["check"] == "root_caption_mounting" and x["severity"] == "error" for x in issues)
    return {"passed": not has_err, "root_has_captions": root_has_captions}


def check_hook_stamp_latency(episode_dir: Path, issues: list[dict]) -> dict:
    """Flag if the first (On-screen text:) stamp starts later than 0.40s when stamp elements exist."""
    comp_dir = episode_dir / "compositions"
    beat_files = sorted(comp_dir.glob("beat*.html")) if comp_dir.exists() else []
    has_stamp_elements = any(
        re.search(r"""\bid\s*=\s*["']stamp[^"']*["']""", bf.read_text(encoding="utf-8"), re.IGNORECASE)
        for bf in beat_files
    )
    if not has_stamp_elements:
        return {"passed": True, "checked": False, "omitted_by_default": True}

    checked = False
    earliest_trigger: float | None = None

    locked_path = episode_dir / "captions_locked.json"
    if locked_path.exists():
        try:
            ldata = json.loads(locked_path.read_text(encoding="utf-8"))
            triggers = ldata.get("on_screen_triggers") or []
            times = [float(t["trigger_time"]) for t in triggers if isinstance(t, dict) and t.get("trigger_time") is not None]
            if times:
                checked = True
                earliest_trigger = min(times)
                if earliest_trigger > 0.40:
                    add_issue(
                        issues,
                        "hook_stamp_latency",
                        "error",
                        locked_path,
                        episode_dir,
                        None,
                        f"First (On-screen text:) trigger_time is {earliest_trigger:.2f}s (> 0.40s Hook Stamp latency limit).",
                        "Trigger the opening Hook stamp at 0.15s (strictly <= 0.30s).",
                    )
        except Exception:
            pass

    beat01 = episode_dir / "compositions" / "beat01.html"
    if beat01.exists():
        text = beat01.read_text(encoding="utf-8")
        stamp_ids = re.findall(r"""\bid\s*=\s*["'](stamp[^"']*)["']""", text, re.IGNORECASE)
        if stamp_ids:
            checked = True
            stamp_vars: set[str] = set()
            for sid in stamp_ids:
                for vm in re.finditer(
                    rf"""(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*document\.(?:getElementById\(\s*["']{re.escape(sid)}["']\s*\)|querySelector\(\s*["']#{re.escape(sid)}["']\s*\))""",
                    text,
                ):
                    stamp_vars.add(vm.group(1))
            reveal_times: list[float] = []
            for gm in GSAP_CALL_RE.finditer(text):
                method, target_raw, vars1, vars2, pos = gm.groups()
                target_clean = target_raw.strip().strip("\"'")
                if target_clean not in stamp_vars and not any(target_clean in (sid, f"#{sid}") for sid in stamp_ids):
                    continue
                if pos is None:
                    continue
                t_val = float(pos)
                # Ignore initial hiding set at t=0
                if method == "set" and re.search(r"opacity\s*:\s*0\b|visibility\s*:\s*[\"']hidden", vars1):
                    continue
                # Ignore exit fades near end of beat
                held = vars2 if (method == "fromTo" and vars2 is not None) else vars1
                if method == "to" and re.search(r"opacity\s*:\s*0\b", held) and t_val > 0.5:
                    continue
                reveal_times.append(t_val)
            if reveal_times:
                first_beat_t = min(reveal_times)
                earliest_trigger = first_beat_t if earliest_trigger is None else min(earliest_trigger, first_beat_t)
                if first_beat_t > 0.40:
                    add_issue(
                        issues,
                        "hook_stamp_latency",
                        "error",
                        beat01,
                        episode_dir,
                        1,
                        f"Opening Hook stamp in beat01.html starts at {first_beat_t:.2f}s (> 0.40s limit).",
                        "Start the opening Hook stamp at 0.15s (strictly <= 0.30s).",
                    )

    has_err = any(x["check"] == "hook_stamp_latency" and x["severity"] == "error" for x in issues)
    return {"passed": not has_err, "checked": checked, "earliest_sec": earliest_trigger}


CHAR_BG_HINT_RE = re.compile(
    r"(?:king|princess|lord|queen|sage|warrior|hero|portrait|standing|walking|kneeling|shrinking|"
    r"musician|cutout|char[_-]|kakudmi|revati|balarama|brahma|eklavya|ravana|hanuman|shiva|krishna|"
    r"arjuna|rama|sita|lakshmana|gandharva)",
    re.IGNORECASE,
)
VALID_VFX_METHODS = {"mulberry32", "IMPACT_FLASH", "SPEEDLINES", "WHIP_TRANSITION", "INK_SLASH_WIPE"}
VALID_LIGHT_PRESETS = {"firelight", "storm-flash", "divine-shimmer"}
LIGHT_ALIAS_MAP = {"storm": "storm-flash", "divine": "divine-shimmer", "fire": "firelight"}
VALID_RACK_KEYS = {
    "maxBlur",
    "direction",
    "ease",
    "bgFromBlur",
    "bgToBlur",
    "fgFromBlur",
    "fgToBlur",
    "bgScalePull",
    "lensGlow",
}


def check_character_breathing_coverage(episode_dir: Path, issues: list[dict]) -> dict:
    """Flag any beat with a character cutout or character-named/alt integrated BG missing applyBreathing."""
    comp_dir = episode_dir / "compositions"
    if not comp_dir.exists():
        return {"passed": True, "beats_checked": 0, "character_beats": 0}

    beats_checked = 0
    char_beats = 0
    for html_file in sorted(comp_dir.glob("beat*.html")):
        beats_checked += 1
        text = html_file.read_text(encoding="utf-8")
        has_character_visual = False
        for m in CHAR_IMG_RE.finditer(text):
            attrs = m.group(1)
            src = _extract_attr(attrs, "src") or ""
            alt = _extract_attr(attrs, "alt") or ""
            if CHAR_FILE_RE.search(src) or CHAR_BG_HINT_RE.search(src) or CHAR_BG_HINT_RE.search(alt):
                has_character_visual = True
                break

        if not has_character_visual:
            continue
        char_beats += 1
        if "applyBreathing" not in text:
            add_issue(
                issues,
                "character_breathing_coverage",
                "error",
                html_file,
                episode_dir,
                1,
                "Beat contains a character cutout or character-integrated BG without LivingMotionKit.applyBreathing(...).",
                "Add LivingMotionKit.applyBreathing(tl, el, dur, mood, { mode: 'integrated-bg' | 'cutout' | 'panel' }).",
            )

    has_err = any(x["check"] == "character_breathing_coverage" and x["severity"] == "error" for x in issues)
    return {"passed": not has_err, "beats_checked": beats_checked, "character_beats": char_beats}


def _parse_css_len_pct(val: str | None) -> tuple[float, str] | None:
    if not val:
        return None
    m = re.match(r"^\s*(-?[0-9]+(?:\.[0-9]+)?)\s*(px|%)\s*$", val.strip(), re.IGNORECASE)
    if not m:
        return None
    return float(m.group(1)), m.group(2).lower()


def _extract_css_props_for_el(style_text: str, el_id: str | None, el_cls: str | None, inline_style: str) -> dict[str, str]:
    props: dict[str, str] = {}
    selectors: list[str] = []
    if el_id:
        selectors.append(rf"#{re.escape(el_id)}")
    if el_cls:
        for c in el_cls.split():
            selectors.append(rf"\.{re.escape(c)}")
    if selectors and style_text:
        for rm in re.finditer(r"([^{}]+)\{([^}]*)\}", style_text, re.DOTALL):
            sel_list = [s.strip() for s in rm.group(1).split(",")]
            matched = any(
                re.search(rf"(?:^|[\s>+~]){sel}$", single_sel)
                for single_sel in sel_list
                for sel in selectors
            )
            if matched:
                for pm in re.finditer(r"([a-zA-Z-]+)\s*:\s*([^;]+)", rm.group(2)):
                    props[pm.group(1).strip().lower()] = pm.group(2).strip()
    if inline_style:
        for pm in re.finditer(r"([a-zA-Z-]+)\s*:\s*([^;]+)", inline_style):
            props[pm.group(1).strip().lower()] = pm.group(2).strip()
    return props


def _find_enclosing_div_attrs(prefix_html: str) -> str | None:
    """Walk <div ...> and </div> tags in prefix_html to return the true enclosing parent <div> attrs."""
    stack: list[str] = []
    for dm in re.finditer(r"<(/?)div\b([^>]*)>", prefix_html, re.IGNORECASE | re.DOTALL):
        is_close = dm.group(1) == "/"
        attrs = dm.group(2)
        if is_close:
            if stack:
                stack.pop()
        elif not attrs.rstrip().endswith("/"):
            stack.append(attrs)
    return stack[-1] if stack else None


def check_character_cutout_centering(episode_dir: Path, issues: list[dict]) -> dict:
    """Flag any solo CHAR cutout wrapper using off-center left/right offsets (outside 42%..58% of 1080px)."""
    comp_dir = episode_dir / "compositions"
    if not comp_dir.exists():
        return {"passed": True, "solo_cutouts_checked": 0}

    solo_checked = 0
    for html_file in sorted(comp_dir.glob("beat*.html")):
        text = html_file.read_text(encoding="utf-8")
        style_text = "\n".join(STYLE_BLOCK_RE.findall(text))
        char_matches = []
        for m in CHAR_IMG_RE.finditer(text):
            attrs = m.group(1)
            src = _extract_attr(attrs, "src") or ""
            if CHAR_FILE_RE.search(src):
                char_matches.append((m, attrs, src))

        # Only enforce center lock on solo CHAR cutout scenes (dual-character scenes may use left/right)
        if len(char_matches) != 1:
            continue

        solo_checked += 1
        m, attrs, src = char_matches[0]
        el_id = _extract_attr(attrs, "id")
        el_cls = _extract_attr(attrs, "class")
        inline_style = _extract_attr(attrs, "style") or ""
        img_props = _extract_css_props_for_el(style_text, el_id, el_cls, inline_style)

        wrap_props: dict[str, str] = {}
        wrap_attrs = _find_enclosing_div_attrs(text[: m.start()])
        if wrap_attrs is not None:
            wrap_props = _extract_css_props_for_el(
                style_text,
                _extract_attr(wrap_attrs, "id"),
                _extract_attr(wrap_attrs, "class"),
                _extract_attr(wrap_attrs, "style") or "",
            )

        # Evaluate wrapper geometry independently from inner <img> width: 100%
        geom_props = wrap_props if ("left" in wrap_props or "right" in wrap_props) else img_props
        left_val = geom_props.get("left")
        right_val = geom_props.get("right")
        width_val = geom_props.get("width")
        transform_val = geom_props.get("transform", "")
        has_center_tx = bool(re.search(r"translateX\s*\(\s*-50%\s*\)|translate\s*\(\s*-50%", transform_val, re.IGNORECASE))

        # left: 0 + right: 0 (with margin: 0 auto) is centered
        l_parsed = _parse_css_len_pct(left_val)
        r_parsed = _parse_css_len_pct(right_val)
        w_parsed = _parse_css_len_pct(width_val)

        if l_parsed and r_parsed and l_parsed[0] == 0.0 and r_parsed[0] == 0.0:
            continue

        width_pct: float | None = None
        if w_parsed:
            width_pct = w_parsed[0] if w_parsed[1] == "%" else (w_parsed[0] / 1080.0) * 100.0

        est_center_pct: float | None = None
        if l_parsed:
            l_pct = l_parsed[0] if l_parsed[1] == "%" else (l_parsed[0] / 1080.0) * 100.0
            if has_center_tx:
                est_center_pct = l_pct
            elif width_pct is not None:
                est_center_pct = l_pct + width_pct / 2.0
            else:
                est_center_pct = l_pct
        elif r_parsed:
            r_pct = r_parsed[0] if r_parsed[1] == "%" else (r_parsed[0] / 1080.0) * 100.0
            if has_center_tx:
                est_center_pct = 100.0 - r_pct
            elif width_pct is not None:
                est_center_pct = 100.0 - r_pct - width_pct / 2.0
            else:
                est_center_pct = 100.0 - r_pct

        if est_center_pct is not None and (est_center_pct < 42.0 or est_center_pct > 58.0):
            add_issue(
                issues,
                "character_cutout_centering",
                "error",
                html_file,
                episode_dir,
                1,
                f"Solo CHAR cutout '{Path(src).name}' is off-center (estimated center {est_center_pct:.1f}%, must be 42%..58% of 1080px).",
                "Center-lock solo CHAR cutouts using zero-transform CSS: left: 0; right: 0; margin: 0 auto; with object-position: 50% 100% (never translateX(-50%)).",
            )

    has_err = any(x["check"] == "character_cutout_centering" and x["severity"] == "error" for x in issues)
    return {"passed": not has_err, "solo_cutouts_checked": solo_checked}


def check_vfx_api_integrity(episode_dir: Path, issues: list[dict]) -> dict:
    """Flag unknown VFXKit/MythicVFX calls, invalid/alias applyDynamicLight presets, bad applyRackFocus opts, and <1.0 root zoom."""
    comp_dir = episode_dir / "compositions"
    if not comp_dir.exists():
        return {"passed": True, "files_scanned": 0}

    local_vfx = episode_dir / "assets" / "vfx" / "vfx-kit.js"
    local_lmk = episode_dir / "assets" / "vfx" / "living-motion-kit.js"
    vfx_text = local_vfx.read_text(encoding="utf-8") if local_vfx.exists() else ""
    vfx_has_alias = "VFXKit" in vfx_text
    vfx_safe_speedlines = "vfx-speedlines-layer" in vfx_text
    lmk_has_explicit_rack = local_lmk.exists() and ("bgFromBlur" in local_lmk.read_text(encoding="utf-8"))

    files = sorted(comp_dir.glob("beat*.html"))
    for html_file in files:
        text = html_file.read_text(encoding="utf-8")

        # 1. VFXKit / MythicVFX method & alias check
        for vm in re.finditer(r"\b(VFXKit|MythicVFX)\s*\.\s*([A-Za-z0-9_]+)\s*\(", text):
            ns, method = vm.group(1), vm.group(2)
            line_no = text[: vm.start()].count("\n") + 1
            if method not in VALID_VFX_METHODS:
                add_issue(
                    issues,
                    "vfx_api_integrity",
                    "error",
                    html_file,
                    episode_dir,
                    line_no,
                    f"Unknown {ns}.{method}() call.",
                    f"Use one of: {', '.join(sorted(VALID_VFX_METHODS))}.",
                )
            elif ns == "VFXKit" and local_vfx.exists() and not vfx_has_alias:
                add_issue(
                    issues,
                    "vfx_api_integrity",
                    "error",
                    html_file,
                    episode_dir,
                    line_no,
                    "Calls VFXKit.* but episode's assets/vfx/vfx-kit.js lacks window.VFXKit export alias.",
                    "Copy upgraded shared/vfx/vfx-kit.js into episodes/<ep>/assets/vfx/.",
                )
            if method == "SPEEDLINES" and local_vfx.exists() and not vfx_safe_speedlines:
                add_issue(
                    issues,
                    "vfx_api_integrity",
                    "error",
                    html_file,
                    episode_dir,
                    line_no,
                    "SPEEDLINES() in older vfx-kit.js wipes containerEl.innerHTML and tweens container opacity to 0.",
                    "Copy upgraded shared/vfx/vfx-kit.js (with .vfx-speedlines-layer) into episodes/<ep>/assets/vfx/.",
                )

        # 2. applyDynamicLight preset check
        for lm in re.finditer(r"applyDynamicLight\s*\([^;]*?,\s*[\"']([^\"']+)[\"']", text):
            preset = lm.group(1).strip().lower()
            line_no = text[: lm.start()].count("\n") + 1
            if preset in LIGHT_ALIAS_MAP:
                add_issue(
                    issues,
                    "vfx_api_integrity",
                    "warning",
                    html_file,
                    episode_dir,
                    line_no,
                    f"applyDynamicLight uses shorthand preset '{preset}' (use canonical '{LIGHT_ALIAS_MAP[preset]}').",
                    f"Replace '{preset}' with '{LIGHT_ALIAS_MAP[preset]}' and ensure v3 living-motion-kit.js is copied.",
                )
            elif preset not in VALID_LIGHT_PRESETS:
                add_issue(
                    issues,
                    "vfx_api_integrity",
                    "error",
                    html_file,
                    episode_dir,
                    line_no,
                    f"Invalid applyDynamicLight preset '{preset}'.",
                    f"Use one of: {', '.join(sorted(VALID_LIGHT_PRESETS))}.",
                )

        # 3. applyRackFocus options check
        for rm in re.finditer(r"applyRackFocus\s*\([^)]*?\{([^}]*)\}", text, re.DOTALL):
            opts_body = rm.group(1)
            line_no = text[: rm.start()].count("\n") + 1
            keys = re.findall(r"\b([A-Za-z_]\w*)\s*:", opts_body)
            unknown_keys = [k for k in keys if k not in VALID_RACK_KEYS]
            if unknown_keys:
                add_issue(
                    issues,
                    "vfx_api_integrity",
                    "error",
                    html_file,
                    episode_dir,
                    line_no,
                    f"Unknown applyRackFocus option key(s): {', '.join(unknown_keys)}.",
                    f"Use supported keys: {', '.join(sorted(VALID_RACK_KEYS))}.",
                )
            if any(k in ("bgFromBlur", "bgToBlur", "fgFromBlur", "fgToBlur") for k in keys) and local_lmk.exists() and not lmk_has_explicit_rack:
                add_issue(
                    issues,
                    "vfx_api_integrity",
                    "error",
                    html_file,
                    episode_dir,
                    line_no,
                    "Uses explicit bgFromBlur/bgToBlur in applyRackFocus, but episode's living-motion-kit.js is pre-v3.",
                    "Copy upgraded shared/vfx/living-motion-kit.js into episodes/<ep>/assets/vfx/.",
                )

        # 4. < 1.0 root scale zoom check
        for zm in re.finditer(
            r"""(?:tl|gsap)\s*\.\s*(?:fromTo|from|to)\s*\(\s*(?:camera|grade|#camera|#scene-grade|#root)[^;]*?\bscale\s*:\s*(0\.[0-9]+)""",
            text,
            re.IGNORECASE | re.DOTALL,
        ):
            sc = float(zm.group(1))
            if sc < 1.0:
                line_no = text[: zm.start()].count("\n") + 1
                add_issue(
                    issues,
                    "vfx_api_integrity",
                    "error",
                    html_file,
                    episode_dir,
                    line_no,
                    f"Root/camera zoom uses scale {sc} (< 1.0), which exposes rectangular frame edges.",
                    "Use TransitionsKit.ZOOM_THROUGH_IN (1.26 -> 1.0) or keep root scale >= 1.0.",
                )

        # 5. Flag if applyParallaxCamera and applyBreathing target the exact same JS variable/element
        parallax_targets: set[str] = set()
        for pm in re.finditer(r"applyParallaxCamera\s*\([^)]*?\{([^}]*)\}", text, re.DOTALL):
            for kv in re.finditer(r"\b(?:bgEl|midEl|charEl|fgEl)\s*:\s*([^,\n\}]+)", pm.group(1)):
                tok = kv.group(1).strip().strip("\"'")
                if tok and tok != "null":
                    parallax_targets.add(tok)
        if parallax_targets:
            for bm in re.finditer(r"applyBreathing\s*\(\s*(?:tl\s*,\s*)?([^,\s\)]+)", text):
                btok = bm.group(1).strip().strip("\"'")
                if btok in parallax_targets:
                    line_no = text[: bm.start()].count("\n") + 1
                    add_issue(
                        issues,
                        "vfx_api_integrity",
                        "error",
                        html_file,
                        episode_dir,
                        line_no,
                        f"Both applyParallaxCamera and applyBreathing target the same element '{btok}', overwriting y/scale.",
                        "Nest wrappers: apply applyParallaxCamera to outer #char-plane and applyBreathing to inner #char-breath.",
                    )

        # 6. Flag CSS rule blocks combining clip-path with border/box-shadow (clip-path clips away panel outlines)
        for css_m in re.finditer(r"\{([^{}]+)\}", text):
            block = css_m.group(1)
            if re.search(r"\bclip-path\s*:", block, re.IGNORECASE) and re.search(r"\b(?:border|box-shadow)\s*:", block, re.IGNORECASE):
                line_no = text[: css_m.start()].count("\n") + 1
                add_issue(
                    issues,
                    "vfx_api_integrity",
                    "error",
                    html_file,
                    episode_dir,
                    line_no,
                    "CSS rule combines clip-path with border/box-shadow, which clips off panel outlines.",
                    "Clip an inner .panel-inner wrapper and overlay an unclipped <svg class='panel-frame-svg'> sibling.",
                )

    has_err = any(x["check"] == "vfx_api_integrity" and x["severity"] == "error" for x in issues)
    return {"passed": not has_err, "files_scanned": len(files)}


def check_transition_kit_adoption(episode_dir: Path, issues: list[dict]) -> dict:
    """Warn if beats hand-code clipPath + wiper/slash timings instead of using TransitionsKit."""
    comp_dir = episode_dir / "compositions"
    if not comp_dir.exists():
        return {"passed": True, "adhoc_beats": 0}

    adhoc_beats = 0
    for html_file in sorted(comp_dir.glob("beat*.html")):
        text = html_file.read_text(encoding="utf-8")
        has_clip = bool(re.search(r"clipPath|clip-path", text))
        has_transitions_kit = "TransitionsKit." in text
        if has_clip and not has_transitions_kit:
            adhoc_beats += 1
            add_issue(
                issues,
                "transition_kit_adoption",
                "warning",
                html_file,
                episode_dir,
                1,
                "Hand-coded clipPath transition detected without TransitionsKit.*.",
                "Copy shared/vfx/transitions-kit.js into assets/vfx/ and use TransitionsKit.INK_SLASH_WIPE / OBJECT_PASS_WIPE / MANDALA_IRIS_REVEAL.",
            )

    return {"passed": True, "adhoc_beats": adhoc_beats}


def check_creative_novelty(episode_dir: Path, issues: list[dict]) -> dict:
    """Cross-check film_bible.json against shared/memory/episode_history.json for novelty."""
    fb_path = episode_dir / "film_bible.json"
    hist_path = Path(__file__).resolve().parent.parent / "shared" / "memory" / "episode_history.json"
    if not fb_path.exists():
        return {"passed": True, "checked": False, "reason": "No film_bible.json"}

    try:
        fb = json.loads(fb_path.read_text(encoding="utf-8"))
    except Exception:
        return {"passed": False, "checked": False, "reason": "Invalid film_bible.json"}

    for req_field in ("visual_invention", "rhythm_signature", "opening_hook_type", "climax_hero_prop"):
        if not fb.get(req_field):
            add_issue(
                issues,
                "creative_novelty",
                "warning",
                fb_path,
                episode_dir,
                1,
                f"film_bible.json missing v3 novelty field '{req_field}'.",
                f"Add '{req_field}' to film_bible.json per Creative Novelty Gate.",
            )

    if not hist_path.exists():
        return {"passed": True, "checked": True, "history_entries": 0}

    try:
        hist = json.loads(hist_path.read_text(encoding="utf-8")).get("episodes", [])
    except Exception:
        hist = []

    prior = [e for e in hist if e.get("episode") != episode_dir.name and e.get("episode") != fb.get("episode")]
    if prior:
        last1 = prior[-1]
        if fb.get("palette") and fb.get("palette") == last1.get("palette"):
            add_issue(
                issues,
                "creative_novelty",
                "warning",
                fb_path,
                episode_dir,
                1,
                f"Palette '{fb.get('palette')}' matches immediately preceding episode '{last1.get('episode')}'.",
                "Select a distinct palette from shared/templates/palettes.json to avoid back-to-back repetition.",
            )

        last3 = prior[-3:]
        cur_motif = fb.get("signature_motif", {})
        cur_motif_name = (cur_motif.get("name") if isinstance(cur_motif, dict) else str(cur_motif)).strip().lower()
        cur_prop = str(fb.get("climax_hero_prop") or "").strip().lower()
        for prev in last3:
            prev_motif = str(prev.get("signature_motif") or "").strip().lower()
            prev_prop = str(prev.get("climax_hero_prop") or "").strip().lower()
            if cur_motif_name and prev_motif and cur_motif_name == prev_motif:
                add_issue(
                    issues,
                    "creative_novelty",
                    "error",
                    fb_path,
                    episode_dir,
                    1,
                    f"signature_motif '{cur_motif_name}' duplicates recent episode '{prev.get('episode')}'.",
                    "Invent a fresh signature_motif not used in the last 3 episodes.",
                )
            if cur_prop and prev_prop and cur_prop == prev_prop:
                add_issue(
                    issues,
                    "creative_novelty",
                    "error",
                    fb_path,
                    episode_dir,
                    1,
                    f"climax_hero_prop '{cur_prop}' duplicates recent episode '{prev.get('episode')}'.",
                    "Choose a distinct climax_hero_prop not used in the last 3 episodes.",
                )

    has_err = any(x["check"] == "creative_novelty" and x["severity"] == "error" for x in issues)
    return {"passed": not has_err, "checked": True, "history_entries": len(prior)}


DEVANAGARI_COMBINING_RE = r"[\u0900-\u0903\u093A-\u094F\u0951-\u0957\u0962-\u0963]"
SPAN_STARTS_MARK_RE = re.compile(rf"<span\b[^>]*>{DEVANAGARI_COMBINING_RE}")
SPAN_SPLIT_BEFORE_RE = re.compile(r"[^\s>\"'“‘(\[—–-]<span\b", re.IGNORECASE)
SPAN_SPLIT_AFTER_RE = re.compile(r"</span>([^\s<।,?\.!;:\"'”’)\]\—–-])", re.IGNORECASE)


def check_devanagari_span_integrity(episode_dir: Path, issues: list[dict]) -> dict:
    """Flag any <span> boundary in captions.html that splits a word without whitespace or starts with a Devanagari matra."""
    cap_path = episode_dir / "compositions" / "captions.html"
    if not cap_path.exists():
        return {"passed": True, "checked": False}

    lines = cap_path.read_text(encoding="utf-8").splitlines()
    violations = 0
    for idx, line in enumerate(lines, start=1):
        if "<span" not in line:
            continue
        if SPAN_STARTS_MARK_RE.search(line) or SPAN_SPLIT_BEFORE_RE.search(line) or SPAN_SPLIT_AFTER_RE.search(line):
            violations += 1
            add_issue(
                issues,
                "devanagari_span_integrity",
                "error",
                cap_path,
                episode_dir,
                idx,
                "<span> boundary splits a Devanagari word or matra without whitespace.",
                "Regenerate captions.html with python scripts/build_captions.py episodes/<ep> (wraps whole words only).",
            )

    has_err = any(x["check"] == "devanagari_span_integrity" and x["severity"] == "error" for x in issues)
    return {"passed": not has_err, "checked": True, "violations": violations}


def check_spoken_flow_karaoke(episode_dir: Path, issues: list[dict]) -> dict:
    """Verify captions.html uses per-word .cap-word spans with seek-safe GSAP timing (no tl.call())."""
    cap_path = episode_dir / "compositions" / "captions.html"
    if not cap_path.exists():
        return {"passed": True, "checked": False}

    text = cap_path.read_text(encoding="utf-8")
    has_cap_words = 'class="cap-word"' in text
    has_tl_call = bool(re.search(r"\btl\s*\.\s*call\s*\(", text))
    has_word_loop = "c.words.forEach" in text or "cap-word" in text

    if not has_cap_words or not has_word_loop:
        add_issue(
            issues,
            "spoken_flow_karaoke",
            "error",
            cap_path,
            episode_dir,
            1,
            "captions.html uses static block captions instead of per-word .cap-word spoken-flow karaoke.",
            "Run python scripts/build_captions.py episodes/<ep> to generate 3-state seek-safe karaoke captions.",
        )
    if has_tl_call:
        add_issue(
            issues,
            "spoken_flow_karaoke",
            "error",
            cap_path,
            episode_dir,
            1,
            "Non-seek-safe tl.call() detected in captions.html.",
            "Use deterministic gsap.set + tl.fromTo/tl.to (via scripts/build_captions.py).",
        )

    has_err = any(x["check"] == "spoken_flow_karaoke" and x["severity"] == "error" for x in issues)
    return {"passed": not has_err, "checked": True, "has_cap_words": has_cap_words, "has_tl_call": has_tl_call}


def check_caption_audio_sync(episode_dir: Path, issues: list[dict]) -> dict:
    """Verify captions_locked.json and captions.html against voiceover_clean.wav."""
    locked_path = episode_dir / "captions_locked.json"
    if not locked_path.exists():
        return {"passed": True, "checked": False, "reason": "No captions_locked.json"}

    scripts_dir = str(Path(__file__).resolve().parent)
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    from verify_caption_sync import verify_episode_sync

    rep = verify_episode_sync(episode_dir, write_artifacts=False)
    if rep.get("error"):
        add_issue(
            issues,
            "caption_audio_sync",
            "error",
            locked_path,
            episode_dir,
            1,
            f"Caption sync check could not run: {rep['error']}",
            "Ensure voiceover_clean.wav and captions_locked.json exist, then run verify_caption_sync.py.",
        )
        return {"passed": False, "checked": False, "error": rep["error"]}

    checks = rep.get("checks", {})
    for cname, cdata in checks.items():
        if not cdata.get("passed", True):
            add_issue(
                issues,
                "caption_audio_sync",
                "error",
                locked_path,
                episode_dir,
                1,
                f"Caption-to-audio sync check '{cname}' failed ({cdata}).",
                "Re-run parse_script.py --align --audio, build_captions.py --mode karaoke, and verify_caption_sync.py.",
            )

    lat = checks.get("post_pause_onset_latency", {})
    return {
        "passed": bool(rep.get("passed")),
        "checked": True,
        "median_ms": lat.get("median_ms"),
        "max_ms": lat.get("max_ms"),
    }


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
    c5 = check_cutout_opacity_leak(episode_dir, issues)
    c6 = check_cutout_repetition(episode_dir, issues)
    c7 = check_root_caption_mounting(episode_dir, issues)
    c8 = check_hook_stamp_latency(episode_dir, issues)
    c9 = check_character_breathing_coverage(episode_dir, issues)
    c10 = check_vfx_api_integrity(episode_dir, issues)
    c11 = check_transition_kit_adoption(episode_dir, issues)
    c12 = check_creative_novelty(episode_dir, issues)
    c13 = check_devanagari_span_integrity(episode_dir, issues)
    c14 = check_spoken_flow_karaoke(episode_dir, issues)
    c15 = check_caption_audio_sync(episode_dir, issues)
    c16 = check_character_cutout_centering(episode_dir, issues)

    passed = all(c["passed"] for c in (c1, c2, c3, c4, c5, c6, c7, c8, c9, c10, c11, c12, c13, c14, c15, c16))
    report = {
        "episode": episode_dir.name,
        "passed": passed,
        "issue_count": len(issues),
        "checks": {
            "timeline_continuity": c1,
            "gsap_and_assets": c2,
            "text_collision_and_overflow": c3,
            "loop_seam_audio": c4,
            "cutout_opacity_leak": c5,
            "cutout_repetition": c6,
            "root_caption_mounting": c7,
            "hook_stamp_latency": c8,
            "character_breathing_coverage": c9,
            "vfx_api_integrity": c10,
            "transition_kit_adoption": c11,
            "creative_novelty": c12,
            "devanagari_span_integrity": c13,
            "spoken_flow_karaoke": c14,
            "caption_audio_sync": c15,
            "character_cutout_centering": c16,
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
