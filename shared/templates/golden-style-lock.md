# Golden Style Lock — Option 1: Visual Brand Identity

> **Approved Baseline:** `episodes/ep01/` (Govardhan Parvat Short)
> **Status:** LOCKED — Do not alter these visual brand identity rules unless the user explicitly says `"unlock style"`.
> **Creative Direction:** Shot framings, mood-driven pacing, lighting/VFX intensity, camera feel, and transitions are **NOT** locked here. Always consult `shared/templates/director-playbook.md` for episode- and beat-specific direction.

---

## 1. Mandatory Cel-Shaded Anime Art Prefix
Prepend this exact prefix to **EVERY** image generation prompt:

> `High-contrast 2D Indian mythic anime frame inspired by Ramayana: The Legend of Prince Rama and modern battle anime. Thick clean black ink outlines, crisp 2-tone cel shading, dramatic indigo/obsidian shadows with glowing golden-amber rim lighting, expressive sharp anime eyes, vibrant flat color blocks. ZERO photorealism, ZERO painterly blending, ZERO 3D render look, ZERO airbrush shading.`

For characters and isolated props destined for `scripts/cutout.py`, append:
> `Isolated figure on a pure solid #FFFFFF white background, zero drop shadow, zero background elements.`

- **Strict Full-Body Rule:** **BAN** full-body standing or kneeling `CHAR` cutouts pasted over complex ground, rooftop, altar, or battlefield `BG` images. Whenever a beat shows a full-body character interacting with the ground or architecture, generate it as **ONE integrated 9:16 `BG` frame** in Nano Banana 3 (animated with camera push/tilt, dust, embers, rack focus, and lighting overlays). Restrict `CHAR` cutouts strictly to **waist-up, chest-up, or close-up portraits** anchored cleanly to the bottom/side frame edge.
- **Text-Free Maps, Scrolls & Banners:** Hardcode `"strictly zero text, no letters, no words, no Devanagari or Latin script, blank aged parchment surface"` into every Nano Banana 3 prompt for maps, scrolls, books, or banners so AI gibberish never appears behind HyperFrames overlays.

---

## 2. Canvas & Track Architecture (`index.html`)
- **Resolution:** `1080 × 1920` (9:16 vertical)
- **Root Background:** `#07060b` (strictly on root `index.html` ONLY — every `compositions/beat*.html` MUST use `#root { background: transparent; }` so incoming `clipPath`/`opacity` transitions never paint an opaque black box over the outgoing beat).
- **Alternating Scene Tracks:** `data-track-index="1"` and `data-track-index="2"` with **`0.25s–0.40s` overlaps** (`z-index: 10, 20, 30, 40...`).
- **Persistent Root-Level Caption Layer & Global Overlays:** Never nest sub-compositions inside beat compositions (`beat*.html`). Mount ALL `captions_locked.json` lower-third Devanagari subtitles on a single persistent root-level overlay track (`captions.html` at `data-track-index="4"`, `data-track-kind="captions"`, `z-index: 230` — strictly **ABOVE** all scene tracks) in root `index.html`, and **never** inside individual scene sub-files (`beat*.html`), so captions never slide off-screen attached to whip-pans or wipes. Mount global overlays (`vfx-vignette-grain.html` at `data-track-index="9"`, `z-index: 220`; weather layers like `vfx-rain.html`, `vfx-god-rays.html`, `vfx-embers.html` at `data-track-index="3"`) directly on root `index.html`. **CRITICAL:** Keep each overlay's `data-composition-id` identical to the internal `data-composition-id` inside `assets/vfx/vfx-*.html` (e.g., `vfx-embers`, `vfx-god-rays`) and mount each VFX file at most once on `index.html` — renaming it (e.g., `vfx-embers-penance`) causes an opaque black overlay bug.

---

## 3. Global CSS Color Grading, Vignette, Center Lock & Satsuei Composite
- **Scene Grade Wrapper (`#grade` / `#scene-grade`):**
  ```css
  filter: contrast(1.08) saturate(1.12);
  ```
- **Film Grain & Vignette:** `assets/vfx/vfx-vignette-grain.html` mounted on root `index.html` at `z-index: 220` (above scene tracks, below `captions.html`) for the full duration.
- **Solo Character Center Lock:** Every solo `CHAR` cutout (waist-up, chest-up, or close-up) MUST use zero-transform horizontal centering (`left: 0; right: 0; margin: 0 auto;` with `object-position: 50% 100%` — never `left: 50%; transform: translateX(-50%)`, which conflicts with GSAP transforms).
- **Mandatory Satsuei Composite & Grounding Pass (`applySatsueiComposite`):** Whenever a `CHAR` cutout is placed over a `BG`:
  1. Call `LivingMotionKit.applySatsueiComposite(tl, containerEl, duration, opts)` **ABOVE** both `BG` and `CHAR` together (palette-tinted `soft-light` ambient wash, gently breathing directional key-light gradient, and soft bottom contact-shadow falloff).
  2. Use nested wrappers (`#char-plane` for `applyParallaxCamera`, `#char-breath` for `applyBreathing`, `#camera` for `TransitionsKit` / `applyAnimeHitStop`).
  3. Maintain full steady-state opacity (`1.0` when held; never `0.05–0.95` semi-transparent ghosting).

---

## 4. Captions (`compositions/captions.html`) & Devanagari Text Safety
- **Local Devanagari Fonts (`shared/fonts/` -> `assets/fonts/`):** Bundle and copy `shared/fonts/NotoSansDevanagari-Variable.ttf` and/or `shared/fonts/Khand-Bold.ttf` into `episodes/<ep>/assets/fonts/` so Chromium never falls back to system fonts or clips Hindi matras. Declare via `@font-face`:
  ```css
  @font-face {
    font-family: "NotoDevanagari";
    src: url("assets/fonts/NotoSansDevanagari-Variable.ttf") format("truetype");
    font-weight: 700 900;
    font-style: normal;
  }
  @font-face {
    font-family: "KhandDevanagari";
    src: url("assets/fonts/Khand-Bold.ttf") format("truetype");
    font-weight: 700;
    font-style: normal;
  }
  ```
  `font-family: "NotoDevanagari", "KhandDevanagari", "Archivo Black", sans-serif;`
- **Devanagari Matra & Shirorekha Clipping Protection (MANDATORY):** ALL Devanagari text containers (lower-third captions AND upper-mid impact stamps) MUST include:
  ```css
  line-height: 1.35;
  padding-block: 10px;
  ```
  so upper/lower matras (`ि`, `ी`, `ु`, `ू`, `े`, `ै`, `ो`, `ौ`, `ं`, `ँ`) and shirorekha strokes never clip.
- **Weight & Size:** `font-weight: 800`, uniform `font-size: 42px` across the entire video, `line-height: 1.38`, `padding-block: 12px`, `letter-spacing: 0.01em`, `white-space: normal; text-wrap: balance;` (clean punctuation-free `>= 4` words/cue Hindi speech phrases — never split Hindi conjunct characters or matras across `<span>` boundaries).
- **Cinema Fill, Stroke & Scrim (Auto-Generated via `scripts/build_captions.py --mode karaoke`):**
  - Never hand-code `captions.html`: always run `python scripts/build_captions.py episodes/<ep> --mode karaoke` right after `parse_script.py --align`.
  - Base text: warm cinema ivory `#fffdf5` (never harsh pure `#ffffff`)
  - Stroke: `-webkit-text-stroke: 3px #09080c; paint-order: stroke fill;`
  - Shadow: `text-shadow: 0 4px 12px rgba(0, 0, 0, 0.85), 0 0 24px rgba(0, 0, 0, 0.55);`
  - Soft edgeless radial ink scrim + backdrop blur (`#cap-scrim`) behind the lower-third band fading smoothly with active speech.
  - 3-state spoken-flow karaoke (`.cap-word` strictly on whitespace boundaries, seek-safe GSAP `set` + `fromTo` with zero `tl.call()`): upcoming (`opacity: 0.58`, `#fffdf5`) -> active (episode palette `rim_light` + subtle warm glow, `opacity: 1.0`, zero `y`/`scale` bounce) -> spoken (`#fffdf5`, `opacity: 0.94`).
- **Safe-Zone Placement (Zero Collision):**
  - **Lower-Third VO Subtitles:** `position: absolute; left: 60px; width: 960px; bottom: 430px–510px; text-align: center;` (default `bottom: 495px;`). Attributes: `data-layout-allow-caption-zone data-layout-allow-safe-zone`. Mounted **only** in root `compositions/captions.html` (never inside `beat*.html`).
  - **Upper-Mid Impact Stamps (`(On-screen text:)`):** Omitted by default unless explicitly requested by the user. When requested: `position: absolute; left: 70px; width: 940px; top: 240px–360px; text-align: center;` (or `top: 110px–170px` for split-panel/high-face close-ups), triggered at `0.15s` (`<= 0.30s`), and MUST NEVER enter the lower-third subtitle zone (`bottom: 430px–510px`).
- **Cue Animation (Word-Locked via `scripts/parse_script.py --align` + `scripts/build_captions.py`):**
  - Phrase entrance/exit: `0.11s` upward float-in (`y: 10 -> 0`, `opacity: 0 -> 1`, `power2.out`) and `0.08s` clean fade-out (`y: 0 -> -4`, `opacity: 1 -> 0`, `power2.in`) with `immediateRender: false` and `tl.to({}, { duration: totalDuration }, 0)`.

---

## 5. 120% Overscaled Continuous-Motion Rule
- **Overscale:** Overscale all moving scene layers (`120%–130%` width/height, or `scale: 1.2+` with negative offsets such as `left: -10%` to `-15%`, `top: -10%` to `-15%`) so camera pans, drifts, tilts, and zooms never expose blank canvas edges.
- **Continuous Motion:** Every beat must animate continuously from `t = 0` to scene end across distinct depth planes (e.g., BG, Prop, Hero, FG) — **never leave a frame static**.
- **Deterministic & Seek-Safe:** Use finite GSAP timelines (`paused: true`), deterministic PRNG (`mulberry32`), and `immediateRender: false` (plus `tl.set(..., { opacity: 0 }, 0)` on hit-triggered overlays). Never use `Math.random()` or `repeat: -1`.
- *(Specific camera direction, easing curve, parallax speed, and layout vary per beat according to `shared/templates/director-playbook.md`.)*

---

## 6. Root-Level Audio Contract (Root `index.html` Only)
Put **all `<audio>` tags strictly on root `index.html`** (never inside `compositions/*.html`):
- **Voiceover (`voiceover_clean.wav`):** Generated via `scripts/clean_audio.py` (polished & normalized to `-16 LUFS`), wired at `data-volume="1.0"`, `data-fade-out="0.15"`.
- **BGM (`assets/bgm_ducked.mp3`):** Generated via `scripts/duck_bgm.py` (sidechain-ducked against `voiceover_clean.wav` with `0.4s` fade-in and `0.8s` fade-out baked in), wired at `data-volume="1.0"`.
- **Hit / Ambience SFX (`shared/sfx/*.mp3`):** `data-volume` between `0.30` and `0.40` (e.g., `0.38` for `impact-deep.mp3`, `0.34` for `ink-brush.mp3` / `shankh-blow.mp3`, `0.32` for `temple-bell.mp3`).
- **Peak-Aligned Impact Rule:** Align `IMPACT_FLASH` and major hit SFX to the **loudest syllable/keyword timestamp from the transcription** rather than generic beat starts.
- **100% Transition SFX Rule (`data-volume="0.55"`):** EVERY scene boundary MUST have a unique root-level `<audio>` element in `index.html` at `data-volume="0.55"`, peak-aligned to the exact swap frame (`npx hyperframes audio <file> --json`), with `data-fade-in="0.06"` / `data-fade-out="0.18–0.30"` on trimmed clips so transitions never chop abruptly, and the sound matched to the transition type from `shared/sfx/` (per `shared/templates/director-playbook.md`).
- **Post-Render Mastering (`scripts/master_video.py`):** After `npx hyperframes render`, always run `python scripts/master_video.py <rendered.mp4>` to produce `<rendered>_mastered.mp4` (`-c:v copy`, two-pass `loudnorm` `I=-14:TP=-1.0:LRA=9` + `alimiter=limit=0.95`).
