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
import math
import re
import struct
import subprocess
import sys
import unicodedata
import wave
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


def extract_transcript_words(transcript_data: dict | list) -> tuple[list[dict], float]:
    """Extract chronological word timestamps from hyperframes transcribe JSON."""
    words: list[dict] = []
    if isinstance(transcript_data, list):
        for w in transcript_data:
            if not isinstance(w, dict):
                continue
            txt = str(w.get("word") or w.get("text") or "").strip()
            if not txt:
                continue
            ws = float(w.get("start", 0.0))
            we = float(w.get("end", ws + 0.05))
            words.append({"word": txt, "start": ws, "end": max(ws + 0.02, we)})
        duration = words[-1]["end"] if words else 0.0
        return words, duration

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


STOP_WORDS = {
    "के", "की", "का", "में", "पर", "ने", "से", "को", "है", "हैं",
    "था", "थे", "थी", "थीं", "और", "तो", "वो", "ये", "इस", "उस",
    "एक", "भी", "ही", "कि", "जो", "जब", "तब", "अब", "पर", "या",
}


def phonetic_skeleton(word: str) -> str:
    """Fold near-homophone Devanagari (and Whisper Urdu-script) consonants/vowels for robust DP matching."""
    w = normalize_for_match(word)
    # Multi-char ligatures / common Whisper confusions
    w = w.replace("क्ष", "कश").replace("ज्ञ", "गय").replace("श्र", "सर").replace("ऋ", "रि")
    fold = {
        "श": "स",
        "ष": "स",
        "व": "ब",
        "ण": "न",
        "ङ": "न",
        "ञ": "न",
        "ख": "क",
        "घ": "ग",
        "छ": "च",
        "झ": "ज",
        "ठ": "ट",
        "ढ": "ड",
        "थ": "त",
        "ध": "द",
        "फ": "प",
        "भ": "ब",
        "ा": "अ",
        "ि": "इ",
        "ी": "इ",
        "ु": "उ",
        "ू": "उ",
        "े": "ए",
        "ै": "ए",
        "ो": "ओ",
        "ौ": "ओ",
        "ः": "ह",
        # Perso-Arabic / Urdu script fallback (Whisper -l hi occasionally emits Urdu script)
        "ا": "अ", "آ": "अ", "أ": "अ", "إ": "अ", "ع": "अ", "ٰ": "अ",
        "ب": "ब", "پ": "प", "ت": "त", "ط": "त", "ٹ": "ट",
        "ث": "स", "س": "स", "ص": "स", "ش": "स",
        "ج": "ज", "ز": "ज", "ذ": "ज", "ض": "ज", "ظ": "ज", "ژ": "ज",
        "چ": "च", "ح": "ह", "ہ": "ह", "ۃ": "ह", "ة": "ह", "ھ": "",
        "خ": "क", "ک": "क", "ق": "क",
        "د": "द", "ڈ": "ड", "ڑ": "ड", "ر": "र",
        "غ": "ग", "گ": "ग", "ف": "प",
        "ل": "ल", "م": "म", "ن": "न", "ں": "ं",
        "و": "ओ", "ؤ": "ओ",
        "ی": "इ", "ے": "ए", "ئ": "इ",
        "َ": "", "ِ": "", "ُ": "", "ً": "", "ٍ": "", "ٌ": "", "ّ": "", "ْ": "",
    }
    return "".join(fold.get(ch, ch) for ch in w)


def count_aksharas(word: str) -> int:
    """Estimate Devanagari syllable (akshara) count for waveform-guided duration weighting."""
    clean = _strip_token_punct(word)
    if not clean:
        return 1
    # Count Devanagari consonants/independent vowels not immediately preceded by halant (\u094d)
    # or Latin vowel clusters
    dev_syllables = 0
    chars = list(clean)
    for idx, ch in enumerate(chars):
        code = ord(ch)
        is_indep_vowel = 0x0904 <= code <= 0x0914
        is_cons = 0x0915 <= code <= 0x0939 or 0x0958 <= code <= 0x095F
        if is_indep_vowel:
            dev_syllables += 1
        elif is_cons:
            if idx > 0 and chars[idx - 1] == "\u094d":
                continue
            dev_syllables += 1
    if dev_syllables > 0:
        return dev_syllables
    latin_groups = re.findall(r"[aeiouy]+", clean.lower())
    return max(1, len(latin_groups))


def load_rms_envelope(audio_path: Path | None, frame_ms: int = 10) -> tuple[list[float], float]:
    """
    Read 10ms RMS amplitude frames (0.0..1.0) from WAV via wave+struct,
    falling back to FFmpeg s16le stdout if needed.
    """
    if audio_path is None or not audio_path.exists():
        return [], 0.0

    pcm_bytes = b""
    sample_rate = 16000
    n_channels = 1

    try:
        with wave.open(str(audio_path), "rb") as wf:
            sampwidth = wf.getsampwidth()
            sample_rate = wf.getframerate()
            n_channels = wf.getnchannels()
            if sampwidth == 2 and sample_rate > 0:
                pcm_bytes = wf.readframes(wf.getnframes())
    except Exception:
        pcm_bytes = b""

    if not pcm_bytes:
        try:
            res = subprocess.run(
                [
                    "ffmpeg", "-hide_banner", "-loglevel", "error",
                    "-i", str(audio_path), "-ac", "1", "-ar", "16000", "-f", "s16le", "-",
                ],
                capture_output=True,
                check=True,
            )
            pcm_bytes = res.stdout
            sample_rate = 16000
            n_channels = 1
        except Exception:
            return [], 0.0

    total_samples = len(pcm_bytes) // (2 * max(1, n_channels))
    if total_samples <= 0:
        return [], 0.0

    samples_per_frame = max(1, int(round(sample_rate * (frame_ms / 1000.0))))
    rms_frames: list[float] = []
    step_bytes = samples_per_frame * n_channels * 2

    for offset in range(0, len(pcm_bytes) - (2 * n_channels) + 1, step_bytes):
        chunk = pcm_bytes[offset : offset + step_bytes]
        n_vals = len(chunk) // 2
        if n_vals <= 0:
            continue
        vals = struct.unpack(f"<{n_vals}h", chunk)
        if n_channels == 1:
            sq_sum = sum(v * v for v in vals)
            rms = math.sqrt(sq_sum / n_vals) / 32768.0
        else:
            mono_count = n_vals // n_channels
            sq_sum = 0.0
            for i in range(mono_count):
                s = sum(vals[i * n_channels : (i + 1) * n_channels]) / n_channels
                sq_sum += s * s
            rms = math.sqrt(sq_sum / max(1, mono_count)) / 32768.0
        rms_frames.append(rms)

    duration = total_samples / float(sample_rate)
    return rms_frames, duration


def detect_speech_islands(rms_frames: list[float], frame_sec: float = 0.01) -> tuple[list[tuple[float, float]], float]:
    """Detect active speech islands [(start, end), ...] and adaptive RMS threshold."""
    if not rms_frames:
        return [], 0.02

    sorted_rms = sorted(rms_frames)
    p15 = sorted_rms[min(len(sorted_rms) - 1, int(len(sorted_rms) * 0.15))]
    p95 = sorted_rms[min(len(sorted_rms) - 1, int(len(sorted_rms) * 0.95))]
    thresh = max(0.012, min(0.06, max(p15 * 2.6, p95 * 0.08)))

    raw_active = [r >= thresh for r in rms_frames]
    # Bridge tiny internal dips <= 0.10s (10 frames)
    bridge_frames = max(1, int(round(0.10 / frame_sec)))
    active = list(raw_active)
    i = 0
    n = len(active)
    while i < n:
        if not active[i]:
            j = i
            while j < n and not active[j]:
                j += 1
            if i > 0 and j < n and (j - i) <= bridge_frames:
                for k in range(i, j):
                    active[k] = True
            i = j
        else:
            i += 1

    islands: list[tuple[float, float]] = []
    i = 0
    while i < n:
        if active[i]:
            j = i
            while j < n and active[j]:
                j += 1
            s_t = round(i * frame_sec, 3)
            e_t = round(j * frame_sec, 3)
            if e_t - s_t >= 0.08:
                islands.append((s_t, e_t))
            i = j
        else:
            i += 1

    return islands, thresh


def _snap_to_nearest_onset(
    target_t: float,
    islands: list[tuple[float, float]],
    min_t: float,
    max_t: float,
    window: float = 0.12,
) -> float:
    if not islands:
        return target_t
    best_t = target_t
    best_dist = window + 1e-6
    for s_t, _e_t in islands:
        d = abs(s_t - target_t)
        if d <= window and d < best_dist and min_t <= s_t <= max_t:
            best_dist = d
            best_t = s_t
    return round(best_t, 3)


def _compute_word_energy(
    start_t: float, end_t: float, rms_frames: list[float], ref_rms: float, frame_sec: float = 0.01
) -> float:
    if not rms_frames or ref_rms <= 0:
        return 0.5
    i0 = max(0, int(math.floor(start_t / frame_sec)))
    i1 = min(len(rms_frames), max(i0 + 1, int(math.ceil(end_t / frame_sec))))
    seg = rms_frames[i0:i1]
    if not seg:
        return 0.5
    peak = max(seg)
    mean_rms = math.sqrt(sum(v * v for v in seg) / len(seg))
    blended = 0.65 * mean_rms + 0.35 * peak
    return round(min(1.0, max(0.0, blended / ref_rms)), 2)


def _distribute_words_weighted(
    words: list[dict],
    span_start: float,
    span_end: float,
    islands: list[tuple[float, float]],
) -> tuple[list[tuple[float, float]], str]:
    """
    Distribute words over active speech islands inside [span_start, span_end]
    weighted by Devanagari akshara count. Returns ([(start, end), ...], source).
    """
    count = len(words)
    if count == 0:
        return [], "interpolated"

    weights = [max(1, count_aksharas(w["word"])) for w in words]
    total_w = float(sum(weights))

    # Find overlapping active speech islands in [span_start - 0.04, span_end + 0.04]
    clipped: list[tuple[float, float]] = []
    for s_t, e_t in islands:
        cs = max(span_start, s_t)
        ce = min(span_end, e_t)
        if ce - cs >= 0.08:
            clipped.append((cs, ce))

    total_speech = sum(e - s for s, e in clipped)
    if clipped and total_speech >= max(0.18, count * 0.08):
        # Map cumulative akshara fraction onto concatenated speech island time
        cum_speech: list[tuple[float, float, float, float]] = []
        acc = 0.0
        for cs, ce in clipped:
            dur = ce - cs
            cum_speech.append((acc, acc + dur, cs, ce))
            acc += dur

        def map_speech_t(u: float) -> float:
            target = max(0.0, min(total_speech, u * total_speech))
            for a0, a1, cs, ce in cum_speech:
                if target <= a1 + 1e-6:
                    frac = (target - a0) / max(1e-6, a1 - a0)
                    return cs + frac * (ce - cs)
            return cum_speech[-1][3]

        out: list[tuple[float, float]] = []
        cur_w = 0.0
        for wt in weights:
            ws = map_speech_t(cur_w / total_w)
            cur_w += wt
            we = map_speech_t(cur_w / total_w)
            out.append((round(ws, 3), round(max(ws + 0.06, we), 3)))
        return out, "waveform_rescue"

    # Fallback: proportional akshara interpolation across [span_start, span_end]
    avail = max(0.08 * count, span_end - span_start)
    out = []
    cur_t = span_start
    for wt in weights:
        dur = avail * (wt / total_w)
        ws = cur_t
        we = cur_t + dur
        out.append((round(ws, 3), round(max(ws + 0.05, we), 3)))
        cur_t = we
    return out, "interpolated"


def align_script_words(
    script_words: list[dict],
    transcript_words: list[dict],
    total_duration: float,
    audio_path: Path | None = None,
) -> list[dict]:
    """
    Align exact Devanagari script words onto Whisper transcript word timestamps
    using a phonetic-skeleton monotonic Needleman-Wunsch DP aligner,
    waveform-guided gap rescue, post-pause RMS onset snapping, and vocal energy scoring.
    """
    rms_frames, wav_dur = load_rms_envelope(audio_path)
    if wav_dur > 0:
        total_duration = max(total_duration, wav_dur)
    islands, _thresh = detect_speech_islands(rms_frames)
    ref_rms = 0.0
    if rms_frames:
        s_rms = sorted(rms_frames)
        ref_rms = max(0.02, s_rms[min(len(s_rms) - 1, int(len(s_rms) * 0.92))])

    if not script_words:
        return []

    if not transcript_words:
        spans, src = _distribute_words_weighted(script_words, 0.0, total_duration or len(script_words) * 0.25, islands)
        out = []
        for sw, (ws, we) in zip(script_words, spans):
            out.append({
                **sw,
                "start": ws,
                "end": we,
                "energy": _compute_word_energy(ws, we, rms_frames, ref_rms),
                "alignment_source": src,
            })
        return out

    n = len(script_words)
    m = len(transcript_words)
    s_norm = [normalize_for_match(w["word"]) for w in script_words]
    t_norm = [normalize_for_match(w["word"]) for w in transcript_words]
    s_skel = [phonetic_skeleton(w["word"]) for w in script_words]
    t_skel = [phonetic_skeleton(w["word"]) for w in transcript_words]

    # Monotonic Needleman-Wunsch DP
    gap_pen = -0.35
    dp = [[0.0] * (m + 1) for _ in range(n + 1)]
    bt = [[0] * (m + 1) for _ in range(n + 1)]  # 1: diag, 2: up (skip script), 3: left (skip transcript)
    for i in range(1, n + 1):
        dp[i][0] = dp[i - 1][0] + gap_pen
        bt[i][0] = 2
    for j in range(1, m + 1):
        dp[0][j] = dp[0][j - 1] + gap_pen
        bt[0][j] = 3

    for i in range(1, n + 1):
        sw_n = s_norm[i - 1]
        sw_k = s_skel[i - 1]
        is_stop = sw_n in STOP_WORDS
        for j in range(1, m + 1):
            tw_n = t_norm[j - 1]
            tw_k = t_skel[j - 1]
            if sw_n and sw_n == tw_n:
                match_score = 1.35
            else:
                sim = difflib.SequenceMatcher(None, sw_k, tw_k).ratio() if (sw_k or tw_k) else 0.0
                if is_stop and sim < 0.72:
                    match_score = -0.60
                else:
                    match_score = (sim * 2.0) - 0.85  # >= +0.35 when sim >= 0.60

            v_diag = dp[i - 1][j - 1] + match_score
            v_up = dp[i - 1][j] + gap_pen
            v_left = dp[i][j - 1] + gap_pen
            if v_diag >= v_up and v_diag >= v_left:
                dp[i][j] = v_diag
                bt[i][j] = 1
            elif v_up >= v_left:
                dp[i][j] = v_up
                bt[i][j] = 2
            else:
                dp[i][j] = v_left
                bt[i][j] = 3

    # Backtrack candidate anchors
    raw_anchors: list[tuple[int, int]] = []
    i, j = n, m
    while i > 0 and j > 0:
        move = bt[i][j]
        if move == 1:
            sim = difflib.SequenceMatcher(None, s_skel[i - 1], t_skel[j - 1]).ratio()
            if s_norm[i - 1] == t_norm[j - 1] or sim >= 0.55:
                raw_anchors.append((i - 1, j - 1))
            i -= 1
            j -= 1
        elif move == 2:
            i -= 1
        else:
            j -= 1
    raw_anchors.reverse()

    # Speaking-rate jump filter: block isolated weak stop-word anchors creating >8.5 w/s or <0.5 w/s jumps
    aligned: list[dict | None] = [None] * n
    kept_anchors: list[tuple[int, int]] = []
    for si, tj in raw_anchors:
        if kept_anchors:
            prev_si, prev_tj = kept_anchors[-1]
            dw = si - prev_si
            dt = transcript_words[tj]["start"] - transcript_words[prev_tj]["end"]
            if dw > 1 and dt > 0.35:
                wps = dw / dt
                is_weak_stop = (s_norm[si] in STOP_WORDS) and (s_norm[si] != t_norm[tj])
                if is_weak_stop and (wps > 8.5 or wps < 0.5):
                    continue
        kept_anchors.append((si, tj))

    for si, tj in kept_anchors:
        tw = transcript_words[tj]
        aligned[si] = {
            **script_words[si],
            "start": round(tw["start"], 3),
            "end": round(tw["end"], 3),
            "alignment_source": "anchor",
        }

    # Fill unmapped spans via Waveform Gap Rescue (weighted by akshara count)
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
        if gap_end_idx < n and aligned[gap_end_idx] is not None and (next_start - prev_end) < 0.09:
            fused_start = max(prev_end, min(next_start, aligned[gap_end_idx]["start"]))
            fused_end = aligned[gap_end_idx]["end"]
            span_start = prev_end if prev_end < fused_start else fused_start
            fused_words = script_words[gap_start_idx : gap_end_idx + 1]
            span_end = max(fused_end, span_start + 0.08 * len(fused_words))
            weights = [max(1, count_aksharas(w["word"])) for w in fused_words]
            total_w = float(sum(weights))
            cur_t = span_start
            total_span = max(0.08 * len(fused_words), span_end - span_start)
            for offset, wt in enumerate(weights):
                ws = round(cur_t, 3)
                cur_t += total_span * (wt / total_w)
                we = round(cur_t, 3)
                target_idx = gap_start_idx + offset
                src_label = (
                    aligned[target_idx]["alignment_source"]
                    if aligned[target_idx] is not None
                    else "fused_split"
                )
                aligned[target_idx] = {
                    **script_words[target_idx],
                    "start": ws,
                    "end": max(round(ws + 0.02, 3), we),
                    "alignment_source": src_label,
                }
        else:
            span_words = script_words[gap_start_idx:gap_end_idx]
            spans, src = _distribute_words_weighted(span_words, prev_end, next_start, islands)
            for offset, (ws, we) in enumerate(spans):
                aligned[gap_start_idx + offset] = {
                    **script_words[gap_start_idx + offset],
                    "start": ws,
                    "end": we,
                    "alignment_source": src,
                }

    result = [item for item in aligned if item is not None]

    def _active_ratio(ws: float, we: float) -> float:
        if not rms_frames:
            return 1.0
        i0 = max(0, int(math.floor(ws / 0.01)))
        i1 = min(len(rms_frames), max(i0 + 1, int(math.ceil(we / 0.01))))
        seg = rms_frames[i0:i1]
        return (sum(1 for v in seg if v >= _thresh) / len(seg)) if seg else 0.0

    # Audio-grounding pass:
    # 1) Snap post-pause word starts (gap >= 0.14s) and first word to nearest local RMS speech onset (+-0.30s)
    # 2) Trim silence tails/heads and rescue ghost words that landed in pauses
    # 3) Enforce minimum word duration >= 0.09s
    for k, w in enumerate(result):
        prev_end = result[k - 1]["end"] if k > 0 else 0.0
        next_start = result[k + 1]["start"] if k + 1 < len(result) else total_duration
        gap = w["start"] - prev_end

        if (k == 0 or gap >= 0.14) and islands:
            # If prev word and current word lie inside the same continuous speech island,
            # bridge the artificial Whisper micro-gap so karaoke flow stays continuous.
            same_island = False
            if k > 0 and gap < 0.55:
                for is_s, is_e in islands:
                    if is_s <= prev_end <= is_e and is_s <= w["start"] <= is_e:
                        same_island = True
                        break
            if same_island:
                result[k - 1]["end"] = round(max(result[k - 1]["end"], w["start"] - 0.05), 3)
                prev_end = result[k - 1]["end"]
            else:
                # Allow snapping forward or backward up to 0.45s to hit the true speech island onset
                nearest = min(islands, key=lambda isl: abs(isl[0] - w["start"]))
                if abs(nearest[0] - w["start"]) <= 0.45 and prev_end <= nearest[0]:
                    if nearest[0] <= next_start - 0.09:
                        w["start"] = round(nearest[0], 3)
                        if w["end"] < w["start"] + 0.09:
                            w["end"] = round(min(next_start, w["start"] + 0.12), 3)
                    elif k + 1 < len(result) and result[k + 1]["end"] - nearest[0] >= 0.20:
                        w["start"] = round(nearest[0], 3)
                        w["end"] = round(nearest[0] + 0.09, 3)
                        result[k + 1]["start"] = w["end"]

        # Silence-tail / ghost-word rescue
        if islands and _active_ratio(w["start"], w["end"]) < 0.25:
            overlapping = [
                (is_s, is_e)
                for is_s, is_e in islands
                if min(w["end"], is_e) - max(w["start"], is_s) > 0.0
            ]
            if overlapping:
                # Pick the island with the largest overlap
                is_s, is_e = max(overlapping, key=lambda isl: min(w["end"], isl[1]) - max(w["start"], isl[0]))
                new_s = max(prev_end, is_s if w["start"] < is_s else w["start"])
                new_e = min(next_start, is_e + 0.02 if w["end"] > is_e else w["end"])
                if new_e - new_s < 0.09:
                    if new_s + 0.09 <= next_start:
                        new_e = new_s + 0.09
                    elif k + 1 < len(result) and result[k + 1]["end"] - new_s >= 0.20:
                        new_e = new_s + 0.09
                        result[k + 1]["start"] = round(new_e, 3)
                    else:
                        new_s = max(prev_end, min(new_s, is_e - 0.09))
                        new_e = min(next_start, max(new_e, new_s + 0.09))
                if _active_ratio(new_s, new_e) > _active_ratio(w["start"], w["end"]):
                    w["start"] = round(new_s, 3)
                    w["end"] = round(new_e, 3)
            else:
                # Word landed completely in silence: check nearest island within 0.35s
                next_islands = [isl for isl in islands if isl[0] >= w["end"] - 0.02 and isl[0] - w["end"] <= 0.35]
                nearest = next_islands[0] if next_islands else min(islands, key=lambda isl: min(abs(w["start"] - isl[1]), abs(isl[0] - w["end"])))
                is_s, is_e = nearest
                if w["start"] >= is_e and w["start"] - is_e <= 0.35:
                    # Just after an island: borrow the tail of that island (and trim prev if needed)
                    slot_s = max(is_s, is_e - 0.12)
                    if k > 0 and result[k - 1]["end"] > slot_s and result[k - 1]["end"] - result[k - 1]["start"] > 0.18:
                        result[k - 1]["end"] = round(slot_s, 3)
                        prev_end = slot_s
                    if prev_end <= slot_s:
                        w["start"] = round(slot_s, 3)
                        w["end"] = round(min(next_start, is_e + 0.02), 3)
                elif is_s >= w["end"] and is_s - w["end"] <= 0.35:
                    # Just before an island: snap into the head of that island (borrowing 0.09s from next word if needed)
                    if is_s + 0.09 <= next_start:
                        w["start"] = round(max(prev_end, is_s), 3)
                        w["end"] = round(min(next_start, max(w["start"] + 0.12, min(is_e, w["start"] + 0.25))), 3)
                    elif k + 1 < len(result) and result[k + 1]["end"] - is_s >= 0.20:
                        w["start"] = round(max(prev_end, is_s), 3)
                        w["end"] = round(w["start"] + 0.09, 3)
                        result[k + 1]["start"] = w["end"]
                    elif k + 2 < len(result) and result[k + 2]["end"] - is_s >= 0.28:
                        span_s = max(prev_end, is_s)
                        span_e = result[k + 2]["end"]
                        step = (span_e - span_s) / 3.0
                        w["start"] = round(span_s, 3)
                        w["end"] = round(span_s + step, 3)
                        result[k + 1]["start"] = w["end"]
                        result[k + 1]["end"] = round(span_s + 2.0 * step, 3)
                        result[k + 2]["start"] = result[k + 1]["end"]

        # Enforce minimum word duration >= 0.09s
        if w["end"] - w["start"] < 0.09:
            cand_end = min(next_start, w["start"] + 0.09)
            if cand_end - w["start"] >= 0.09:
                w["end"] = round(cand_end, 3)
            elif k + 1 < len(result) and result[k + 1]["end"] - w["start"] >= 0.19:
                w["end"] = round(w["start"] + 0.09, 3)
                result[k + 1]["start"] = w["end"]
            else:
                w["start"] = round(max(prev_end, cand_end - 0.09), 3)
                w["end"] = round(max(w["start"] + 0.085, cand_end), 3)

        w["energy"] = _compute_word_energy(w["start"], w["end"], rms_frames, ref_rms)

    # Strict monotonic non-overlap guarantee: w[k].end <= w[k+1].start
    for k in range(len(result) - 1):
        if result[k]["end"] > result[k + 1]["start"]:
            if result[k + 1]["start"] - result[k]["start"] >= 0.05:
                result[k]["end"] = round(result[k + 1]["start"], 3)
            else:
                mid = round((result[k]["end"] + result[k + 1]["start"]) / 2.0, 3)
                result[k]["end"] = mid
                result[k + 1]["start"] = mid
                if result[k + 1]["end"] <= result[k + 1]["start"]:
                    result[k + 1]["end"] = round(result[k + 1]["start"] + 0.05, 3)

    return result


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


def _strip_all_punct(word: str) -> str:
    """Remove all punctuation characters from a caption token while preserving Devanagari/Latin letters & marks."""
    return "".join(ch for ch in word if ch not in PUNCT_STRIP).strip()


def _split_segment_naturally(seg: list[dict], min_words: int = 4, max_words: int = 6, max_chars: int = 42) -> list[list[dict]]:
    """Split a pause/clause-bounded word list into natural >=4-word mobile-legible chunks."""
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
            if next_w is not None:
                projected_len = char_len + 1 + len(next_w["word"])
                if projected_len > max_chars and not (next_is_aux and projected_len <= max_chars + 4 and len(buf) < max_words):
                    chunks.append(buf)
                    buf = []
                elif char_len >= 34 and not next_is_aux:
                    chunks.append(buf)
                    buf = []

    if buf:
        chunks.append(buf)

    # Ensure every chunk has >= min_words where possible (rebalance or merge short trailing chunks)
    i = 0
    while i < len(chunks):
        cur = chunks[i]
        if len(cur) < min_words:
            if i > 0:
                prev = chunks[i - 1]
                if len(prev) + len(cur) <= max_words + 1:
                    prev.extend(cur)
                    chunks.pop(i)
                    continue
                elif len(prev) > min_words:
                    while len(cur) < min_words and len(prev) > min_words:
                        cur.insert(0, prev.pop())
            elif i + 1 < len(chunks):
                nxt = chunks[i + 1]
                if len(cur) + len(nxt) <= max_words + 1:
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


def group_captions(aligned_words: list[dict], min_words: int = 4, max_words: int = 6) -> list[dict]:
    """
    Group aligned Devanagari words into clean, punctuation-free Hindi speech phrases (>= 4 words/cue).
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
            if sec_changed or gap >= 0.35 or clause_ended:
                segments.append((cur_seg, pause_before))
                cur_seg = []
                pause_before = max(0.0, gap)
        cur_seg.append(w)

    if cur_seg:
        segments.append((cur_seg, pause_before))

    # Step 2: Chunk each segment naturally
    all_chunks: list[tuple[list[dict], float]] = []
    for seg_words, seg_pause in segments:
        sub_chunks = _split_segment_naturally(seg_words, min_words=min_words, max_words=max_words, max_chars=42)
        for s_idx, ch in enumerate(sub_chunks):
            all_chunks.append((ch, seg_pause if s_idx == 0 else 0.0))

    # Step 3: Cross-clause merge so every cue has >= min_words (4+)
    # Never merge across a pause >= 0.45s or across different section_index boundaries when pause >= 0.30s.
    merged: list[list[dict]] = []
    for ch, pause_sec in all_chunks:
        if len(ch) < min_words and merged:
            prev = merged[-1]
            sec_diff = ch[0]["section_index"] != prev[-1]["section_index"]
            gap_sec = max(pause_sec, round(ch[0]["start"] - prev[-1]["end"], 3))
            can_merge = gap_sec < 0.45 and not (sec_diff and gap_sec >= 0.30)
            if can_merge:
                if len(prev) + len(ch) <= max_words + 2:
                    prev.extend(ch)
                    continue
                elif len(prev) > min_words:
                    while len(ch) < min_words and len(prev) > min_words:
                        ch.insert(0, prev.pop())
        merged.append(ch)

    # Forward pass in case the very first chunk has < min_words
    i = 0
    while i < len(merged) - 1:
        if len(merged[i]) < min_words:
            gap_sec = round(merged[i + 1][0]["start"] - merged[i][-1]["end"], 3)
            sec_diff = merged[i + 1][0]["section_index"] != merged[i][-1]["section_index"]
            can_merge = gap_sec < 0.45 and not (sec_diff and gap_sec >= 0.30)
            if can_merge:
                if len(merged[i]) + len(merged[i + 1]) <= max_words + 2:
                    merged[i].extend(merged[i + 1])
                    merged.pop(i + 1)
                    continue
                while len(merged[i]) < min_words and len(merged[i + 1]) > min_words:
                    merged[i].append(merged[i + 1].pop(0))
        i += 1

    # Step 4: Strip all punctuation from words & cue text, build cue objects
    cues: list[dict] = []
    for idx, buf in enumerate(merged):
        clean_buf = []
        for w in buf:
            cw = _strip_all_punct(w["word"])
            if cw:
                clean_buf.append({**w, "word": cw})
        if not clean_buf:
            continue
        start = round(clean_buf[0]["start"], 3)
        end = round(max(start + 0.12, clean_buf[-1]["end"]), 3)
        cues.append(
            {
                "id": f"cap-{len(cues) + 1}",
                "start": start,
                "end": end,
                "text": " ".join(w["word"] for w in clean_buf),
                "section_index": clean_buf[0]["section_index"],
                "words": [
                    {
                        "word": w["word"],
                        "start": w["start"],
                        "end": w["end"],
                        "energy": w.get("energy", 0.5),
                        "alignment_source": w.get("alignment_source", "anchor"),
                    }
                    for w in clean_buf
                ],
            }
        )

    for i, c in enumerate(cues):
        cw = c["words"]
        dur = c["end"] - c["start"]
        if len(cw) >= 3 and dur > 0 and (len(cw) / dur) > 6.5:
            needed_end = round(c["start"] + len(cw) / 6.35, 3)
            limit_end = cues[i + 1]["start"] if i + 1 < len(cues) else needed_end
            if needed_end <= limit_end and (needed_end - c["end"]) <= 0.15:
                c["end"] = needed_end
                cw[-1]["end"] = needed_end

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
        "--audio",
        default=None,
        help="Path to voiceover_clean.wav for audio-envelope onset snapping and gap rescue (auto-detected if omitted).",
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
            for raw_tok in sec["vo_text"].split():
                for tok in re.split(r"[—–]+", raw_tok):
                    if tok:
                        script_words.append({"word": tok, "section_index": sec["index"]})

        audio_path: Path | None = None
        if args.audio:
            audio_path = Path(args.audio).resolve()
        else:
            for cand in (episode_dir / "voiceover_clean.wav", episode_dir / "assets" / "voiceover_clean.wav"):
                if cand.exists():
                    audio_path = cand
                    break

        aligned = align_script_words(
            script_words,
            t_words,
            audio_dur or parsed["total_duration"],
            audio_path=audio_path,
        )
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
        print(f"Locked Cues:      {len(cues)} (4-6 words/cue, punctuation-free Devanagari)")
        print(f"Output:           {captions_out}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
