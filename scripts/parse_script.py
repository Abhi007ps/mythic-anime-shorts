#!/usr/bin/env python3
"""
Structured Hindi Script & Caption Truth Aligner for mythic-anime-shorts.
Uses ONLY Python's standard library.

Modes:
1. Parse structured script (`script.txt`) -> `parsed_script.json`
2. Align Whisper transcript (`--align transcript.json`) onto exact Devanagari
   `VO:` words from `script.txt` -> `captions_locked.json` (2-4 words/pop,
   preserving exact mythological spellings and never splitting conjuncts).
"""

from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
import unicodedata
from pathlib import Path

SECTION_RE = re.compile(
    r"^\[\s*(\d+(?:\.\d+)?)\s*[–—\-]\s*(\d+(?:\.\d+)?)\s*(?:sec|s)?\s*\|\s*(.+?)\s*\]$",
    re.IGNORECASE,
)
VISUAL_RE = re.compile(r"^\(?\s*Visual\s*:\s*(.+?)\s*\)?$", re.IGNORECASE)
ONSCREEN_RE = re.compile(r"^\(?\s*On-screen\s*(?:text)?\s*:\s*(.+?)\s*\)?$", re.IGNORECASE)
VO_RE = re.compile(r"^VO\s*:\s*(.+)$", re.IGNORECASE)
LOOP_RE = re.compile(r"^Loop\s*Check\s*:\s*(.*)$", re.IGNORECASE)
TITLE_RE = re.compile(r"^(?:Title\s*:\s*|#\s*)(.+)$", re.IGNORECASE)

PUNCT_STRIP = "।|,?!.;:\"'“”‘’()[]{}—–-"


def strip_wrapping_quotes(text: str) -> str:
    s = text.strip()
    pairs = [('"', '"'), ("'", "'"), ("“", "”"), ("‘", "’")]
    for left, right in pairs:
        if len(s) >= 2 and s.startswith(left) and s.endswith(right):
            return s[1:-1].strip()
    return s


def parse_structured_script(script_text: str) -> dict:
    """
    Parse structured script format:
      - Title line
      - [start–end sec | Section Role]
      - (Visual: ...)
      - (On-screen text: ...)
      - VO: "..."
      - Loop Check: ...
    """
    lines = script_text.splitlines()
    title: str | None = None
    sections: list[dict] = []
    current: dict | None = None
    loop_check_lines: list[str] = []
    in_loop_check = False
    open_block: str | None = None  # "visual" | "onscreen" | None

    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            open_block = None
            continue

        # Check Loop Check header
        m_loop = LOOP_RE.match(line)
        if m_loop:
            in_loop_check = True
            open_block = None
            val = m_loop.group(1).strip()
            if val:
                loop_check_lines.append(val)
            continue

        # Check Section header: [start–end sec | Role]
        m_sec = SECTION_RE.match(line)
        if m_sec:
            in_loop_check = False
            open_block = None
            start = float(m_sec.group(1))
            end = float(m_sec.group(2))
            role = m_sec.group(3).strip()
            current = {
                "index": len(sections) + 1,
                "start": round(start, 3),
                "end": round(end, 3),
                "duration": round(max(0.0, end - start), 3),
                "role": role,
                "needs_subcut": (end - start) > 3.5,
                "visuals": [],
                "on_screen_texts": [],
                "vo_lines": [],
            }
            sections.append(current)
            continue

        if in_loop_check:
            loop_check_lines.append(line)
            continue

        # Before first section: capture Title
        if current is None:
            m_title = TITLE_RE.match(line)
            if m_title and title is None:
                title = strip_wrapping_quotes(m_title.group(1))
            elif title is None:
                title = strip_wrapping_quotes(line)
            continue

        # Inside a section
        m_vis = VISUAL_RE.match(line)
        if m_vis and (line.startswith("(") or line.lower().startswith("visual:")):
            val = m_vis.group(1).rstrip(")").strip()
            current["visuals"].append(val)
            open_block = None if line.endswith(")") else "visual"
            continue

        m_on = ONSCREEN_RE.match(line)
        if m_on and (line.startswith("(") or line.lower().startswith("on-screen")):
            val = strip_wrapping_quotes(m_on.group(1).rstrip(")").strip())
            current["on_screen_texts"].append(val)
            open_block = None if line.endswith(")") else "onscreen"
            continue

        m_vo = VO_RE.match(line)
        if m_vo:
            open_block = None
            val = strip_wrapping_quotes(m_vo.group(1))
            if val:
                current["vo_lines"].append(val)
            continue

        # Continuation of multi-line parentheticals or VO
        if open_block == "visual" and current["visuals"]:
            cont = line.rstrip(")").strip()
            current["visuals"][-1] = f"{current['visuals'][-1]} {cont}".strip()
            if line.endswith(")"):
                open_block = None
        elif open_block == "onscreen" and current["on_screen_texts"]:
            cont = strip_wrapping_quotes(line.rstrip(")").strip())
            current["on_screen_texts"][-1] = f"{current['on_screen_texts'][-1]} {cont}".strip()
            if line.endswith(")"):
                open_block = None
        else:
            # Treat standalone quoted or plain line inside section as VO continuation if VO already started
            cleaned = strip_wrapping_quotes(line)
            if cleaned and not cleaned.startswith("("):
                current["vo_lines"].append(cleaned)

    # Finalize section vo_text & collect on_screen_beats
    on_screen_beats: list[dict] = []
    all_vo_lines: list[str] = []
    for sec in sections:
        sec["vo_text"] = " ".join(sec["vo_lines"]).strip()
        if sec["vo_text"]:
            all_vo_lines.append(sec["vo_text"])
        for txt in sec["on_screen_texts"]:
            on_screen_beats.append(
                {
                    "section_index": sec["index"],
                    "section_role": sec["role"],
                    "section_start": sec["start"],
                    "section_end": sec["end"],
                    "text": txt,
                }
            )

    loop_check = " ".join(loop_check_lines).strip() if loop_check_lines else None
    total_duration = max((s["end"] for s in sections), default=0.0)

    return {
        "title": title or "Untitled Mythic Short",
        "total_duration": round(total_duration, 3),
        "section_count": len(sections),
        "has_loop_check": bool(loop_check),
        "loop_check": loop_check,
        "sections": sections,
        "on_screen_beats": on_screen_beats,
        "full_vo_text": " ".join(all_vo_lines).strip(),
    }


def normalize_for_match(word: str) -> str:
    """Normalize Devanagari/Latin token for fuzzy alignment ONLY (never for display)."""
    w = unicodedata.normalize("NFC", word).strip(PUNCT_STRIP).lower()
    # Normalize common Whisper Devanagari nasal/vowel/consonant variations
    replacements = {
        "ँ": "ं",
        "़": "",
        "ऑ": "ओ",
        "औ": "ओ",
        "ऐ": "ए",
        "ई": "इ",
        "ऊ": "उ",
        "ष": "श",
        "ड़": "ड",
        "ढ़": "ढ",
        "फ़": "फ",
        "ज़": "ज",
    }
    for src, dst in replacements.items():
        w = w.replace(src, dst)
    return w


def extract_transcript_words(transcript_data: dict) -> tuple[list[dict], float]:
    """Extract chronological word timestamps from hyperframes transcribe JSON."""
    words: list[dict] = []
    duration = float(transcript_data.get("duration") or 0.0)
    segments = transcript_data.get("segments") or []

    for seg in segments:
        seg_start = float(seg.get("start", 0.0))
        seg_end = float(seg.get("end", seg_start))
        seg_words = seg.get("words") or []
        if seg_words:
            for w in seg_words:
                txt = str(w.get("word", "")).strip()
                if not txt:
                    continue
                ws = float(w.get("start", seg_start))
                we = float(w.get("end", max(ws + 0.05, seg_end)))
                words.append({"word": txt, "start": ws, "end": max(ws + 0.02, we)})
        else:
            raw_tokens = str(seg.get("text", "")).strip().split()
            if raw_tokens:
                step = max(0.05, (seg_end - seg_start) / len(raw_tokens))
                for idx, tok in enumerate(raw_tokens):
                    ws = seg_start + idx * step
                    we = ws + step
                    words.append({"word": tok, "start": ws, "end": we})

    if duration <= 0 and words:
        duration = words[-1]["end"]
    return words, duration


def align_script_words(
    script_words: list[dict], transcript_words: list[dict], total_duration: float
) -> list[dict]:
    """
    Align exact Devanagari script words onto Whisper transcript word timestamps
    using SequenceMatcher anchors + proportional interpolation for mismatched spans.
    """
    if not script_words:
        return []
    if not transcript_words:
        step = max(0.15, total_duration / len(script_words)) if total_duration > 0 else 0.25
        return [
            {
                **sw,
                "start": round(i * step, 3),
                "end": round((i + 1) * step, 3),
            }
            for i, sw in enumerate(script_words)
        ]

    s_norm = [normalize_for_match(w["word"]) for w in script_words]
    t_norm = [normalize_for_match(w["word"]) for w in transcript_words]

    matcher = difflib.SequenceMatcher(None, s_norm, t_norm, autojunk=False)
    aligned: list[dict | None] = [None] * len(script_words)

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            for offset in range(i2 - i1):
                tw = transcript_words[j1 + offset]
                aligned[i1 + offset] = {
                    **script_words[i1 + offset],
                    "start": round(tw["start"], 3),
                    "end": round(tw["end"], 3),
                }
        elif tag == "replace" and (i2 - i1) > 0 and (j2 - j1) > 0:
            span_start = transcript_words[j1]["start"]
            span_end = transcript_words[j2 - 1]["end"]
            count = i2 - i1
            step = max(0.04, (span_end - span_start) / count)
            for offset in range(count):
                ws = span_start + offset * step
                we = span_start + (offset + 1) * step if offset + 1 < count else span_end
                aligned[i1 + offset] = {
                    **script_words[i1 + offset],
                    "start": round(ws, 3),
                    "end": round(max(ws + 0.03, we), 3),
                }

    # Fill any remaining unmapped (inserted in script / deleted in transcript) spans
    n = len(aligned)
    idx = 0
    while idx < n:
        if aligned[idx] is not None:
            idx += 1
            continue
        gap_start_idx = idx
        while idx < n and aligned[idx] is None:
            idx += 1
        gap_end_idx = idx

        prev_end = aligned[gap_start_idx - 1]["end"] if gap_start_idx > 0 else 0.0
        next_start = (
            aligned[gap_end_idx]["start"]
            if gap_end_idx < n
            else max(prev_end + 0.25 * (gap_end_idx - gap_start_idx), total_duration)
        )
        count = gap_end_idx - gap_start_idx
        step = max(0.04, (next_start - prev_end) / count)
        for offset in range(count):
            ws = prev_end + offset * step
            we = ws + step
            aligned[gap_start_idx + offset] = {
                **script_words[gap_start_idx + offset],
                "start": round(ws, 3),
                "end": round(max(ws + 0.03, we), 3),
            }

    return [item for item in aligned if item is not None]


CLAUSE_END_RE = re.compile(r"[।,?\.!;:\—–]+[\"'”’]*$")
EXCLAMATION_END_RE = re.compile(r"[!?][\"'”’]*$")
TRAILING_AUX_TOKENS = {
    "गए", "गया", "गई", "गये", "थे", "था", "थी", "थीं",
    "हैं", "है", "हूँ", "हो", "दिया", "दिए", "दी", "लिया",
    "लिए", "ली", "पड़े", "पड़ा", "पड़ी", "रहा", "रहे", "रही",
    "चुके", "चुका", "चुकी", "के", "की", "का", "में", "पर", "ने", "से", "को",
}
POSTPOSITION_TOKENS = {"के", "की", "का", "में", "पर", "ने", "से", "को"}


def is_clause_end(word: str) -> bool:
    return bool(CLAUSE_END_RE.search(word.strip()))


def _strip_token_punct(word: str) -> str:
    return word.strip(PUNCT_STRIP)


def _chunk_char_len(words: list[dict]) -> int:
    return sum(len(x["word"]) for x in words) + max(0, len(words) - 1)


def _split_segment_naturally(seg: list[dict], min_words: int = 2, max_words: int = 4, max_chars: int = 26) -> list[list[dict]]:
    """Split a pause/clause-bounded word list into natural 2-4 word mobile-legible chunks."""
    if not seg:
        return []

    chunks: list[list[dict]] = []
    buf: list[dict] = []
    in_quote = False

    for idx, w in enumerate(seg):
        tok = w["word"]
        opens_q = any(tok.startswith(q) for q in ("'", '"', "“", "‘")) and not any(tok.endswith(q) for q in ("'", '"', "”", "’"))
        closes_q = any(tok.endswith(q) for q in ("'", '"', "”", "’"))
        if opens_q:
            in_quote = True

        buf.append(w)
        char_len = _chunk_char_len(buf)

        if closes_q:
            in_quote = False

        next_w = seg[idx + 1] if idx + 1 < len(seg) else None
        next_is_aux = bool(next_w and _strip_token_punct(next_w["word"]) in TRAILING_AUX_TOKENS)

        if len(buf) >= max_words:
            chunks.append(buf)
            buf = []
        elif len(buf) >= min_words and not in_quote:
            # Flush if adding the next word would exceed max_chars (unless next word is a short trailing aux that fits <= 28)
            if next_w is not None:
                projected_len = char_len + 1 + len(next_w["word"])
                if projected_len > max_chars and not (next_is_aux and projected_len <= max_chars + 2 and len(buf) < max_words):
                    chunks.append(buf)
                    buf = []
                elif char_len >= 22 and not next_is_aux:
                    chunks.append(buf)
                    buf = []

    if buf:
        chunks.append(buf)

    # Orphan Prevention & 4+1 -> 3+2 Rebalance Pass within this segment
    i = 0
    while i < len(chunks):
        cur = chunks[i]
        if len(cur) == 1 and not EXCLAMATION_END_RE.search(cur[0]["word"]):
            if i > 0:
                prev = chunks[i - 1]
                # Rebalance 4+1 -> 3+2 (or 2+3)
                if len(prev) >= 4:
                    moved = prev.pop()
                    cur.insert(0, moved)
                    if _chunk_char_len(prev) > max_chars and len(prev) >= 3:
                        cur.insert(0, prev.pop())
                elif len(prev) + 1 <= max_words and _chunk_char_len(prev + cur) <= max_chars + 2:
                    prev.extend(cur)
                    chunks.pop(i)
                    continue
            elif i + 1 < len(chunks):
                nxt = chunks[i + 1]
                if len(nxt) + 1 <= max_words and _chunk_char_len(cur + nxt) <= max_chars + 2:
                    chunks[i + 1] = cur + nxt
                    chunks.pop(i)
                    continue
        i += 1

    # Avoid stranding a postposition at the very end of a chunk if next chunk is short
    for j in range(len(chunks) - 1):
        cur = chunks[j]
        nxt = chunks[j + 1]
        if len(cur) >= 3 and len(nxt) < max_words and _strip_token_punct(cur[-1]["word"]) in POSTPOSITION_TOKENS:
            candidate_nxt = [cur[-1]] + nxt
            if _chunk_char_len(candidate_nxt) <= max_chars:
                nxt.insert(0, cur.pop())

    return [c for c in chunks if c]


def group_captions(aligned_words: list[dict], min_words: int = 2, max_words: int = 4) -> list[dict]:
    """
    Group aligned Devanagari words into natural Hindi speech phrases (2-4 words, <=26 chars).
    1. Splits first on acoustic pauses (>= 0.22s), section boundaries, and clause punctuation.
    2. Prevents 1-word trailing orphans (rebalancing 5-word spans to 3+2 / 2+3).
    3. Keeps quoted expressions and trailing Hindi auxiliaries/postpositions attached.
    4. Bridges tiny micro-gaps (<= 0.16s) for continuous cinema subtitle flow.
    Splits ONLY on whitespace boundaries so Hindi conjuncts/matras are never split.
    """
    if not aligned_words:
        return []

    # Step 1: Partition into natural pause/section/clause segments
    segments: list[tuple[list[dict], float]] = []  # (words, pause_before_sec)
    cur_seg: list[dict] = []
    pause_before = 0.0

    for idx, w in enumerate(aligned_words):
        if cur_seg:
            prev = cur_seg[-1]
            gap = round(w["start"] - prev["end"], 3)
            sec_changed = w["section_index"] != prev["section_index"]
            clause_ended = is_clause_end(prev["word"])
            if sec_changed or gap >= 0.22 or clause_ended:
                segments.append((cur_seg, pause_before))
                cur_seg = []
                pause_before = max(0.0, gap)
        cur_seg.append(w)

    if cur_seg:
        segments.append((cur_seg, pause_before))

    # Step 2: Chunk each segment naturally
    all_chunks: list[tuple[list[dict], float]] = []
    for seg_words, seg_pause in segments:
        sub_chunks = _split_segment_naturally(seg_words, min_words=min_words, max_words=max_words, max_chars=26)
        for s_idx, ch in enumerate(sub_chunks):
            all_chunks.append((ch, seg_pause if s_idx == 0 else 0.0))

    # Step 3: Cross-clause orphan prevention (merge 1-word non-exclamation cue if pause < 0.40s)
    merged: list[list[dict]] = []
    for ch, pause_sec in all_chunks:
        if (
            len(ch) == 1
            and not EXCLAMATION_END_RE.search(ch[0]["word"])
            and pause_sec < 0.40
            and merged
            and merged[-1][-1]["section_index"] == ch[0]["section_index"]
        ):
            prev = merged[-1]
            if len(prev) >= 4:
                moved = prev.pop()
                ch.insert(0, moved)
                merged.append(ch)
                continue
            elif len(prev) + 1 <= max_words and _chunk_char_len(prev + ch) <= 28:
                prev.extend(ch)
                continue
        merged.append(ch)

    # Step 4: Build cue objects and bridge tiny micro-gaps (<= 0.16s)
    cues: list[dict] = []
    for idx, buf in enumerate(merged):
        start = round(buf[0]["start"], 3)
        end = round(max(start + 0.08, buf[-1]["end"]), 3)
        cues.append(
            {
                "id": f"cap-{idx + 1}",
                "start": start,
                "end": end,
                "text": " ".join(w["word"] for w in buf),
                "section_index": buf[0]["section_index"],
                "words": [{"word": w["word"], "start": w["start"], "end": w["end"]} for w in buf],
            }
        )

    for i in range(len(cues) - 1):
        gap = round(cues[i + 1]["start"] - cues[i]["end"], 3)
        if 0.0 < gap <= 0.16:
            cues[i]["end"] = cues[i + 1]["start"]

    return cues


def match_on_screen_triggers(parsed: dict, aligned_words: list[dict]) -> list[dict]:
    """Find best spoken trigger timestamp for each (On-screen text: ...) callout."""
    triggers: list[dict] = []
    for beat in parsed.get("on_screen_beats", []):
        sec_idx = beat["section_index"]
        sec_words = [w for w in aligned_words if w["section_index"] == sec_idx]
        target_tokens = [normalize_for_match(t) for t in beat["text"].split() if normalize_for_match(t)]
        trigger_time = beat["section_start"]

        if sec_words and target_tokens:
            first_tok = target_tokens[0]
            best_score = 0.0
            for sw in sec_words:
                score = difflib.SequenceMatcher(None, normalize_for_match(sw["word"]), first_tok).ratio()
                if score > best_score:
                    best_score = score
                    if score >= 0.6:
                        trigger_time = sw["start"]
            if best_score < 0.6:
                trigger_time = sec_words[0]["start"]

        triggers.append(
            {
                "section_index": sec_idx,
                "section_role": beat["section_role"],
                "text": beat["text"],
                "section_start": beat["section_start"],
                "section_end": beat["section_end"],
                "trigger_time": round(trigger_time, 3),
            }
        )
    return triggers


def resolve_paths(target: str) -> tuple[Path, Path]:
    p = Path(target).resolve()
    if p.is_dir():
        script_path = p / "script.txt"
        if not script_path.exists():
            raise FileNotFoundError(f"script.txt not found in episode directory: {p}")
        return script_path, p
    if not p.exists():
        raise FileNotFoundError(f"Script file not found: {p}")
    return p, p.parent


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Parse structured Hindi Short script and align captions to Whisper transcript."
    )
    parser.add_argument("target", help="Path to episode directory or script.txt")
    parser.add_argument("--out", default=None, help="Output path for parsed_script.json")
    parser.add_argument(
        "--align",
        default=None,
        help="Path to Whisper transcript.json (from npx hyperframes transcribe) for Caption Truth Alignment.",
    )
    parser.add_argument(
        "--captions-out",
        default=None,
        help="Output path for captions_locked.json when --align is used.",
    )
    args = parser.parse_args()

    script_path, episode_dir = resolve_paths(args.target)
    out_path = Path(args.out).resolve() if args.out else (episode_dir / "parsed_script.json")

    script_text = script_path.read_text(encoding="utf-8")
    parsed = parse_structured_script(script_text)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(parsed, ensure_ascii=False, indent=2), encoding="utf-8")

    print("=== Structured Script Parsed ===")
    print(f"Script:   {script_path}")
    print(f"Title:    {parsed['title']}")
    print(f"Sections: {parsed['section_count']} (total {parsed['total_duration']:.2f}s)")
    print(f"Sub-cuts: {sum(1 for s in parsed['sections'] if s['needs_subcut'])} sections > 3.5s")
    print(f"OnScreen: {len(parsed['on_screen_beats'])} impact callouts")
    print(f"LoopChk:  {'yes' if parsed['has_loop_check'] else 'no'}")
    print(f"Output:   {out_path}")

    if args.align:
        transcript_path = Path(args.align).resolve()
        if not transcript_path.exists():
            print(f"Error: Transcript file not found: {transcript_path}", file=sys.stderr)
            return 1
        transcript_data = json.loads(transcript_path.read_text(encoding="utf-8"))
        t_words, audio_dur = extract_transcript_words(transcript_data)

        script_words: list[dict] = []
        for sec in parsed["sections"]:
            for tok in sec["vo_text"].split():
                script_words.append({"word": tok, "section_index": sec["index"]})

        aligned = align_script_words(script_words, t_words, audio_dur or parsed["total_duration"])
        cues = group_captions(aligned)
        triggers = match_on_screen_triggers(parsed, aligned)

        captions_out = (
            Path(args.captions_out).resolve()
            if args.captions_out
            else (episode_dir / "captions_locked.json")
        )
        payload = {
            "episode": episode_dir.name,
            "title": parsed["title"],
            "total_duration": round(audio_dur or parsed["total_duration"], 3),
            "cue_count": len(cues),
            "cues": cues,
            "on_screen_triggers": triggers,
        }
        captions_out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        print("=== Caption Truth Alignment ===")
        print(f"Transcript Words: {len(t_words)} -> Script Words: {len(script_words)}")
        print(f"Locked Cues:      {len(cues)} (2-4 words/pop, exact script Devanagari)")
        print(f"Output:           {captions_out}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
