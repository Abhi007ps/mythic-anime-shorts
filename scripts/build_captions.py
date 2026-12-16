#!/usr/bin/env python3
"""
Automated Cinema-Grade Hindi Anime Caption Builder for mythic-anime-shorts.
Reads episodes/<ep>/captions_locked.json, film_bible.json, and shared/templates/palettes.json
to deterministically generate episodes/<ep>/compositions/captions.html.
Uses ONLY Python stdlib. Zero external dependencies.
"""

from __future__ import annotations

import argparse
import html
import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
PALETTES_PATH = ROOT_DIR / "shared" / "templates" / "palettes.json"


def hex_to_rgba(hex_color: str, alpha: float) -> str:
    h = hex_color.strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) != 6:
        return f"rgba(255, 210, 74, {alpha})"
    r = int(h[0:2], 16)
    g = int(h[2:4], 16)
    b = int(h[4:6], 16)
    return f"rgba({r}, {g}, {b}, {alpha})"


def resolve_palette_rim(episode_dir: Path) -> str:
    default_rim = "#ffd24a"
    fb_path = episode_dir / "film_bible.json"
    if not fb_path.exists() or not PALETTES_PATH.exists():
        return default_rim
    try:
        fb = json.loads(fb_path.read_text(encoding="utf-8"))
        palettes = json.loads(PALETTES_PATH.read_text(encoding="utf-8")).get("palettes", {})
        pal_id = fb.get("palette")
        if pal_id and pal_id in palettes:
            return palettes[pal_id].get("colors", {}).get("rim_light", default_rim)
    except Exception:
        pass
    return default_rim


def compute_speech_bands(cues: list[dict]) -> list[tuple[float, float]]:
    """Merge adjacent cues (gap <= 0.35s) into continuous scrim visibility bands."""
    if not cues:
        return []
    bands: list[list[float]] = [[float(cues[0]["start"]), float(cues[0]["end"])]]
    for c in cues[1:]:
        s = float(c["start"])
        e = float(c["end"])
        if s - bands[-1][1] <= 0.35:
            bands[-1][1] = max(bands[-1][1], e)
        else:
            bands.append([s, e])
    return [(round(b[0], 3), round(b[1], 3)) for b in bands]


def build_captions_html(episode_dir: Path, mode: str = "karaoke") -> Path:
    locked_path = episode_dir / "captions_locked.json"
    if not locked_path.exists():
        raise FileNotFoundError(f"captions_locked.json not found in {episode_dir}")

    mode = mode.lower().strip()
    if mode not in ("reveal", "karaoke"):
        mode = "karaoke"

    data = json.loads(locked_path.read_text(encoding="utf-8"))
    cues: list[dict] = data.get("cues") or []
    total_duration = float(data.get("total_duration") or (cues[-1]["end"] if cues else 1.0))
    rim_color = resolve_palette_rim(episode_dir)
    rim_glow = hex_to_rgba(rim_color, 0.45)
    rim_glow_strong = hex_to_rgba(rim_color, 0.72)

    cue_divs: list[str] = []
    cue_js_entries: list[dict] = []

    for cue in cues:
        cid = cue["id"]
        c_start = float(cue["start"])
        c_end = float(cue["end"])
        words = cue.get("words") or []
        if not words:
            words = [{"word": tok, "start": c_start, "end": c_end} for tok in str(cue.get("text", "")).split()]

        cls_extra = ""

        span_parts: list[str] = []
        word_timings: list[dict] = []
        for w_idx, w in enumerate(words):
            w_id = f"{cid}-w{w_idx + 1}"
            w_text = html.escape(str(w["word"]))
            span_parts.append(f'<span id="{w_id}" class="cap-word">{w_text}</span>')
            ws = float(w.get("start", c_start))
            we = float(w.get("end", max(ws + 0.06, c_end)))
            energy = float(w.get("energy", 0.5))
            word_timings.append(
                {
                    "id": f"#{w_id}",
                    "start": round(ws, 3),
                    "end": round(max(ws + 0.05, we), 3),
                    "energy": round(min(1.0, max(0.0, energy)), 2),
                }
            )

        inner_html = " ".join(span_parts)
        cue_divs.append(
            f'    <div id="{cid}" class="cap-group{cls_extra}" data-layout-allow-caption-zone data-layout-allow-safe-zone>{inner_html}</div>'
        )
        cue_js_entries.append(
            {
                "id": f"#{cid}",
                "start": round(c_start, 3),
                "end": round(max(c_start + 0.12, c_end), 3),
                "words": word_timings,
            }
        )

    speech_bands = compute_speech_bands(cues)

    html_out = f"""<template>
  <style>
    @font-face {{
      font-family: "NotoDevanagari";
      src: url("assets/fonts/NotoSansDevanagari-Variable.ttf") format("truetype");
      font-weight: 700 900;
      font-style: normal;
    }}
    @font-face {{
      font-family: "KhandDevanagari";
      src: url("assets/fonts/Khand-Bold.ttf") format("truetype");
      font-weight: 700;
      font-style: normal;
    }}
    #root {{
      position: absolute;
      inset: 0;
      overflow: visible;
      pointer-events: none;
      background: transparent;
    }}
    #cap-scrim {{
      position: absolute;
      left: 40px;
      width: 1000px;
      height: 220px;
      bottom: 415px;
      background: radial-gradient(ellipse at 50% 50%, rgba(7, 6, 11, 0.58) 0%, rgba(7, 6, 11, 0.26) 44%, rgba(7, 6, 11, 0) 72%);
      backdrop-filter: blur(4px);
      -webkit-backdrop-filter: blur(4px);
      mask-image: radial-gradient(ellipse at 50% 50%, #000 20%, transparent 72%);
      -webkit-mask-image: radial-gradient(ellipse at 50% 50%, #000 20%, transparent 72%);
      pointer-events: none;
      opacity: 0;
    }}
    .cap-group {{
      position: absolute;
      left: 60px;
      width: 960px;
      bottom: 495px;
      text-align: center;
      font-family: "NotoDevanagari", "KhandDevanagari", sans-serif;
      font-weight: 800;
      font-size: 42px;
      line-height: 1.38;
      padding-block: 12px;
      letter-spacing: 0.01em;
      white-space: normal;
      text-wrap: balance;
      color: #fffdf5;
      -webkit-text-stroke: 3px #09080c;
      paint-order: stroke fill;
      text-shadow: 0 3px 0 #09080c;
      opacity: 0;
      visibility: hidden;
    }}
    .cap-word {{
      display: inline-block;
      color: #fffdf5;
      opacity: {0 if mode == "reveal" else 0.58};
      transform-origin: 50% 80%;
      will-change: transform, opacity;
    }}
  </style>
  <div id="root" data-composition-id="captions" data-width="1080" data-height="1920">
    <div id="cap-scrim"></div>
{chr(10).join(cue_divs)}
  </div>
  <script>
    (function () {{
      const MODE = {json.dumps(mode)};
      const RIM_COLOR = {json.dumps(rim_color)};
      const RIM_SHADOW = "0 3px 0 #09080c";
      const RIM_SHADOW_STRONG = "0 3px 0 #09080c";
      const BASE_SHADOW = "0 3px 0 #09080c";
      const TOTAL_DURATION = {round(total_duration, 3)};
      const tl = gsap.timeline({{ paused: true }});

      // Anchor timeline duration cleanly for HyperFrames seek accuracy
      tl.to({{}}, {{ duration: TOTAL_DURATION }}, 0);

      // Soft feathered ink scrim fading smoothly with active speech bands
      const scrim = "#cap-scrim";
      const speechBands = {json.dumps(speech_bands)};
      const hasOpeningBand = speechBands.length > 0 && speechBands[0][0] <= 0.08;
      gsap.set(scrim, {{ opacity: hasOpeningBand ? 1 : 0 }});
      tl.set(scrim, {{ opacity: hasOpeningBand ? 1 : 0 }}, 0);
      speechBands.forEach(([bStart, bEnd], bIdx) => {{
        const inAt = Math.max(0, bStart - 0.08);
        const outAt = Math.max(inAt + 0.12, bEnd - 0.04);
        if (!(bIdx === 0 && hasOpeningBand)) {{
          tl.to(scrim, {{ opacity: 1, duration: 0.14, ease: "power2.out", immediateRender: false }}, inAt);
        }}
        tl.to(scrim, {{ opacity: 0, duration: 0.16, ease: "power2.in", immediateRender: false }}, outAt);
      }});

      const cues = {json.dumps(cue_js_entries, ensure_ascii=False)};
      cues.forEach((c, idx) => {{
        const el = c.id;
        const coldOpen = idx === 0 && c.start <= 0.05;
        const enterDur = Math.min(0.11, Math.max(0.06, (c.end - c.start) * 0.35));
        const exitDur = Math.min(0.08, Math.max(0.05, (c.end - c.start) * 0.25));
        const exitAt = Math.max(c.start + enterDur + 0.02, c.end - exitDur);

        if (coldOpen) {{
          gsap.set(el, {{ opacity: 1, y: 0, visibility: "visible" }});
          tl.set(el, {{ opacity: 1, y: 0, visibility: "visible" }}, 0)
            .to(
              el,
              {{ opacity: 0, y: -4, duration: exitDur, ease: "power2.in", immediateRender: false }},
              exitAt
            )
            .set(el, {{ opacity: 0, visibility: "hidden" }}, c.end);
        }} else {{
          gsap.set(el, {{ opacity: 0, y: 10, visibility: "hidden" }});
          tl.set(el, {{ opacity: 0, y: 10, visibility: "hidden" }}, 0);

          tl.set(el, {{ visibility: "visible" }}, c.start)
            .fromTo(
              el,
              {{ opacity: 0, y: 10 }},
              {{ opacity: 1, y: 0, duration: enterDur, ease: "power2.out", immediateRender: false }},
              c.start
            )
            .to(
              el,
              {{ opacity: 0, y: -4, duration: exitDur, ease: "power2.in", immediateRender: false }},
              exitAt
            )
            .set(el, {{ opacity: 0, visibility: "hidden" }}, c.end);
        }}

        // Word-level seek-safe GSAP animation ("reveal" = word-appears-as-spoken, "karaoke" = 3-state)
        c.words.forEach((w, wIdx) => {{
          const highEnergy = (w.energy || 0.5) >= 0.78;
          const activeShadow = highEnergy ? RIM_SHADOW_STRONG : RIM_SHADOW;
          const nextWord = c.words[wIdx + 1];
          const wordDur = Math.max(0.08, w.end - w.start);
          const popDur = MODE === "reveal" ? Math.min(0.09, wordDur * 0.7) : Math.min(0.11, wordDur * 0.65);
          const settleAt = nextWord
            ? Math.max(w.start + popDur, nextWord.start)
            : Math.max(w.start + popDur, w.end - 0.04);

          if (MODE === "reveal") {{
            const isFrame0Word = coldOpen && wIdx === 0;
            if (isFrame0Word) {{
              gsap.set(w.id, {{ opacity: 1, color: RIM_COLOR, y: 0, scale: 1, textShadow: activeShadow }});
              tl.set(w.id, {{ opacity: 1, color: RIM_COLOR, y: 0, scale: 1, textShadow: activeShadow }}, 0)
                .to(
                  w.id,
                  {{
                    opacity: 0.96,
                    color: "#fffdf5",
                    y: 0,
                    scale: 1,
                    textShadow: BASE_SHADOW,
                    duration: 0.09,
                    ease: "power2.inOut",
                    immediateRender: false
                  }},
                  settleAt
                );
            }} else {{
              gsap.set(w.id, {{ opacity: 0, color: "#fffdf5", y: 8, scale: 0.92, textShadow: BASE_SHADOW }});
              tl.set(w.id, {{ opacity: 0, color: "#fffdf5", y: 8, scale: 0.92, textShadow: BASE_SHADOW }}, 0);

              tl.fromTo(
                w.id,
                {{ opacity: 0, color: "#fffdf5", y: 8, scale: 0.92, textShadow: BASE_SHADOW }},
                {{
                  opacity: 1,
                  color: RIM_COLOR,
                  y: 0,
                  scale: 1,
                  textShadow: activeShadow,
                  duration: popDur,
                  ease: "power2.out",
                  immediateRender: false
                }},
                w.start
              ).to(
                w.id,
                {{
                  opacity: 0.96,
                  color: "#fffdf5",
                  y: 0,
                  scale: 1,
                  textShadow: BASE_SHADOW,
                  duration: 0.09,
                  ease: "power2.inOut",
                  immediateRender: false
                }},
                settleAt
              );
            }}
          }} else {{
            const isFrame0Word = coldOpen && wIdx === 0;
            if (isFrame0Word) {{
              gsap.set(w.id, {{ opacity: 1, color: RIM_COLOR, y: 0, scale: 1, textShadow: activeShadow }});
              tl.set(w.id, {{ opacity: 1, color: RIM_COLOR, y: 0, scale: 1, textShadow: activeShadow }}, 0)
                .to(
                  w.id,
                  {{
                    opacity: 0.94,
                    color: "#fffdf5",
                    y: 0,
                    scale: 1,
                    textShadow: BASE_SHADOW,
                    duration: 0.10,
                    ease: "power2.inOut",
                    immediateRender: false
                  }},
                  settleAt
                );
            }} else {{
              gsap.set(w.id, {{ opacity: 0.58, color: "#fffdf5", y: 0, scale: 1, textShadow: BASE_SHADOW }});
              tl.set(w.id, {{ opacity: 0.58, color: "#fffdf5", y: 0, scale: 1, textShadow: BASE_SHADOW }}, 0);

              tl.fromTo(
                w.id,
                {{ opacity: 0.58, color: "#fffdf5", y: 0, scale: 1, textShadow: BASE_SHADOW }},
                {{
                  opacity: 1,
                  color: RIM_COLOR,
                  y: 0,
                  scale: 1,
                  textShadow: activeShadow,
                  duration: popDur,
                  ease: "power2.out",
                  immediateRender: false
                }},
                w.start
              ).to(
                w.id,
                {{
                  opacity: 0.94,
                  color: "#fffdf5",
                  y: 0,
                  scale: 1,
                  textShadow: BASE_SHADOW,
                  duration: 0.10,
                  ease: "power2.inOut",
                  immediateRender: false
                }},
                settleAt
              );
            }}
          }}
        }});
      }});

      window.__timelines = window.__timelines || {{}};
      window.__timelines["captions"] = tl;
    }})();
  </script>
</template>
"""

    out_path = episode_dir / "compositions" / "captions.html"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(html_out, encoding="utf-8")
    return out_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Build cinema-grade seek-safe captions.html from captions_locked.json.")
    parser.add_argument("episode", help="Path to episode directory (e.g. episodes/ep11)")
    parser.add_argument(
        "--mode",
        choices=("reveal", "karaoke"),
        default="karaoke",
        help="Word animation mode: karaoke (default, 3-state highlight) or reveal (word-appears-as-spoken).",
    )
    args = parser.parse_args()

    episode_dir = Path(args.episode).resolve()
    if not episode_dir.exists():
        print(f"Error: Episode directory not found: {episode_dir}", file=sys.stderr)
        return 1

    out_path = build_captions_html(episode_dir, mode=args.mode)
    print(f"Generated cinema captions ({args.mode}): {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
