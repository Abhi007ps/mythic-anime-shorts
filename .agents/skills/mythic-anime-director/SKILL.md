---
name: mythic-anime-director
description: Channel rulebook for the 100% automated "Option 1: High-Contrast 2D Anime Action Cuts" YouTube Shorts studio. Use when producing, directing, or assembling any episode in episodes/.
---

# Mythic Anime Director — Option 1 Rulebook

> **BRAND LOCK & BESPOKE FILM BIBLE DIRECTION:**
> 1. **LOCKED (Brand Only):** Read `shared/templates/golden-style-lock.md` for our locked visual brand identity (Option 1 cel-shaded anime art prefix, bold ink outlines, 2-tone cel shading, Strict Full-Body Rule, Solo Character Center Lock & Satsuei Compositing Pass, local Devanagari font safety in `shared/fonts/` with `line-height: 1.35` and `padding-block: 10px`, persistent root-level `captions.html` at `bottom: 430px–510px`, top `(On-screen text:)` stamps omitted by default unless explicitly requested—or in `top: 240px–360px` / `top: 110px–170px` when requested, root-level audio, 120%+ overscale, and `-14 LUFS` mastering). Never alter those unless the user explicitly says `'unlock style'`.
> 2. **UNLOCKED (Bespoke Per Film):** Read `shared/templates/director-playbook.md` and invent a unique `episodes/<ep>/film_bible.json` for every episode defining a custom visual motif (e.g., animated ancient geopolitical map, glowing arrow flight-path connector, ink-splatter reveal, split-screen dual timeline, silhouette lighting drama), `act_costume_lock`, and script-motivated transitions. Never reuse the same structural rhythm or visual gimmick from the previous episode.
> 3. `shared/templates/scene-boilerplate.html` is **RETIRED** — never copy a fixed layout or template animation.

## 1. End-to-End Automation (Step 0 -> Step 7)
Always work hands-free from raw `voiceover` + `script.txt` inside this workspace in this exact order:

- **Step 0 — Parse Script & Clean Voiceover (`scripts/parse_script.py` + `scripts/clean_audio.py`):**
  - Run `.venv\Scripts\python.exe scripts/parse_script.py episodes/<ep>` to parse the structured `script.txt` (`Title`, `[start–end sec | Role]`, `(Visual:)`, `(On-screen text:)`, `VO:`, `Loop Check:`) into `episodes/<ep>/parsed_script.json`.
  - Read `parsed_script.json` to choose `--pace fast` (high-energy/battle Shorts, `0.16s` pauses) or `--pace story` (spiritual/dramatic Shorts, `0.25s` pauses).
  - Run `python scripts/clean_audio.py <raw_voiceover> --pace <fast|story> --loop` to produce `voiceover_clean.wav` (`-16 LUFS`, strict `<= 0.12s` combined loop seam when `--loop` is active, never overwrite the raw file). Pass `--no-denoise` if raw audio is already studio-clean, or `--no-loop` only if `Loop Check:` is absent and the user specifies `"no loop"`.
  - Wire **`voiceover_clean.wav`** into root `index.html` at `data-volume="1.0"`.
- **Step 1 — Transcribe, Align Captions & Pick Palette + BGM:**
  - Get **exact word-level timestamps** on **`voiceover_clean.wav`** (**NEVER** the raw file) using `npx hyperframes transcribe episodes/<ep>/voiceover_clean.wav --engine whisper -l hi -m small --timeout 900000` (do **not** redirect `> transcript.json` in PowerShell, as `hyperframes` writes `transcript.json` directly and shell redirection causes an `EPERM` lock; `-m small` gives far higher Hindi accuracy than `-m base`).
  - Run `.venv\Scripts\python.exe scripts/parse_script.py episodes/<ep> --align episodes/<ep>/transcript.json --audio episodes/<ep>/voiceover_clean.wav` to lock Whisper timestamps onto the EXACT Devanagari `VO:` words from `script.txt` using phonetic DP alignment, waveform gap rescue, and RMS onset snapping (`episodes/<ep>/captions_locked.json`).
  - Immediately run `.venv\Scripts\python.exe scripts/build_captions.py episodes/<ep> --mode karaoke` right after `parse_script.py --align` (and re-run it after `film_bible.json` palette selection if needed) to deterministically generate `episodes/<ep>/compositions/captions.html` — **never** hand-code `captions.html`.
  - Run `.venv\Scripts\python.exe scripts/verify_caption_sync.py episodes/<ep>` in Phase 1 and print the sync verdict and median onset latency (in `ms`) in the pre-build summary before asking for `"Go"`.
  - Select ONE primary palette from `shared/templates/palettes.json` and ONE BGM track from `shared/sfx/catalog.json`.
- **Step 2 — Invent `film_bible.json` & Present 3-Act Pre-Build Beat Plan (STOP & WAIT FOR `"Go"`):**
  - **Phase 1 (Pre-Build Recall — MANDATORY):** Always read `shared/memory/lessons_learned.json` and `shared/memory/episode_history.json` BEFORE drafting `film_bible.json` or writing any beat HTML so past mistakes are never repeated.
  - **Creative Novelty Gate:** Create `episodes/<ep>/film_bible.json` defining this film's unique `signature_motif`, `visual_invention` (a brand-new storytelling device never used in the last 5 episodes), `rhythm_signature` (custom pacing & camera energy curve tailored to this script's emotional beats), `opening_hook_type` (distinct from the previous 2 episodes), `climax_hero_prop` (distinct from the previous 3 episodes), `bespoke_transitions`, `act_costume_lock` (explicitly locking character wardrobe/props per act so Frame 0 matches Act 1 and never spoils later reveals or flips outfits), and `avoid_from_previous`. Never reuse the immediately preceding episode's `palette` or duplicate `signature_motif` / `climax_hero_prop` from the last 3 episodes.
  - **Autonomous Sub-Cutting:** Treat every `[start–end sec]` block as a creative directive, NOT a single static shot. Automatically break any block longer than `3.5s` into `2–4` dynamic sub-shots (`1.8s–3.2s` each), honoring and elevating `(Visual:)` notes. Top `(On-screen text:)` stamps are **omitted by default unless explicitly requested by the user**; when requested, place them in `top: 240px–360px` (or `top: 110px–170px` for split-panels/high-face close-ups) synced to `captions_locked.json` `trigger_time` (opening Hook stamp at `0.15s`, strictly `<= 0.30s`).
  - Check `shared/worlds/catalog.json`, `shared/characters/catalog.json` (with `shared/characters/bible.md`), and `shared/sfx/catalog.json` first.
  - Present the 3-Act beat plan (Selected Color Palette, `film_bible.json` motif & `act_costume_lock`, Act 1/2/3 breakdown, Cold Open Hook, Loop Bridge handoff, reused assets, missing SFX list, and the Anti-Repetition Table in Section 4) and wait for `"Go"`.
- **Step 3 — Sidechain BGM (+ Multi-Drop Beat-Drops) & Missing SFX (`scripts/duck_bgm.py` + `scripts/fetch_sfx.py`):**
  - Run `python scripts/duck_bgm.py --voice episodes/<ep>/voiceover_clean.wav --bgm shared/bgm/<track>.mp3 --out episodes/<ep>/assets/bgm_ducked.mp3 --loop [--drop-at <sec1> <sec2> ...]` (passing multiple `--drop-at` timestamps, e.g., a `0.55s` drop at the `15s` re-hook and before the climax proof line) and wire `assets/bgm_ducked.mp3` into root `index.html` at `data-volume="1.0"`.
  - For any missing SFX identified in Step 2, run `python scripts/fetch_sfx.py "<query>" <filename>.mp3 [--category <cat>]` to cache clean CC0 audio into `shared/sfx/` and `shared/sfx/catalog.json`.
- **Step 4 — Asset Reuse & Nano Banana 3 Manual Image Handoff (`episodes/<ep>/image_prompts.md`):**
  - **Built-in/internal image generation (`image-generator`) is DISABLED.** Never call internal image generation tools.
  - **ASSET-REUSE FIRST:** Check `shared/worlds/catalog.json` and `shared/characters/catalog.json` first and reuse all matching approved assets (respecting the **Max 2 Uses Rule** for `CHAR` cutouts).
  - **Strict Full-Body & Center-Lock Cutout Rules:** BAN full-body standing or kneeling `CHAR` cutouts pasted over complex ground, rooftop, altar, or battlefield `BG` images. Whenever a beat shows a full-body character interacting with ground or architecture, generate it as **ONE integrated 9:16 `BG` frame** in Nano Banana 3. Restrict `CHAR` cutouts strictly to **waist-up, chest-up, or close-up portraits** anchored cleanly to the bottom edge. **Solo Character Center Lock:** Every solo `CHAR` cutout MUST use zero-transform CSS horizontal centering (`left: 0; right: 0; margin: 0 auto;` with `object-position: 50% 100%` — never `left: 50%; transform: translateX(-50%)`, which conflicts with GSAP transforms). Ban off-center `Rule-of-Thirds Left / Right` placement for solo `CHAR` cutouts (reserve off-center framing strictly for integrated full-bleed `BG` illustrations or dual-character scenes).
  - **Recurring Character Variation & Act-Locked Continuity:** If a narrator/anchor character returns `3+` times, generate at least `2` distinct angles/expressions in `image_prompts.md` (or vary framing dramatically — never repeat the same centered medium cutout), and enforce `film_bible.json` `act_costume_lock` in every prompt so Frame 0 matches Act 1.
  - **Text-Free Maps, Scrolls & Banners:** Hardcode `"strictly zero text, no letters, no words, no Devanagari or Latin script, blank aged parchment surface"` into every Nano Banana 3 prompt for maps, scrolls, books, or banners.
  - For every remaining **NEW** image required by the beat plan, generate a structured prompt manifest saved to `episodes/<ep>/image_prompts.md` **AND** printed cleanly in chat. Each entry MUST specify:
    1. **Destination path** inside `episodes/<ep>/assets/raw/` (e.g., `episodes/ep09/assets/raw/beat01_eklavya_hook.png`).
    2. **Asset Role:** `BG` (9:16 `1080×1920` full-bleed background, no cutout needed) OR `CHAR` / `PROP` (waist-up/chest-up/close-up portrait or prop on solid `#FFFFFF` white background so `scripts/cutout.py` extracts crisp ink edges).
    3. **Ready-to-copy Nano Banana 3 Prompt:** Combining Mandatory Option 1 Cel-Shaded Anime Art Prefix + Episode Color Palette (`shared/templates/palettes.json`) + Character Bible & `act_costume_lock` traits + exact framing/pose instructions (plus Text-Free suffix for maps/scrolls/banners).
  - Create `episodes/<ep>/assets/raw/` automatically, then **PAUSE** and ask the user to drop the generated images into `episodes/<ep>/assets/raw/` and reply `"Images ready"`.
  - **Resume Protocol upon `"Images ready"`:**
    1. Verify every expected filename listed in `image_prompts.md` exists inside `episodes/<ep>/assets/raw/` (if any file is missing or slightly misnamed, list the exact missing files and wait).
    2. Copy all `BG` images cleanly into `episodes/<ep>/assets/`.
    3. Run `.venv\Scripts\python.exe scripts/cutout.py` on all `CHAR` and `PROP` images from `episodes/<ep>/assets/raw/` into transparent PNGs in `episodes/<ep>/assets/`, checking alpha edges for clean cutouts.
    4. Proceed directly into Step 5 (HyperFrames scene assembly).
- **Step 5 — Assemble HyperFrames Scenes:**
  - Copy `shared/vfx/vfx-kit.js`, `shared/vfx/living-motion-kit.js`, AND `shared/vfx/transitions-kit.js` into `episodes/<ep>/assets/vfx/`.
  - Build `episodes/<ep>/` using `shared/vfx/transitions-kit.js` (`TransitionsKit.*`, including `CROSS_DISSOLVE_CAMERA` for emotional/spiritual/dialogue cuts) for ALL beat boundaries, `shared/vfx/vfx-kit.js` (`IMPACT_FLASH`, `SPEEDLINES`), `shared/vfx/living-motion-kit.js` (`applySatsueiComposite` on every `CHAR+BG` beat, `applyParallaxCamera` for 3-plane 2.5D depth, `applyAnimeHitStop` for 2-frame climax impact freezes, `applyBreathing` with `mode: "cutout" | "panel" | "integrated-bg"`, `applyClothFlameRipple`, `applyEyeGlowOrBlink`, `applyDynamicLight`, `applyRackFocus`, `applyMotionBlur`, `applyWeatherParticles`), at least **1 Animated Hero Prop** in the climax act, a `0.35s` `LOOP_BRIDGE` at the end of the final beat (unless `"no loop"`), `python scripts/build_captions.py episodes/<ep> --mode karaoke` for persistent root-level `captions.html` in `index.html` (never hand-coded), and peak-aligned root `<audio>` SFX in `index.html` (with editorial J-cuts `0.12s–0.20s` before visual cuts where natural).
- **Step 6 — Self-Audit, Validate, Visual QC & 3-Critic Screening Panel:**
  - Run `.venv\Scripts\python.exe scripts/self_audit.py episodes/<ep>`, `npx hyperframes validate`, `npx hyperframes check`, `.venv\Scripts\python.exe scripts/qc_contact_sheet.py episodes/<ep>`, and `.venv\Scripts\python.exe scripts/qc_contact_sheet.py episodes/<ep> --transitions`.
  - Inspect BOTH `episodes/<ep>/qc_sheet.png` and `episodes/<ep>/qc_transitions.png`, run the **3-Critic Screening Panel + Director Tie-Breaker** (Section 9 & `shared/templates/director-playbook.md` Section 7), and execute any needed surgical fixes before opening preview.
- **Step 7 — Archive, Preview & Master (`scripts/master_video.py`):**
  - Append the completed episode's fingerprint (`episode`, `title`, `palette`, `signature_motif`, `opening_framing`, `opening_hook_type`, `climax_hero_prop`, `bgm`, `top_transitions`) into `shared/memory/episode_history.json`.
  - Archive any new high-quality reusable backgrounds, props, or character expressions into `shared/worlds/` or `shared/characters/` (updating their `catalog.json`).
  - Open HyperFrames Studio preview (`npx hyperframes preview --foreground`), render with `npx hyperframes render`, and run `python scripts/master_video.py <rendered.mp4>` as the final post-render step (`-14 LUFS` YouTube Shorts compliance).

**Never** ask the user for external AI video clips, and **never** invoke internal/built-in `image-generator` (always use the Nano Banana 3 manual handoff in Step 4).

## 2. Mandatory Art Prefix & Story Color Palette
Prepend this exact prefix to **EVERY** image generation prompt, followed immediately by the episode's selected `prompt_suffix` from `shared/templates/palettes.json` (`MONSOON_GOLD`, `KURUKSHETRA_CRIMSON`, `HIMALAYAN_SAFFRON`, `ROYAL_SANDSTONE`, or `FOREST_MYSTIC`):

> `High-contrast 2D Indian mythic anime frame inspired by Ramayana: The Legend of Prince Rama and modern battle anime. Thick clean black ink outlines, crisp 2-tone cel shading, dramatic indigo/obsidian shadows with glowing golden-amber rim lighting, expressive sharp anime eyes, vibrant flat color blocks. ZERO photorealism, ZERO painterly blending, ZERO 3D render look, ZERO airbrush shading.`

For characters (waist-up/chest-up/close-up portraits only) and isolated props destined for `scripts/cutout.py`, append: `Isolated figure on a pure solid #FFFFFF white background, zero drop shadow, zero background elements.` For maps, scrolls, books, or banners, append: `strictly zero text, no letters, no words, no Devanagari or Latin script, blank aged parchment surface.`

## 3. Character Consistency
Save locked character designs (turnarounds / canonical hero sheets) in `shared/characters/` and pass them as reference images whenever generating new poses for that character.

## 4. Strict Anti-Repetition & Creative Direction Rules
Before building any episode, direct it using `shared/templates/director-playbook.md`:

- **MOOD ANALYSIS PER SECTION:** Analyze `script.txt` and assign a **Mood Mode** (`Epic/Battle`, `Spiritual/Devotion`, `History/Mystery`, or `Emotional/Drama`) per section—allowing mood shifts across the Short. Match pacing, lighting, VFX, and camera feel to the section's mood (never force battle shakes or `SPEEDLINES` onto peaceful, devotional, or historical beats).
- **NO-REPEAT & CUTOUT CAP RULES:** Never use the same **Shot Framing**, **Camera Movement Direction**, **Layout Type**, or **Transition Type** on two consecutive beats. Cycle across the 6 Shot Framings (`Extreme Close-Up`, `Medium Character`, `Low-Angle Hero`, `High-Angle Wide / Map`, `Backlit Silhouette`, `Multi-Panel Comic Layout`) and the 8 Creative Transitions (`WHIP_TRANSITION`, `INK_SLASH_WIPE`, `ZOOM_THROUGH`, `MATCH_CUT`, `OBJECT_PASS_WIPE`, `LIGHT_AURA_BLOOM`, `MANDALA_IRIS_REVEAL`, `MANGA_SPLIT_PANELS`). **Max 2 Uses Rule:** No identical `CHAR` cutout asset may be used more than **2 times** in a single Short (excluding exact Frame 0 ↔ Final Frame loop bookends).
- **SCRIPT-MOTIVATED CREATIVITY:** Every 40–60s Short MUST include at least **3 custom script-motivated moments** (such as a `MATCH_CUT`, `OBJECT_PASS_WIPE`, `MANGA_SPLIT_PANELS` sequence, or animated historical map/scroll).
- **TWO-TRACK OVERLAPS & ANTI-BLANK RULES:** Place alternating scenes on `data-track-index="1"` and `data-track-index="2"` with **`0.25s–0.40s` overlaps**. Bridge overlaps with one of the 8 deterministic, seek-safe GSAP/SVG transitions—**never** plain opacity cross-fades or fades to black. Always:
  1. Set `#root { background: transparent; }` on every `beat*.html` (only root `index.html` has `#07060b`).
  2. Keep the outgoing beat full-frame underneath (never shrink outgoing `clipPath` to `0%`).
  3. Put both the `clipPath` reveal and the `#slash` / foreground wipe element inside the **incoming** beat with identical `0.30s` `power4.inOut` timing (`INK_SLASH_WIPE` / `OBJECT_PASS_WIPE`).
  4. Never rename `data-composition-id` on `vfx-embers` / `vfx-god-rays` / `vfx-rain` hosts on `index.html`.
- **TRANSITION SFX ADAPTATION & J-CUTS (100% Rule):** EVERY scene boundary MUST have a unique root-level `<audio>` element in `index.html` at `data-volume="0.55"`, peak-aligned to the exact cut frame (`npx hyperframes audio <file> --json`), **matching the sound to the transition type from `shared/sfx/`** (per `director-playbook.md`) instead of repeating the same whoosh every time. Use **editorial J-cuts** (starting incoming transition/ambience SFX `0.12s–0.20s` before the visual cut) where natural, and maintain **momentum continuity** across adjacent cuts (avoid reversing camera direction harshly across cuts).
- **SELF-AUDIT IN BEAT PLAN:** When showing the user the pre-build beat-by-beat table, you MUST declare:
  1. **Selected Color Palette:** One palette ID from `shared/templates/palettes.json`.
  2. **Act Breakdown:** `Act 1 — Hook (0s–5s)`, `Act 2 — Build & Tension (5s–35s)`, `Act 3 — Climax & Payoff (final 10–15s)`.
  3. **Cold Open Hook:** How Frame 0 (`0.0s`) starts mid-motion with zero fade-in, an opening SFX accent within `0.15s`, and immediate caption visibility.
  4. **Loop Bridge Handoff:** How the final `0.35s` of the last beat connects seamlessly back into `0.0s` of Beat 1 (unless `"no loop"` is specified).
  5. **Anti-Repetition Table:** Columns `[Beat | Time | Act | Mood | Framing | Layout | Camera Move | Transition | SFX]` confirming **zero back-to-back repeats** across Framing, Layout, Camera Move, and Transition (and at least 3 custom script-motivated moments for 40–60s Shorts) before waiting for the user's `"Go"`.

## 5. Script-Driven Action & Impact Beats
- **Peak-Aligned Impact Rule:** Always align `IMPACT_FLASH` and major hit SFX to the **loudest syllable/keyword timestamp from the transcription** rather than generic beat starts.
- On **Epic / Battle** impact beats, use a **1-frame 2-pose action snap** (`Pose A -> Pose B`) cut on an SFX hit (`impact-deep.mp3`, `sword-clash.mp3`, `war-drum.mp3`, `thunder-clap.mp3`, `earth-rumble.mp3`) paired with `IMPACT_FLASH` + `SPEEDLINES` from `shared/vfx/vfx-kit.js`.
- On **Spiritual / Devotion**, **History / Mystery**, and **Emotional / Drama** beats, use smooth continuous reveals, light blooms, subtle parallax shifts, map/scroll animations, or panel snaps appropriate to the mood, pairing ambient/stinger cues from `shared/sfx/catalog.json` (e.g., `temple-bell.mp3`, `singing-bowl.mp3`, `river-flowing.mp3`, `rain-sound.mp3`, `wind-howling.mp3`, `stone-slide.mp3`, `parchment-flip.mp3`, `reverse-cymbal.mp3`).
- Always consult `shared/sfx/catalog.json` when selecting from our SFX and BGM tracks (`bgm-emotional`, `bgm-heroic`, `bgm-mystery`, `bgm-mystical`, `bgm-om-chant`, `bgm-rebellion`).
- **Auto-Fetch Missing SFX:** During beat planning, always check `shared/sfx/catalog.json` first. If a scene needs a specific sound that isn't in our library yet (like an arrow zip, temple cymbal, or thunder crack), run `python scripts/fetch_sfx.py "<query>" <filename>.mp3 [--category <cat>]` to download a clean CC0 match from Freesound automatically and cache it in `shared/sfx/` (and `catalog.json`) for future episodes.

## 6. Continuous 2.5D Motion (120% Overscaled), Satsuei & Living Secondary Motion
- Overscale all moving scene layers (`120%–130%`) and animate continuously from `t = 0` to scene end across distinct depth planes (`BG`, `Prop`, `Hero`, `FG`). Never leave a frame static, maintain **momentum continuity** across adjacent cuts (avoid harsh camera direction reversals), and use `LivingMotionKit.applyParallaxCamera(tl, { bgEl, midEl, fgEl }, dur)` across `BG` + centered `CHAR` + subtle foreground atmospheric/silhouette plane whenever depth is needed. Use `LivingMotionKit.applyAnimeHitStop(tl, cameraEl, at)` for an authentic 2-frame (`0.066s`) anime impact freeze right before major climax/action snaps.
- **Mandatory Living Layers Rule (`shared/vfx/living-motion-kit.js`):** Every character shot MUST include `applyBreathing` (parenting any held/lifted prop inside the same wrapper when needed so zero-gap prop contact never breaks), and every beat MUST include at least one living environment layer (`applyDynamicLight`, `applyClothFlameRipple` on capes/flames/clouds/mist/foliage ONLY—never faces, or weather VFX). **Strict Background-Only Blur Rule:** Only apply blur (`applyRackFocus` / `applyLensBlur` on `bg` with `0px` blur on characters) when there is a `CHAR` cutout with a separate `BG` behind it; otherwise do **not** apply blur (`motionBlur: 0` on `WHIP_IN`, no `applyLensBlur` / `applyMotionBlur` on integrated-BG or prop beats).
- **Close-Up Polish Rule:** Use `applyEyeGlowOrBlink` on at least **2 close-up / extreme-close-up beats** per 40–60s Short (never on distant/wide figures where alignment could drift).

## 7. Cutout Center Lock, Satsuei Compositing, Prop Contact & Polish
- **Solo Character Center Lock & Nested Wrapper Contract:** Every solo `CHAR` cutout (waist-up, chest-up, or close-up) MUST use zero-transform horizontal centering (`left: 0; right: 0; margin: 0 auto;` with `object-position: 50% 100%` — never `left: 50%; transform: translateX(-50%)`). Reserve off-center framing strictly for integrated full-bleed `BG` illustrations or dual-character scenes. Always nest transforms cleanly so GSAP never overwrites `y` or `scale` on the same node: apply `applyParallaxCamera` to outer `#char-plane`, `applyBreathing` to inner `#char-breath`, and `TransitionsKit` / `applyAnimeHitStop` to `#camera`.
- **Mandatory Satsuei Composite & Grounding Pass (`applySatsueiComposite`):** On every `CHAR+BG` beat, ALWAYS call `LivingMotionKit.applySatsueiComposite(tl, containerEl, dur, opts)` to render a unified studio photography pass **ABOVE** both `BG` and `CHAR` together (palette-tinted `soft-light` ambient wash, gently breathing directional key-light gradient, and soft bottom contact-shadow falloff), paired with full steady-state cutout opacity (`1.0` when held; never `0.05–0.95` ghosting).
- **1 Animated Hero Prop Per Climax:** Require at least one dedicated moving/glowing SVG or prop element during the climax act (e.g., rotating golden divine chakra/halo, streaking glowing arrow wipe, or animated crimson ink map vector).
- Lock held/lifted props directly onto the character's exact pixel anchor (e.g., fingertip/hand coordinates inside the same parent group) with **zero gap**.
- **Multi-Panel Framing & Headroom:** Inside `Multi-Panel Comic Layout` boxes, always set `object-position: 50% 18%` (never default center-crop) and leave headroom so heads/crowns are never clipped by panel borders. **Never** place panels over a flat black void or use plain rectangular borders: always render a drifting, soft-blurred cosmic/environment backdrop + radial vignette + subtle sacred geometry behind the panels, and frame each panel with chamfered, double-bevel SVG manga outlines (`#000000` outer ink + palette-matched gold/cyan inner energy trim and corner notches), matching character posture to the script verb (e.g. seated vs. standing). **Never** put CSS `border` or `box-shadow` on the same element that has `clip-path: polygon(...)` (which clips away the outline); instead clip the inner `.panel-inner` wrapper and overlay an unclipped `<svg class="panel-frame-svg">` sibling.
- Apply global anime grading (`contrast(1.08) saturate(1.12)`) on the scene container + `shared/vfx/vfx-vignette-grain.html` overlay on root `index.html`.
- Layer depth-sandwiched weather overlays (`layer: "back"` behind character, `layer: "front"` in front of foreground/lens; `shared/vfx/vfx-rain.html`, `vfx-embers.html`, `vfx-god-rays.html` or `LivingMotionKit.applyWeatherParticles`) as needed.
- Put **all `<audio>` tags strictly on root `index.html`** (never inside sub-compositions):
  - Voiceover (`voiceover_clean.wav`): `data-volume="1.0"`
  - BGM (`assets/bgm_ducked.mp3`): `data-volume="1.0"` (sidechain ducking and fades are baked in by `scripts/duck_bgm.py`)
  - Hit / Ambience SFX: `data-volume` between `0.30` and `0.40`
  - Transition SFX: `data-volume="0.55"`

## 8. Anime Subtitles & Upper-Mid Impact Stamps
- **Local Devanagari Fonts (`shared/fonts/` -> `assets/fonts/`):** Copy `shared/fonts/NotoSansDevanagari-Variable.ttf` and `shared/fonts/Khand-Bold.ttf` into `episodes/<ep>/assets/fonts/` and load via `@font-face` (`"NotoDevanagari"` / `"KhandDevanagari"`).
- **Matra & Shirorekha Safety (MANDATORY):** Every Devanagari text container (captions AND `(On-screen text:)` stamps) MUST set `line-height: 1.35; padding-block: 10px;` so upper/lower matras and shirorekha strokes never clip.
- **Persistent Root-Level Caption Layer (`captions_locked.json`):** Mount ALL `captions_locked.json` lower-third Devanagari subtitles on a single persistent root-level overlay track (`compositions/captions.html`) in `index.html` **ABOVE** all scene tracks (never inside individual `beat*.html` sub-files) so captions never slide off-screen attached to whip-pans or wipes. Clean punctuation-free cues (`>= 4` words per cue, uniform `42px` scaling across the entire video, `--mode karaoke` flat highlight with zero `y`/`scale` bounce, crisp `3px` black stroke, and `#cap-scrim` background blur behind active captions) in `bottom: 430px–510px` on `1080×1920`, matching exact `script.txt` Devanagari spelling.
- **Impact Stamps (`(On-screen text:)`):** Omit top on-screen text stamps by default unless explicitly requested by the user.

## 9. Quality Gate, Self-Audit & Self-Repair Loop Rule
Before opening HyperFrames Studio preview or running `scripts/master_video.py`, always run:
```bash
.venv\Scripts\python.exe scripts/self_audit.py episodes/<ep>
npx hyperframes validate
npx hyperframes check
.venv\Scripts\python.exe scripts/qc_contact_sheet.py episodes/<ep>
.venv\Scripts\python.exe scripts/qc_contact_sheet.py episodes/<ep> --transitions
```
Then visually inspect BOTH `episodes/<ep>/qc_sheet.png` and `episodes/<ep>/qc_transitions.png` (using `read_file`) against all **5 QC Points**:
1. **Cutout Cleanliness & Grounding:** Zero white halos or jagged alpha borders, zero floating feet or mismatched ground perspective, zero character ghosting (`opacity 0.05–0.95`), and max 2 uses per `CHAR` cutout (excluding Frame 0 ↔ Final Loop).
2. **Prop & Eye-Glow Alignment:** Held props locked with zero gap; close-up eye glows/blinks centered on actual eyes; at least 1 animated hero prop in Climax.
3. **Caption & Stamp Safe Zones:** Persistent root-level `captions.html` in `bottom: 430px–510px`; top `(On-screen text:)` stamps are omitted by default unless explicitly requested by the user (when requested: `top: 240px–360px` standard or `top: 110px–170px` split-panel/high-face close-ups, Hook stamp at `0.15s–0.40s`); zero collision, zero clipped Hindi matras, and zero garbled AI text on maps/scrolls.
4. **Cold Open, Transitions & Loop Seam:** Frame 0 (`0.00s`) is active mid-motion with zero fade-in; transition micro-bursts show zero black flashes or pop-ins; final frame (`duration - 0.05s`) connects cleanly to Frame 0.
5. **Brand & Film Bible Lock:** Crisp black ink outlines, 2-tone cel shading, consistent episode palette, `act_costume_lock` continuity, and bespoke `film_bible.json` motif.

**3-Critic Screening Panel + Director Tie-Breaker (Post-QC Gate):**
Right after `self_audit.py`, `hyperframes check`, and `qc_contact_sheet.py --transitions` generate `qc_sheet.png` and `qc_transitions.png`, evaluate the assembled episode (`qc_sheet.png`, `qc_transitions.png`, `captions_locked.json`, `script.txt`, and scene/root code) using the 3 sharply defined critic scorecards (rubric in `shared/templates/director-playbook.md` Section 7) — **NO chatty roleplay or back-and-forth debate**:
- **Critic 1 — The Impatient Scroller (Retention & Pacing):** Scores Frame 0 hook immediacy, sub-cut rhythm (`1.8s–3.2s` target, flagging sluggish holds), `15s` re-hook impact, and Frame 0 ↔ Final Frame loop continuity.
- **Critic 2 — The Anime Art Director (Visual Craft & Typography):** Inspects `qc_sheet.png` and `qc_transitions.png` for floating feet or mismatched ground perspective on cutouts, off-center solo `CHAR` cutouts, missing `applySatsueiComposite` lighting integration, character ghosting / background bleed-through, repeated static cutout poses (`> 2` uses), garbled AI text baked into maps/scrolls, stamps overlapping faces/eyes (when top stamps are explicitly requested; omitted by default), cutout edge halos, prop/eye-glow alignment, transition overlap smoothness, palette lock, and Devanagari caption matra clearance.
- **Critic 3 — The Mythic Story Purist (Emotion & Cultural Accuracy):** Checks that visual mood, camera energy, and `(On-screen text:)` stamps match the emotional intent and cultural accuracy of `script.txt`.

Each critic outputs **ONLY**:
- `Score: X/10`
- `Strength: <1 concise line>`
- `Blockers: <max 2 exact beat/file references, or "None">`

**Approval & Surgical Auto-Fix Rule (STRICT 1-ROUND CAP):**
- **Approval:** If all 3 critics score **`>= 8/10`** with zero critical blockers, the Director approves immediately and opens HyperFrames Studio preview (`npx hyperframes preview --foreground`).
- **Surgical Auto-Fix (Max 1 Round):** If any critic scores **`< 8/10`**, the Director resolves conflicting notes, selects **up to 3 surgical fixes** (CSS framing/scale/crop, GSAP eases/timings, lighting/VFX overlays, caption/stamp positioning, or `duck_bgm.py`/SFX timing — **NEVER** deleting or requesting new Nano Banana 3 images), applies them, re-runs `self_audit.py` and `qc_contact_sheet.py`, prints the updated scorecard once, and open HyperFrames Studio preview.

## 10. Self-Learning Protocol (Pre-Build Recall & Root-Cause Promotion)
- **Phase 1 (Pre-Build Recall):** Always read `shared/memory/lessons_learned.json` and `shared/memory/episode_history.json` BEFORE drafting `film_bible.json` or writing any beat HTML so past mistakes are never repeated.
- **Phase 3/4 (Auto-Fix -> Root-Cause Promotion -> GitHub Sync):** Whenever `self_audit.py`, `hyperframes check`, visual QC (`qc_sheet.png` / `qc_transitions.png`), or the 3-Critic Panel uncovers a defect caused by an engine script, VFX helper, or missing prompt/audit rule:
  1. Fix the current episode's files immediately.
  2. Promote the permanent fix into the root engine (`shared/vfx/`, `scripts/self_audit.py`, `SKILL.md`, or `shared/templates/director-playbook.md`) so future episodes inherit it automatically.
  3. Add an automated check in `scripts/self_audit.py` if the bug is deterministically detectable.
  4. Run `python scripts/record_lesson.py --id <id> --category <cat> --symptom "..." --root-cause "..." --prevention-rule "..." --episode <ep> --engine-files <files...> --sync-github` to log the lesson into `shared/memory/lessons_learned.json`, verify `py_compile`, and commit + push the engine upgrade to GitHub `main`.
