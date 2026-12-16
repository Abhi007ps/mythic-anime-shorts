# Director Playbook — Bespoke Film Bible, Moods & Creative Transitions

> **Purpose:** Creative direction companion to `shared/templates/golden-style-lock.md`.
> `shared/templates/scene-boilerplate.html` is **RETIRED** — never copy a fixed layout or template animation across episodes.

---

## 0. LOCKED (Brand Only) vs. UNLOCKED (Bespoke Per Film)

- **LOCKED (Brand Only — `golden-style-lock.md`):**
  1. Option 1 cel-shaded anime art prefix + bold ink outlines + 2-tone cel shading.
  2. Local Devanagari font safety (`shared/fonts/` copied to `assets/fonts/`, `line-height: 1.35`, `padding-block: 10px` on all Devanagari containers).
  3. Safe zones: Lower-third `VO` subtitles (`bottom: 430px–510px`, root `captions.html` only); top `(On-screen text:)` impact stamps are **omitted by default unless explicitly requested by the user** (when requested: `top: 240px–360px` standard, `top: 110px–170px` upper letterbox margin during split-panels or high-face close-ups, Hook stamp at `0.15s` `<= 0.30s`).
  4. `-14 LUFS` mastering (`scripts/master_video.py`), root-only `<audio>`, `#root { background: transparent; }` on beats, `120%+` overscale.
- **UNLOCKED (Bespoke Per Film — `episodes/<ep>/film_bible.json`):**
  - Before building any scene in `episodes/<ep>/`, invent a unique **`episodes/<ep>/film_bible.json`** defining:
    - `episode`: episode ID
    - `palette`: selected palette ID from `shared/templates/palettes.json` (must NOT match the immediately preceding episode in `shared/memory/episode_history.json`)
    - `signature_motif`: a custom visual motif invented for THIS story (never duplicating the last 3 episodes)
    - `visual_invention`: a brand-new storytelling device never used in the last 5 episodes (e.g., rotating astrolabe timeline, burning parchment memory burn, split-soul mirror reflection, sacred yantra constellation map, eclipse shadow sweep)
    - `rhythm_signature`: custom pacing & camera energy curve tailored to this script's emotional beats
    - `opening_hook_type`: distinct from the previous 2 episodes
    - `climax_hero_prop`: distinct from the previous 3 episodes
    - `bespoke_transitions`: script-motivated transition mechanics tailored to this episode's story beats (executed via `TransitionsKit.*`)
    - `act_costume_lock`: explicit character wardrobe/props locked per act (`Act 1`, `Act 2`, `Act 3`) so Frame 0 matches Act 1 and never accidentally spoils a later reveal or flips outfits between beats
    - `avoid_from_previous`: explicit note of the previous episode's motif/rhythm so it is **never** reused back-to-back.
- **AUTONOMOUS SUB-CUTTING:**
  - Treat every `[start–end sec | Section Role]` script block in `parsed_script.json` as a **creative directive**, NOT a single static shot.
  - Automatically break any block longer than **`3.5s`** into **2–4 dynamic sub-shots (`1.8s–3.2s` each)** while honoring and elevating the `(Visual:)` director notes.
  - Top `(On-screen text:)` stamps are **omitted by default unless explicitly requested by the user**; when requested, place them as bold anime stamps (`top: 240px–360px` standard, or `top: 110px–170px` for split-panel / high-face close-ups; `line-height: 1.35`, `padding-block: 10px`) synced to `trigger_time` from `captions_locked.json` (opening Hook stamp at `0.15s`, strictly `<= 0.30s`).

---

## 1. Script-Driven Mood Modes (4 Modes)

Before building any episode, analyze `script.txt` section by section and assign one of the four Mood Modes below. A single Short **should shift moods** whenever the narration shifts tone.

| Mood Mode | Pacing & Beat Rhythm | Lighting & VFX | Camera Feel | Audio / BGM / SFX Feel |
| :--- | :--- | :--- | :--- | :--- |
| **1. Epic / Battle** | **Fast & percussive** (`2.0s–2.8s` beats). Sharp 1-frame 2-pose action snaps (`Pose A → Pose B`) on impact beats. | High-contrast rim lighting, `IMPACT_FLASH`, `SPEEDLINES`, `vfx-embers.html`, lightning/aura bursts. | Punchy `power4.out` zooms, micro-shake (`amp: 12–16px`) **only on real impacts**, aggressive whip/push-in curves. | `bgm-heroic.mp3` or `bgm-rebellion.mp3`; `war-drum.mp3`, `sword-clash.mp3`, `impact-deep.mp3`, `shankh-blow.mp3`, `thunder-clap.mp3`, `earth-rumble.mp3`, `horse-galloping.mp3`. |
| **2. Spiritual / Devotion** | **Breathing & reverent** (`2.8s–4.0s` beats). Smooth continuous reveals; **no** battle shakes or speedlines. | Warm golden-amber glow, `vfx-god-rays.html`, floating diyas/petals, soft aura halos, mandala geometry. | Gentle `power1.inOut` or `none` drift, slow crane-up or serene push-in (`1.00 → 1.05`). Zero camera shake. | `bgm-mystical.mp3`, `bgm-om-chant.mp3`, or `bgm-emotional.mp3`; `temple-bell.mp3`, `singing-bowl.mp3`, `shankh-blow.mp3`, `river-flowing.mp3`. |
| **3. History / Mystery** | **Deliberate & investigative** (`2.5s–3.5s` beats). Sequential reveals (map routes, scrolls, artifacts, multi-panel clues). | Moody indigo/obsidian shadows, parchment/ink textures, spotlight vignettes, subtle dust motes. | Controlled lateral pan across maps/scrolls, slow top-down tilt, crisp rack-focus scale shifts. **No** speedlines or battle shakes. | `bgm-mystery.mp3` or `bgm-rebellion.mp3`; `parchment-flip.mp3`, `stone-slide.mp3`, `riser-tension.mp3`, `ink-brush.mp3`, `fire-crackle.mp3`, `wind-howling.mp3`. |
| **4. Emotional / Drama** | **Expressive & intimate** (`2.6s–3.8s` beats). Hold on character emotion (eyes, hands, posture) with subtle beat-synced emphasis. | Warm-vs-cool contrast, rain (`vfx-rain.html`) or backlit rim silhouettes, soft bloom on key realizations. | Intimate slow push-in toward eyes/hands, subtle handheld-like drift (smooth sine-free `power1.out` arcs, **no** harsh jitter). | `bgm-emotional.mp3`; `singing-bowl.mp3`, `temple-bell.mp3`, `rain-sound.mp3`, `wind-howling.mp3`, `whoosh-soft.mp3`, `reverse-cymbal.mp3`, `riser-tension.mp3`. |

> **Golden Rule:** Never force `IMPACT_FLASH`, `SPEEDLINES`, or camera shake onto peaceful, spiritual, or historical beats. Earn every impact from the script.

---

## 2. The 8 Creative Transitions (`shared/vfx/transitions-kit.js`, `0.25s–0.40s` Track Overlaps)

Copy `shared/vfx/transitions-kit.js` into every episode's `assets/vfx/` and call `TransitionsKit.*` for ALL beat boundaries so seam math and wiper/slash timing stay pixel-locked:
- **Deterministic & seek-safe:** Pure GSAP + SVG (`paused: true`, finite duration, `immediateRender: false`, no `Math.random()`, no `repeat: -1`).
- **Two-track overlapping & anti-blank rules:** Alternating scenes on `data-track-index="1"` and `data-track-index="2"` with **`0.25s–0.40s` overlap** (`z-index` ordered). **Every `beat*.html` MUST use `#root { background: transparent; }`**. Never shrink an outgoing beat's `clipPath` to `0%` or fade its `opacity` to `0` while the incoming beat (higher `z-index`) is revealing; keep the outgoing beat full-frame underneath. Never scale root containers below `1.0`.
- **Root-SFX paired & Editorial J-Cuts:** Every scene boundary has a unique root-level `<audio>` tag in `index.html` at `data-volume="0.55"`, peak-aligned to the exact swap frame (`npx hyperframes audio <file> --json`), using **editorial J-cuts** (starting incoming transition/ambience SFX `0.12s–0.20s` before the visual cut where natural) and maintaining **momentum continuity** across adjacent cuts (avoid reversing camera direction harshly across cuts).

| # | Transition ID | Visual Mechanic | Paired Root SFX (`data-volume="0.55"`) | Best Moods |
| :--- | :--- | :--- | :--- | :--- |
| 1 | **`WHIP_TRANSITION`** | Fast directional whip pan (`1080px` + `12px` overlap cushion, `expo.in/out`) across the `0.30s` overlap. | `whoosh-whip.mp3` | Epic / Battle |
| 2 | **`INK_SLASH_WIPE`** | Diagonal/curved cel-ink brush slash (`#09080c` core + `#f5b82e` gold edge, `power4.inOut`) slicing across to reveal the incoming scene at midpoint. | `whoosh-soft.mp3` or `ink-brush.mp3` | Epic / Battle, History / Mystery |
| 3 | **`ZOOM_THROUGH`** | Outgoing scene accelerates (`1.0 → 2.15`, `power3.in`) while incoming enters overscaled (`1.26 → 1.0`, `expo.out`) with smooth opacity blend (`0 → 1` over 45% dur) + radial light flare. | `whoosh-whip.mp3` | Epic / Battle, History / Mystery |
| 4 | **`MATCH_CUT`** | Aligns a matching geometric anchor (`1.14 → 1.0`, `power3.inOut`) with clean opacity cross-blend (`0 → 1` over 40% dur) and optical micro-blur bridge. | `whoosh-soft.mp3` or `singing-bowl.mp3` | Spiritual / Devotion, Emotional / Drama, History / Mystery |
| 5 | **`OBJECT_PASS_WIPE`** | A foreground element (temple pillar, sword slash, fluttering cape, storm cloud, or chariot wheel) sweeps `0 → 100%` across the frame (`0.30s–0.38s`) to wipe cleanly into the incoming scene behind it. | `whoosh-whip.mp3`, `sword-clash.mp3`, or `stone-slide.mp3` | Epic / Battle, History / Mystery |
| 6 | **`LIGHT_AURA_BLOOM`** | Expanding golden divine glow, lightning arc, or diya flare blooms from a focal point to fill the frame (`0.18s`), then recedes (`0.20s`) revealing the incoming scene. | `temple-bell.mp3`, `riser-tension.mp3`, or `reverse-cymbal.mp3` | Spiritual / Devotion, Emotional / Drama |
| 7 | **`MANDALA_IRIS_REVEAL`** | Rotating circular sacred-geometry SVG `clipPath` / mask expanding from center (or contracting inward) over `0.35s–0.40s` with subtle gold ring stroke. | `singing-bowl.mp3` or `whoosh-soft.mp3` | Spiritual / Devotion, History / Mystery |
| 8 | **`MANGA_SPLIT_PANELS`** | 2–3 angled dynamic comic panels snap in sequentially (`back.out(1.2)`) while the scene backdrop (`gradeEl`) fades in smoothly over `0.16s`. | `impact-deep.mp3` or `parchment-flip.mp3` | Epic / Battle, History / Mystery, Emotional / Drama |
| 9 | **`CROSS_DISSOLVE_CAMERA`** | Film-editor momentum dissolve: smooth `0.32s` `power2.inOut` opacity ramp paired with matching directional camera carry-through. | `whoosh-soft.mp3` or `singing-bowl.mp3` | Emotional / Drama, Spiritual / Devotion, Dialogue |

---

## 3. The 6 Shot Framings (Cycle — Never Repeat Back-to-Back)

Cycle across these 6 distinct shot framings so the Short feels like a directed anime film rather than a slideshow of centered portraits:

1. **`Extreme Close-Up` (ECU):** Tight crop on eyes, clenched fist, mudra/hands, trembling diya, or key prop (`scale` / detail focus, strong rim light).
2. **`Medium Character` (MCU/MS):** Waist-up or chest-up character. If using a **solo `CHAR` cutout**, it MUST use zero-transform horizontal centering (`left: 0; right: 0; margin: 0 auto;`); reserve off-center rule-of-thirds placement strictly for **integrated full-bleed `BG` illustrations** or **dual-character scenes**.
3. **`Low-Angle Hero` (LA):** Camera looking up (`y` offset lower, towering silhouette/hero against dramatic sky, temple, or storm clouds).
4. **`High-Angle Wide / Map` (HA):** Elevated wide vista, battlefield overview, temple courtyard, or **animated historical map / scroll** with route/marker reveals.
5. **`Backlit Silhouette` (SIL):** Strong rim-lit dark silhouette against glowing sun, fire, lightning, or divine aura — high contrast, minimal interior detail.
6. **`Multi-Panel Comic Layout` (PANEL):** 2–3 angled or stacked manga/anime panels on one canvas showing simultaneous reactions, cause-and-effect, or rapid sequence.

### Cutout Center Lock, Satsuei Grounding & Repetition Cap
- **Strict Full-Body Rule:** **BAN** full-body standing or kneeling `CHAR` cutouts pasted over complex ground, rooftop, altar, or battlefield `BG` images. Any beat showing a full-body character interacting with ground or architecture MUST be generated as **ONE integrated 9:16 `BG` frame** in Nano Banana 3 (animated with camera push/tilt, dust, embers, rack focus, and lighting overlays). Restrict `CHAR` cutouts strictly to **waist-up, chest-up, or close-up portraits** anchored cleanly to the bottom edge.
- **Solo Character Center Lock & Nested Wrapper Contract (MANDATORY):** Every solo `CHAR` cutout (waist-up, chest-up, or close-up) MUST use zero-transform CSS horizontal centering (`left: 0; right: 0; margin: 0 auto;` with `object-position: 50% 100%` — never `left: 50%; transform: translateX(-50%)`, which conflicts with GSAP transforms). **Ban** off-center `Rule-of-Thirds Left / Right` placement for solo `CHAR` cutouts (reserve off-center framing strictly for integrated full-bleed `BG` illustrations or dual-character scenes). Use a nested wrapper contract so GSAP never overwrites `y` or `scale` on the same node: apply `applyParallaxCamera` to outer `#char-plane`, `applyBreathing` to inner `#char-breath`, and `TransitionsKit` / `applyAnimeHitStop` to `#camera`.
- **Mandatory Satsuei Composite & Grounding Pass (`applySatsueiComposite`):** On every `CHAR+BG` beat, ALWAYS call `LivingMotionKit.applySatsueiComposite(tl, containerEl, duration, opts)` to render a unified studio photography pass **ABOVE** both `BG` and `CHAR` together (palette-tinted `soft-light` ambient wash, gently breathing directional key-light gradient, and soft bottom contact-shadow falloff), paired with full steady-state cutout opacity (`1.0` when held).
- **Max 2 Uses Rule:** No identical `CHAR` cutout asset may be used more than **2 times** in a single Short (excluding exact Frame 0 ↔ Final Frame loop bookends).
- **Recurring Character Variation:** If a narrator or anchor character returns `3+` times (e.g., 3 lessons), either generate at least **2 distinct angles/expressions** in `image_prompts.md` OR vary framing dramatically (e.g., tight eye-level macro vs. shadowed side crop) — never repeat the same centered medium cutout.

---

## 4. Layout & Camera Move Variety Reference

To satisfy the **No-Repeat Rule**, vary both **Layout** and **Camera Move** alongside Framing and Transition on every consecutive beat (maintaining **momentum continuity** across adjacent cuts so camera direction never reverses harshly):

- **Layout Types:** `Centered Monumental` (required for solo `CHAR` cutouts), `Rule-of-Thirds Left` (integrated `BG` / dual-char only), `Rule-of-Thirds Right` (integrated `BG` / dual-char only), `Diagonal Split`, `Multi-Panel Grid`, `Foreground Frame-Within-Frame`, `Full-Bleed Map/Scroll`.
- **Camera Moves:** `Push-In`, `Pull-Back`, `Pan Left`, `Pan Right`, `Tilt Up (Crane)`, `Tilt Down`, `Diagonal Drift`, `Panel Snap`.

---

## 5. Living Secondary Motion & Satsuei Rules (`shared/vfx/living-motion-kit.js`)

All living secondary motion MUST be deterministic and seek-safe (finite durations derived from scene length, Mulberry32 PRNG — **never** `Math.random()` or `repeat: -1`).

- **Mandatory Satsuei & Living Layers Rule:** Every `CHAR+BG` beat MUST include `applySatsueiComposite(tl, containerEl, duration, opts)`. Every character shot MUST include `applyBreathing(el, duration, mood)` (parenting any held or lifted prop inside the same wrapper when needed so zero-gap prop contact never breaks), and every beat MUST include at least one living environment layer (`applyDynamicLight`, `applyClothFlameRipple`, `applyRackFocus`, or depth-sandwiched weather VFX).
- **3-Plane 2.5D Parallax (`applyParallaxCamera(tl, { bgEl, midEl, fgEl }, duration, opts)`):** Use across `BG` (`0.35x`) + centered `CHAR` (`1.0x`) + optional blurred foreground atmospheric/silhouette plane (`1.8x`) whenever depth is needed.
- **Anime Hit-Stop (`applyAnimeHitStop(tl, cameraEl, at, opts)`):** Use an authentic 2-frame (`0.066s`) impact freeze + micro punch-in right before major climax/action snaps.
- **Strict Ripple & Timeline Scope:** `applyClothFlameRipple(tl, el, duration, intensity, opts)` takes numeric `intensity` (`0..1`) as its 4th positional argument and MUST only be applied to capes, flags, flames, water, clouds, mist, foliage, or aura layers — **never** to character faces. Likewise, `applyWeatherParticles(tl, container, duration, type, opts)` takes string `type` (`"embers" | "ash" | "rain"`) as its 4th positional argument; prefer root-level `vfx-embers.html` / `vfx-rain.html` overlays over per-beat `applyWeatherParticles` on scenes with `clipPath` transitions so negative `startAt - offset` tweens never shift GSAP timeline seeks.
- **Close-Up Polish Rule:** Use `applyEyeGlowOrBlink` (`mode="flare"` or `mode="blink"`) on at least **2 close-up / extreme-close-up beats** per 40–60s Short (never on distant/wide figures where alignment could drift).
- **Rack Focus (`applyRackFocus(tl, bgEl, fgEl, startTime, duration, opts)`):** Use during dramatic camera pushes to smoothly pull CSS `blur()` (`0px ↔ 3.5px`) between background and foreground layers (deterministic GSAP only, zero `Math.random()`).
- **Depth-Sandwiched Weather Particles (`layer: "back" | "front"`):** Render small, sharp, slower embers/ash/rain behind the character layer (`layer: "back"`) AND larger, subtly blurred, faster particles passing in front of the foreground/lens (`layer: "front"`).

---

## 6. Viral Retention Architecture & Story Color Palettes

- **Story Color Palettes (`shared/templates/palettes.json`):** Every episode MUST select **ONE** primary palette (`MONSOON_GOLD`, `KURUKSHETRA_CRIMSON`, `HIMALAYAN_SAFFRON`, `ROYAL_SANDSTONE`, or `FOREST_MYSTIC`) based on the story and inject its `prompt_suffix` immediately after the Mandatory Art Prefix in every image prompt.
- **ZERO-DELAY COLD OPEN:** Frame 0 (`0.0s`) MUST start mid-motion with **zero fade-in from black**, an immediate high-contrast visual hook, an opening SFX accent within `0.15s`, and the first caption word visible right away.
- **3-ACT ENERGY CURVE (40–60s Shorts):**
  - **Act 1 — Hook (`0s–5s`):** High energy, `1.8s–2.2s` beats, immediate hook visual/action snap.
  - **Act 2 — Build & Tension (`5s–35s`):** Controlled `2.6s–3.5s` beats mixing framings, split-panels, maps, silhouettes, and story moods so intensity breathes.
  - **Act 3 — Climax & Payoff (final `10–15s`):** Tighten back to `2.0s–2.5s` beats with peak 2-pose action snap, `IMPACT_FLASH`, `SPEEDLINES`, **at least 1 Animated Hero Prop** (e.g., rotating golden divine chakra/halo, streaking glowing arrow wipe, or animated crimson ink map vector), and BGM swell (`scripts/duck_bgm.py --drop-at` supports multiple timestamps, e.g., a `0.55s` drop at the `15s` re-hook AND a `0.35s–0.55s` tension pause right before the climax proof line).
- **SEAMLESS INFINITE LOOP (`LOOP_BRIDGE`):** Unless the user specifies `"no loop"`, design the final `0.35s` of the last beat to launch a directional motion/transition (whip, zoom-in, or aura bloom) + tail transition whoosh that visually matches how Frame 0 of Beat 1 enters (and pass `--loop` to `scripts/clean_audio.py` and `scripts/duck_bgm.py`).

---

## 7. Post-QC 3-Critic Screening Panel & Director Tie-Breaker Rubric

Runs immediately after `scripts/self_audit.py`, `npx hyperframes validate`, `npx hyperframes check`, and `scripts/qc_contact_sheet.py --transitions` generate `qc_sheet.png` and `qc_transitions.png`. Evaluates `qc_sheet.png`, `qc_transitions.png`, `captions_locked.json`, `script.txt`, and scene/root code with **zero chatty roleplay or back-and-forth debate**.

| Critic | Focus | What They Score |
| :--- | :--- | :--- |
| **1. The Impatient Scroller** | Retention & Pacing | Frame 0 cold-open immediacy, autonomous sub-cut rhythm (`1.8s–3.2s` target; flags sluggish holds), `15s` re-hook impact, and Frame 0 ↔ Final Frame loop continuity. |
| **2. The Anime Art Director** | Visual Craft & Typography | Inspects `qc_sheet.png` and `qc_transitions.png` for: floating feet or mismatched ground perspective on cutouts; off-center solo `CHAR` cutouts; missing `applySatsueiComposite` lighting integration; character ghosting / background bleed-through; repeated static cutout poses (`> 2` uses); garbled AI text baked into maps/scrolls; stamps overlapping faces/eyes (top `(On-screen text:)` stamps are omitted by default unless explicitly requested by the user); cutout alpha edge halos, prop/eye-glow alignment, transition overlap smoothness, `palettes.json` lock, and Devanagari caption (`bottom: 430px–510px`) matra clearance. |
| **3. The Mythic Story Purist** | Emotion & Cultural Accuracy | Visual mood mode, camera energy, and `(On-screen text:)` stamps matching the emotional intent and cultural/mythological accuracy of `script.txt`. |

### Strict Scorecard Output Format
Each critic outputs **ONLY**:
```text
Critic N — <Name>
Score: X/10
Strength: <1 concise line>
Blockers: <max 2 exact beat/file references, or "None">
```

### Director Tie-Breaker & Surgical Auto-Fix Rule (Strict 1-Round Cap)
1. **Immediate Approval:** If all 3 critics score **`>= 8/10`** with zero critical blockers, approve immediately and launch `npx hyperframes preview --foreground`.
2. **1-Round Surgical Auto-Fix:** If any critic scores **`< 8/10`**, the Director resolves conflicting notes and selects **up to 3 surgical fixes** from:
   - CSS framing, scale, or `object-position` crop
   - GSAP eases or sub-cut timings
   - Lighting, rim glow, or VFX overlays
   - Caption or `(On-screen text:)` stamp positioning/padding
   - `scripts/duck_bgm.py` (`--drop-at`) or SFX timing
   - **NEVER** delete or request new Nano Banana 3 images during this pass.
3. Re-run `scripts/self_audit.py` and `scripts/qc_contact_sheet.py`, print the updated scorecard **once**, and open HyperFrames Studio preview.
