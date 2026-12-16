#!/usr/bin/env python3
"""
Automated Caption-to-Audio Sync Verifier for mythic-anime-shorts.
Compares captions_locked.json & compositions/captions.html against voiceover_clean.wav.
Exports:
  - caption_sync_report.json
  - sync_timeline.svg
  - sync_check.html
Uses ONLY Python stdlib (+ parse_script.py RMS helpers).
"""

from __future__ import annotations

import argparse
import html
import json
import math
import re
import statistics
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from parse_script import count_aksharas, detect_speech_islands, load_rms_envelope  # noqa: E402


def _extract_html_cues(cap_html_path: Path) -> list[dict]:
    if not cap_html_path.exists():
        return []
    text = cap_html_path.read_text(encoding="utf-8")
    m = re.search(r"const\s+cues\s*=\s*(\[[\s\S]*?\]);", text)
    if not m:
        return []
    try:
        return json.loads(m.group(1))
    except Exception:
        return []


def verify_episode_sync(episode_dir: Path, audio_override: Path | None = None, write_artifacts: bool = True) -> dict:
    locked_path = episode_dir / "captions_locked.json"
    cap_html_path = episode_dir / "compositions" / "captions.html"

    audio_path = audio_override
    if audio_path is None:
        for cand in (episode_dir / "voiceover_clean.wav", episode_dir / "assets" / "voiceover_clean.wav"):
            if cand.exists():
                audio_path = cand
                break

    if not locked_path.exists():
        return {"passed": False, "error": f"Missing {locked_path}"}
    if audio_path is None or not audio_path.exists():
        return {"passed": False, "error": "Missing voiceover_clean.wav"}

    data = json.loads(locked_path.read_text(encoding="utf-8"))
    cues: list[dict] = data.get("cues") or []
    all_words: list[dict] = []
    for c in cues:
        for w in c.get("words") or []:
            all_words.append(w)

    rms_frames, wav_dur = load_rms_envelope(audio_path, frame_ms=10)
    frame_sec = 0.01
    islands, thresh = detect_speech_islands(rms_frames, frame_sec=frame_sec)
    total_dur = max(wav_dur, float(data.get("total_duration") or 0.0), 1.0)

    # a) Uncaptioned speech islands > 0.45s
    uncaptioned_islands: list[dict] = []
    for s_t, e_t in islands:
        dur = e_t - s_t
        if dur <= 0.45:
            continue
        covered = 0.0
        for w in all_words:
            ov = min(e_t, float(w["end"])) - max(s_t, float(w["start"]))
            if ov > 0:
                covered += ov
        if covered < min(0.25, dur * 0.35):
            uncaptioned_islands.append({"start": s_t, "end": e_t, "duration": round(dur, 3), "covered": round(covered, 3)})

    # b) Ghost captions placed in silence (< 20% active speech frames)
    ghost_words: list[dict] = []
    for w in all_words:
        ws, we = float(w["start"]), float(w["end"])
        i0 = max(0, int(math.floor(ws / frame_sec)))
        i1 = min(len(rms_frames), max(i0 + 1, int(math.ceil(we / frame_sec))))
        seg = rms_frames[i0:i1]
        active_ratio = (sum(1 for v in seg if v >= thresh) / len(seg)) if seg else 0.0
        if active_ratio < 0.20:
            ghost_words.append({"word": w["word"], "start": ws, "end": we, "active_ratio": round(active_ratio, 3)})

    # c) Speaking-rate physics (< 0.08s/word, > 6.5 words/sec, or short word > 1.20s)
    physics_flags: list[dict] = []
    for w in all_words:
        ws, we = float(w["start"]), float(w["end"])
        dur = we - ws
        if dur < 0.079:
            physics_flags.append({"type": "too_fast_word", "word": w["word"], "start": ws, "dur": round(dur, 3)})
        if dur > 1.20 and count_aksharas(w["word"]) <= 2:
            physics_flags.append({"type": "short_word_too_long", "word": w["word"], "start": ws, "dur": round(dur, 3)})
    for c in cues:
        cw = c.get("words") or []
        c_dur = float(c["end"]) - float(c["start"])
        if len(cw) >= 3 and c_dur > 0 and (len(cw) / c_dur) > 6.5:
            physics_flags.append({"type": "cue_wps_exceeded", "cue": c["id"], "wps": round(len(cw) / c_dur, 2)})

    # d) Post-pause onset latency (median <= 85ms, max <= 200ms)
    latencies_ms: list[float] = []
    latency_outliers: list[dict] = []
    for idx, w in enumerate(all_words):
        ws = float(w["start"])
        prev_end = float(all_words[idx - 1]["end"]) if idx > 0 else 0.0
        if (idx == 0 or (ws - prev_end) >= 0.14) and islands:
            nearest = min(islands, key=lambda isl: abs(isl[0] - ws))
            diff_ms = round(abs(ws - nearest[0]) * 1000.0, 1)
            latencies_ms.append(diff_ms)
            if diff_ms > 200.0:
                latency_outliers.append({"word": w["word"], "start": ws, "onset": nearest[0], "latency_ms": diff_ms})

    median_ms = round(statistics.median(latencies_ms), 1) if latencies_ms else 0.0
    max_ms = round(max(latencies_ms), 1) if latencies_ms else 0.0

    # e) HTML-to-JSON timestamp parity within 0.01s
    parity_mismatches: list[dict] = []
    html_cues = _extract_html_cues(cap_html_path)
    if not html_cues:
        parity_mismatches.append({"error": "captions.html missing or unparseable cues array"})
    elif len(html_cues) != len(cues):
        parity_mismatches.append({"error": f"Cue count mismatch: JSON={len(cues)} vs HTML={len(html_cues)}"})
    else:
        for jc, hc in zip(cues, html_cues):
            if abs(float(jc["start"]) - float(hc["start"])) > 0.01 or abs(float(jc["end"]) - float(hc["end"])) > 0.01:
                parity_mismatches.append({"cue": jc["id"], "json": [jc["start"], jc["end"]], "html": [hc["start"], hc["end"]]})
            jw = jc.get("words") or []
            hw = hc.get("words") or []
            if len(jw) != len(hw):
                parity_mismatches.append({"cue": jc["id"], "error": f"Word count mismatch {len(jw)} vs {len(hw)}"})
            else:
                for a, b in zip(jw, hw):
                    if abs(float(a["start"]) - float(b["start"])) > 0.01 or abs(float(a["end"]) - float(b["end"])) > 0.01:
                        parity_mismatches.append({"cue": jc["id"], "word": a["word"], "json": [a["start"], a["end"]], "html": [b["start"], b["end"]]})

    checks = {
        "uncaptioned_speech_islands": {"passed": len(uncaptioned_islands) == 0, "count": len(uncaptioned_islands), "items": uncaptioned_islands},
        "ghost_captions": {"passed": len(ghost_words) == 0, "count": len(ghost_words), "items": ghost_words[:20]},
        "speaking_rate_physics": {"passed": len(physics_flags) == 0, "count": len(physics_flags), "items": physics_flags[:20]},
        "post_pause_onset_latency": {
            "passed": median_ms <= 85.0 and max_ms <= 200.0,
            "median_ms": median_ms,
            "max_ms": max_ms,
            "samples": len(latencies_ms),
            "outliers": latency_outliers,
        },
        "html_json_parity": {"passed": len(parity_mismatches) == 0, "count": len(parity_mismatches), "items": parity_mismatches[:20]},
    }
    passed = all(c["passed"] for c in checks.values())
    report = {
        "episode": episode_dir.name,
        "passed": passed,
        "audio": audio_path.name,
        "duration_sec": round(total_dur, 3),
        "word_count": len(all_words),
        "cue_count": len(cues),
        "speech_islands": len(islands),
        "checks": checks,
    }

    if write_artifacts:
        (episode_dir / "caption_sync_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        _write_sync_svg(episode_dir / "sync_timeline.svg", rms_frames, total_dur, all_words, frame_sec)
        try:
            audio_rel = str(audio_path.relative_to(episode_dir)).replace("\\", "/")
        except ValueError:
            audio_rel = audio_path.name
        _write_sync_html(episode_dir / "sync_check.html", audio_rel, rms_frames, total_dur, cues, report)

    return report


def _write_sync_svg(out_path: Path, rms_frames: list[float], total_dur: float, words: list[dict], frame_sec: float) -> None:
    w_px, h_px = 1600, 260
    mid_y = 145
    bars: list[str] = []
    step_px = 4
    n_bins = w_px // step_px
    for b in range(n_bins):
        t0 = (b / n_bins) * total_dur
        t1 = ((b + 1) / n_bins) * total_dur
        i0 = max(0, int(t0 / frame_sec))
        i1 = min(len(rms_frames), max(i0 + 1, int(t1 / frame_sec)))
        peak = max(rms_frames[i0:i1]) if rms_frames[i0:i1] else 0.0
        amp = min(90.0, peak * 240.0)
        bars.append(f'<rect x="{b * step_px}" y="{mid_y - amp:.1f}" width="3" height="{max(2.0, amp * 2):.1f}" fill="#38bdf8" opacity="0.55" />')

    word_rects: list[str] = []
    for w in words:
        x = (float(w["start"]) / total_dur) * w_px
        ww = max(3.0, ((float(w["end"]) - float(w["start"])) / total_dur) * w_px)
        src = w.get("alignment_source", "anchor")
        col = "#22c55e" if src == "anchor" else ("#f59e0b" if src == "waveform_rescue" else "#ef4444")
        word_rects.append(f'<rect x="{x:.1f}" y="24" width="{ww:.1f}" height="22" rx="3" fill="{col}" opacity="0.85"><title>{html.escape(w["word"])} ({w["start"]}s-{w["end"]}s)</title></rect>')

    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w_px} {h_px}" style="background:#09080c;">\n'
        f'  <text x="16" y="16" fill="#fffdf5" font-family="sans-serif" font-size="12">Sync Timeline ({total_dur:.2f}s) — Green: anchor | Amber: waveform_rescue | Red: interpolated</text>\n'
        + "\n".join(bars)
        + "\n"
        + "\n".join(word_rects)
        + "\n</svg>\n"
    )
    out_path.write_text(svg, encoding="utf-8")


def _write_sync_html(out_path: Path, audio_name: str, rms_frames: list[float], total_dur: float, cues: list[dict], report: dict) -> None:
    # Downsample RMS to ~320 bars for interactive canvas
    bins = 320
    peaks: list[float] = []
    for b in range(bins):
        i0 = int((b / bins) * len(rms_frames))
        i1 = max(i0 + 1, int(((b + 1) / bins) * len(rms_frames)))
        peaks.append(round(max(rms_frames[i0:i1]) if rms_frames[i0:i1] else 0.0, 4))

    verdict = "PASS" if report["passed"] else "FAIL"
    lat = report["checks"]["post_pause_onset_latency"]
    html_doc = f"""<!doctype html>
<html lang="hi">
<head>
  <meta charset="utf-8" />
  <title>Caption Sync Check — {html.escape(report["episode"])}</title>
  <style>
    @font-face {{
      font-family: "NotoDevanagari";
      src: url("assets/fonts/NotoSansDevanagari-Variable.ttf") format("truetype");
      font-weight: 700 900;
    }}
    body {{ margin:0; background:#09080c; color:#fffdf5; font-family:system-ui,sans-serif; padding:24px; }}
    .hdr {{ display:flex; justify-content:space-between; align-items:center; margin-bottom:16px; }}
    .badge {{ padding:4px 12px; border-radius:999px; font-weight:700; background:{"#16a34a" if report["passed"] else "#dc2626"}; }}
    #stage {{ height:180px; display:flex; align-items:center; justify-content:center; background:#12101b; border-radius:12px; margin-bottom:16px; font-family:"NotoDevanagari",sans-serif; font-size:44px; font-weight:800; }}
    .w {{ display:inline-block; margin:0 6px; opacity:0.25; transition:opacity 0.08s, transform 0.08s, color 0.08s; }}
    .w.spoken {{ opacity:0.95; color:#fffdf5; }}
    .w.active {{ opacity:1; color:#ffd24a; transform:scale(1.06); }}
    #wave {{ width:100%; height:140px; background:#12101b; border-radius:10px; cursor:pointer; display:block; }}
    .meta {{ margin-top:12px; color:#94a3b8; font-size:14px; }}
  </style>
</head>
<body>
  <div class="hdr">
    <h2>Sync Check: {html.escape(report["episode"])} (Median Onset: {lat["median_ms"]}ms | Max: {lat["max_ms"]}ms)</h2>
    <span class="badge">{verdict}</span>
  </div>
  <div id="stage">Press Spacebar to Play / Pause</div>
  <canvas id="wave" width="1280" height="140"></canvas>
  <audio id="aud" src="{html.escape(audio_name)}" controls style="width:100%;margin-top:12px;"></audio>
  <div class="meta">Controls: Spacebar = Play/Pause | Click waveform = Seek</div>
  <script>
    const cues = {json.dumps(cues, ensure_ascii=False)};
    const peaks = {json.dumps(peaks)};
    const dur = {round(total_dur, 3)};
    const aud = document.getElementById("aud");
    const stage = document.getElementById("stage");
    const wave = document.getElementById("wave");
    const ctx = wave.getContext("2d");

    function drawWave(t) {{
      ctx.clearRect(0, 0, wave.width, wave.height);
      const bw = wave.width / peaks.length;
      const playX = (t / dur) * wave.width;
      peaks.forEach((p, i) => {{
        const h = Math.max(4, p * 220);
        const x = i * bw;
        ctx.fillStyle = x <= playX ? "#ffd24a" : "#38bdf8";
        ctx.fillRect(x, (wave.height - h) / 2, Math.max(2, bw - 1), h);
      }});
      ctx.fillStyle = "#ffffff";
      ctx.fillRect(playX, 0, 2, wave.height);
    }}

    let lastCueId = null;
    let wordSpans = [];

    function render() {{
      const t = aud.currentTime || 0;
      const activeCue = cues.find(c => t >= c.start && t <= c.end);
      if (activeCue) {{
        if (lastCueId !== activeCue.id) {{
          lastCueId = activeCue.id;
          stage.innerHTML = activeCue.words.map(w => `<span class="w">${{w.word}}</span>`).join(" ");
          wordSpans = Array.from(stage.querySelectorAll(".w"));
        }}
        activeCue.words.forEach((w, idx) => {{
          const span = wordSpans[idx];
          if (!span) return;
          const isActive = t >= w.start && t <= w.end;
          const isSpoken = t > w.end;
          span.classList.toggle("active", isActive);
          span.classList.toggle("spoken", !isActive && isSpoken);
        }});
      }} else {{
        if (lastCueId !== "__empty__") {{
          lastCueId = "__empty__";
          wordSpans = [];
          stage.textContent = "…";
        }}
      }}
      drawWave(t);
      requestAnimationFrame(render);
    }}

    wave.addEventListener("click", (e) => {{
      const rect = wave.getBoundingClientRect();
      const frac = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
      aud.currentTime = frac * dur;
    }});
    window.addEventListener("keydown", (e) => {{
      if (e.code === "Space") {{ e.preventDefault(); aud.paused ? aud.play() : aud.pause(); }}
    }});
    requestAnimationFrame(render);
  </script>
</body>
</html>
"""
    out_path.write_text(html_doc, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify caption-to-audio sync against voiceover_clean.wav.")
    parser.add_argument("episode", help="Path to episode directory (e.g. episodes/ep11)")
    parser.add_argument("--audio", default=None, help="Optional override path to WAV/audio file")
    args = parser.parse_args()

    episode_dir = Path(args.episode).resolve()
    audio_override = Path(args.audio).resolve() if args.audio else None
    report = verify_episode_sync(episode_dir, audio_override=audio_override, write_artifacts=True)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report.get("passed") else 1


if __name__ == "__main__":
    raise SystemExit(main())
