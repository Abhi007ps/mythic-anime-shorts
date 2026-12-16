/**
 * Option 1: High-Contrast 2D Anime Action Cuts — Living Secondary Motion Kit
 * Strictly deterministic, seek-safe GSAP/SVG helpers using finite durations
 * and Mulberry32 PRNG. Never uses Math.random() or repeat: -1.
 */
(function (global) {
  "use strict";

  var SVG_NS = "http://www.w3.org/2000/svg";
  var instanceCounter = 0;

  function mulberry32(seed) {
    var a = seed >>> 0;
    return function () {
      a |= 0;
      a = (a + 0x6d2b79f5) | 0;
      var t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  function isTimeline(obj) {
    return Boolean(obj && typeof obj.to === "function" && typeof obj.fromTo === "function");
  }

  function resolveArgs(args, expectedNonTlCount) {
    if (isTimeline(args[0])) {
      return {
        tl: args[0],
        rest: Array.prototype.slice.call(args, 1),
      };
    }
    var opts = args[expectedNonTlCount] || {};
    return {
      tl: opts.tl || null,
      rest: Array.prototype.slice.call(args, 0),
    };
  }

  function ensureTimeline(tl) {
    if (isTimeline(tl)) return tl;
    if (global.gsap && typeof global.gsap.timeline === "function") {
      return global.gsap.timeline({ paused: true });
    }
    throw new Error("LivingMotionKit: GSAP timeline is required.");
  }

  /**
   * 1. applyBreathing(el, duration, mood, opts) [or (tl, el, duration, mood, opts)]
   * Sets transformOrigin and animates rhythmic scaleY with inverse scaleX,
   * micro y-shift, and subtle organic micro-rotation over finite cycles.
   * Modes:
   * - "cutout" (default): waist-up/close-up cutouts (+10% intensity: ampScaleY 0.0165, ampScaleX 0.0055, ampY -2.2, ampRot 0.22deg)
   * - "panel": multi-panel character boxes with transformOrigin "50% 85%"
   * - "integrated-bg": subtle grounded character-scene breathing (ampScaleY 0.011, ampScaleX 0.0033, ampY -1.65)
   *   safe inside 126%+ overscaled full-body character BGs so edges never expose.
   * Pace adapts to mood: "battle" (1.6s), "drama" (2.4s), "spiritual" (3.2s).
   */
  function applyBreathing() {
    var resolved = resolveArgs(arguments, 3);
    var tl = ensureTimeline(resolved.tl);
    var el = resolved.rest[0];
    var duration = Number(resolved.rest[1]) || 2.4;
    var mood = (resolved.rest[2] || "drama").toLowerCase();
    var rawOpts = resolved.rest[3] || {};
    var mode = String(rawOpts.mode || "cutout").toLowerCase();

    var modeDefaults =
      mode === "integrated-bg"
        ? {
            transformOrigin: "50% 90%",
            ampScaleY: 0.011,
            ampScaleX: 0.0033,
            ampY: -1.65,
            ampRot: 0,
          }
        : mode === "panel"
        ? {
            transformOrigin: "50% 85%",
            ampScaleY: 0.0165,
            ampScaleX: 0.0055,
            ampY: -2.2,
            ampRot: 0,
          }
        : {
            transformOrigin: "50% 100%",
            ampScaleY: 0.0165,
            ampScaleX: 0.0055,
            ampY: -2.2,
            ampRot: 0.22,
          };

    var opts = Object.assign({ startAt: 0 }, modeDefaults, rawOpts);

    if (!el || duration <= 0) return tl;

    var cycleMap = {
      battle: 1.6,
      heroic: 1.6,
      drama: 2.4,
      emotional: 2.4,
      mystery: 2.4,
      spiritual: 3.2,
      devotion: 3.2,
    };
    var cycleDur = cycleMap[mood] || 2.4;
    var halfCycle = cycleDur / 2;

    if (global.gsap) {
      global.gsap.set(el, { transformOrigin: opts.transformOrigin });
    }
    var initVars = { transformOrigin: opts.transformOrigin, scaleX: 1, scaleY: 1, y: 0 };
    if (opts.ampRot) {
      initVars.rotation = 0;
    }
    tl.set(el, initVars, opts.startAt);

    var elapsed = 0;
    var inhale = true;
    var rotSign = 1;
    while (elapsed < duration - 0.01) {
      var step = Math.min(halfCycle, duration - elapsed);
      var tAt = opts.startAt + elapsed;
      if (inhale) {
        var inVars = {
          scaleY: 1 + opts.ampScaleY,
          scaleX: 1 - opts.ampScaleX,
          y: opts.ampY,
          duration: step,
          ease: "sine.inOut",
        };
        if (opts.ampRot) {
          inVars.rotation = Number((opts.ampRot * rotSign).toFixed(3));
        }
        tl.to(el, inVars, tAt);
      } else {
        var outVars = {
          scaleY: 1,
          scaleX: 1,
          y: 0,
          duration: step,
          ease: "sine.inOut",
        };
        if (opts.ampRot) {
          outVars.rotation = 0;
          rotSign *= -1;
        }
        tl.to(el, outVars, tAt);
      }
      elapsed += step;
      inhale = !inhale;
    }

    return tl;
  }

  /**
   * 2. applyClothFlameRipple(el, duration, intensity, opts) [or (tl, el, duration, intensity, opts)]
   * Deterministic SVG <feTurbulence> + <feDisplacementMap> filter whose baseFrequency
   * shifts smoothly via GSAP over `duration` with low displacement scale (4-9px)
   * so black ink outlines stay crisp.
   * STRICT RULE: Apply ONLY to capes, flags, flames, water, clouds, mist, foliage,
   * or aura layers — NEVER to character faces.
   */
  function applyClothFlameRipple() {
    var resolved = resolveArgs(arguments, 3);
    var tl = ensureTimeline(resolved.tl);
    var el = resolved.rest[0];
    var duration = Number(resolved.rest[1]) || 2.5;
    var intensity = resolved.rest[2] == null ? 0.5 : Number(resolved.rest[2]);
    var opts = Object.assign({ startAt: 0, seed: 311, cycles: 2 }, resolved.rest[3] || {});

    if (!el || duration <= 0) return tl;

    var clamped = Math.max(0, Math.min(1, intensity));
    var scalePx = (4 + clamped * 5).toFixed(2); // 4px - 9px

    instanceCounter += 1;
    var filterId = "lmk-ripple-" + instanceCounter;

    var svg = document.createElementNS(SVG_NS, "svg");
    svg.setAttribute("width", "0");
    svg.setAttribute("height", "0");
    svg.style.cssText = "position:absolute;width:0;height:0;overflow:hidden;pointer-events:none;";

    var defs = document.createElementNS(SVG_NS, "defs");
    var filter = document.createElementNS(SVG_NS, "filter");
    filter.setAttribute("id", filterId);
    filter.setAttribute("x", "-8%");
    filter.setAttribute("y", "-8%");
    filter.setAttribute("width", "116%");
    filter.setAttribute("height", "116%");

    var turb = document.createElementNS(SVG_NS, "feTurbulence");
    turb.setAttribute("type", "fractalNoise");
    turb.setAttribute("baseFrequency", "0.012 0.026");
    turb.setAttribute("numOctaves", "2");
    turb.setAttribute("seed", String(opts.seed));
    turb.setAttribute("result", "noise");

    var disp = document.createElementNS(SVG_NS, "feDisplacementMap");
    disp.setAttribute("in", "SourceGraphic");
    disp.setAttribute("in2", "noise");
    disp.setAttribute("scale", scalePx);
    disp.setAttribute("xChannelSelector", "R");
    disp.setAttribute("yChannelSelector", "G");

    filter.appendChild(turb);
    filter.appendChild(disp);
    defs.appendChild(filter);
    svg.appendChild(defs);

    var parent = el.parentNode || document.body;
    parent.appendChild(svg);
    el.style.filter = (el.style.filter ? el.style.filter + " " : "") + "url(#" + filterId + ")";

    var state = { phase: 0 };
    tl.fromTo(
      state,
      { phase: 0 },
      {
        phase: 1,
        duration: duration,
        ease: "none",
        onUpdate: function () {
          var angle = state.phase * Math.PI * 2 * opts.cycles;
          var bfX = 0.011 + 0.004 * Math.sin(angle);
          var bfY = 0.025 + 0.007 * Math.cos(angle);
          turb.setAttribute("baseFrequency", bfX.toFixed(4) + " " + bfY.toFixed(4));
        },
      },
      opts.startAt
    );

    return tl;
  }

  /**
   * 3. applyEyeGlowOrBlink(container, timestamp, mode, opts) [or (tl, container, timestamp, mode, opts)]
   * For close-up / extreme-close-up shots only.
   * - mode="flare": brief additive glowing eye glint + 4-point anime star sparkle
   *   timed to `timestamp`.
   * - mode="blink": clean 0.14s shut-and-open cel-shaded eyelid blink.
   */
  function applyEyeGlowOrBlink() {
    var resolved = resolveArgs(arguments, 3);
    var tl = ensureTimeline(resolved.tl);
    var container = resolved.rest[0];
    var timestamp = Number(resolved.rest[1]) || 0.5;
    var rawMode = resolved.rest[2];
    var rawOpts = resolved.rest[3];
    if (rawMode && typeof rawMode === "object") {
      rawOpts = rawMode;
      rawMode = rawMode.mode || "flare";
    }
    var mode = String(rawMode || "flare").toLowerCase();
    var opts = Object.assign(
      {
        x: 540,
        y: 620,
        eyeGap: 140,
        color: "#ffd24a",
        coreColor: "#ffffff",
        scale: 1.0,
        lidColor: "#14101d",
        lidWidth: 96,
        lidHeight: 48,
      },
      rawOpts || {}
    );

    if (!container) return tl;

    var layer = document.createElement("div");
    layer.style.cssText = "position:absolute;inset:0;pointer-events:none;z-index:45;";

    if (mode === "blink") {
      var leftEye = document.createElement("div");
      var rightEye = document.createElement("div");
      var w = opts.lidWidth;
      var h = opts.lidHeight;
      var halfGap = opts.eyeGap / 2;

      [leftEye, rightEye].forEach(function (lid, idx) {
        var cx = idx === 0 ? opts.x - halfGap : opts.x + halfGap;
        lid.style.cssText =
          "position:absolute;left:" +
          (cx - w / 2) +
          "px;top:" +
          (opts.y - h / 2) +
          "px;width:" +
          w +
          "px;height:" +
          h +
          "px;background:" +
          opts.lidColor +
          ";border-bottom:4px solid #000000;border-radius:4px 4px 42% 42%;transform-origin:50% 0%;opacity:0;pointer-events:none;";
        layer.appendChild(lid);
      });

      container.appendChild(layer);
      tl.set([leftEye, rightEye], { scaleY: 0.05, opacity: 0 }, 0);
      tl.set([leftEye, rightEye], { opacity: 0.96 }, timestamp);
      tl.to([leftEye, rightEye], { scaleY: 1, duration: 0.06, ease: "power3.in" }, timestamp);
      tl.to([leftEye, rightEye], { scaleY: 0.05, duration: 0.06, ease: "power2.out" }, timestamp + 0.08);
      tl.set([leftEye, rightEye], { opacity: 0 }, timestamp + 0.14);
      return tl;
    }

    // mode === "flare"
    var flareWrap = document.createElement("div");
    var size = Math.round(240 * opts.scale);
    flareWrap.style.cssText =
      "position:absolute;left:" +
      (opts.x - size / 2) +
      "px;top:" +
      (opts.y - size / 2) +
      "px;width:" +
      size +
      "px;height:" +
      size +
      "px;mix-blend-mode:screen;opacity:0;transform-origin:50% 50%;pointer-events:none;";

    var glow = document.createElement("div");
    glow.style.cssText =
      "position:absolute;inset:0;border-radius:50%;background:radial-gradient(circle, " +
      opts.coreColor +
      " 0%, " +
      opts.color +
      " 36%, rgba(255,210,74,0) 72%);";

    var starSvg = document.createElementNS(SVG_NS, "svg");
    starSvg.setAttribute("viewBox", "0 0 100 100");
    starSvg.style.cssText = "position:absolute;inset:0;width:100%;height:100%;";
    var star = document.createElementNS(SVG_NS, "path");
    star.setAttribute("d", "M50 2 L56 44 L98 50 L56 56 L50 98 L44 56 L2 50 L44 44 Z");
    star.setAttribute("fill", opts.coreColor);
    starSvg.appendChild(star);

    flareWrap.appendChild(glow);
    flareWrap.appendChild(starSvg);
    layer.appendChild(flareWrap);
    container.appendChild(layer);

    tl.set(flareWrap, { opacity: 0, scale: 0.35, rotation: -12 }, 0);
    tl.fromTo(
      flareWrap,
      { opacity: 0, scale: 0.35, rotation: -12 },
      { opacity: 1, scale: 1.15, rotation: 8, duration: 0.045, ease: "power4.out", immediateRender: false },
      timestamp
    ).to(
      flareWrap,
      { opacity: 0, scale: 0.65, rotation: 24, duration: 0.24, ease: "power2.out" },
      timestamp + 0.045
    );

    return tl;
  }

  /**
   * 4. applyDynamicLight(container, duration, preset, opts) [or (tl, container, duration, preset, opts)]
   * Deterministic light overlay supporting:
   * - "firelight": warm amber torch/diya flicker (opacity 0.08-0.22)
   * - "storm-flash": cold electric-blue edge bounce synced to thunder beats
   * - "divine-shimmer": soft golden aura pulse + travelling diagonal metallic sheen
   */
  function applyDynamicLight() {
    var resolved = resolveArgs(arguments, 3);
    var tl = ensureTimeline(resolved.tl);
    var container = resolved.rest[0];
    var duration = Number(resolved.rest[1]) || 2.5;
    var rawPreset = String(resolved.rest[2] || "divine-shimmer").toLowerCase().trim();
    var presetAlias = {
      storm: "storm-flash",
      divine: "divine-shimmer",
      fire: "firelight",
    };
    var preset = presetAlias[rawPreset] || rawPreset;
    var opts = Object.assign({ startAt: 0, seed: 409, peaks: null }, resolved.rest[3] || {});

    if (!container || duration <= 0) return tl;

    var rand = mulberry32(opts.seed);
    var overlay = document.createElement("div");
    overlay.style.cssText = "position:absolute;inset:0;pointer-events:none;z-index:35;overflow:hidden;";

    if (preset === "firelight") {
      overlay.style.background =
        "radial-gradient(circle at 50% 68%, rgba(255, 178, 64, 0.95) 0%, rgba(255, 112, 24, 0.55) 45%, rgba(255, 80, 0, 0) 78%)";
      overlay.style.mixBlendMode = "screen";
      overlay.style.opacity = "0";
      container.appendChild(overlay);

      tl.set(overlay, { opacity: 0.1 }, opts.startAt);
      var steps = Math.max(6, Math.round(duration / 0.16));
      var stepDur = duration / steps;
      for (var i = 0; i < steps; i++) {
        var op = 0.08 + rand() * 0.14; // 0.08 - 0.22
        tl.to(overlay, { opacity: Number(op.toFixed(3)), duration: stepDur, ease: "sine.inOut" }, opts.startAt + i * stepDur);
      }
      return tl;
    }

    if (preset === "storm-flash") {
      overlay.style.background =
        "radial-gradient(ellipse at 50% 42%, rgba(120, 200, 255, 0) 35%, rgba(110, 195, 255, 0.55) 82%, rgba(215, 242, 255, 0.85) 100%)";
      overlay.style.mixBlendMode = "screen";
      overlay.style.opacity = "0";
      container.appendChild(overlay);

      var peaks = Array.isArray(opts.peaks) && opts.peaks.length ? opts.peaks : [opts.startAt + duration * 0.3, opts.startAt + duration * 0.65];
      tl.set(overlay, { opacity: 0 }, 0);
      peaks.forEach(function (pk) {
        tl.fromTo(
          overlay,
          { opacity: 0 },
          { opacity: 0.72, duration: 0.04, ease: "none", immediateRender: false },
          pk
        ).to(
          overlay,
          { opacity: 0, duration: 0.18, ease: "power2.out" },
          pk + 0.04
        );
      });
      return tl;
    }

    // preset === "divine-shimmer"
    var aura = document.createElement("div");
    aura.style.cssText =
      "position:absolute;inset:0;background:radial-gradient(circle at 50% 38%, rgba(255, 224, 120, 0.85) 0%, rgba(255, 196, 56, 0.35) 42%, rgba(255, 196, 56, 0) 76%);mix-blend-mode:screen;opacity:0;";
    overlay.appendChild(aura);

    var sheen = document.createElement("div");
    sheen.style.cssText =
      "position:absolute;top:-20%;left:-60%;width:45%;height:140%;background:linear-gradient(110deg, rgba(255,255,255,0) 0%, rgba(255,244,195,0.42) 50%, rgba(255,255,255,0) 100%);transform:skewX(-18deg);mix-blend-mode:screen;opacity:0;";
    overlay.appendChild(sheen);
    container.appendChild(overlay);

    var pulseHalf = Math.min(1.2, duration / 2);
    tl.set(aura, { opacity: 0.1 }, opts.startAt);
    tl.to(aura, { opacity: 0.24, duration: pulseHalf, ease: "sine.inOut" }, opts.startAt)
      .to(aura, { opacity: 0.12, duration: Math.max(0.1, duration - pulseHalf), ease: "sine.inOut" }, opts.startAt + pulseHalf);

    var sweepDur = Math.min(1.3, duration * 0.65);
    var sweepAt = opts.startAt + Math.max(0, (duration - sweepDur) * 0.25);
    tl.set(sheen, { x: 0, opacity: 0 }, 0);
    tl.fromTo(
      sheen,
      { x: 0, opacity: 0 },
      { x: 1850, opacity: 0.85, duration: sweepDur, ease: "power2.inOut", immediateRender: false },
      sweepAt
    ).to(
      sheen,
      { opacity: 0, duration: 0.18, ease: "power2.out" },
      sweepAt + sweepDur
    );

    return tl;
  }

  function setOpticalFilter(el, blurPx, brightnessVal) {
    if (!el) return;
    var val = Math.max(0, Number(blurPx) || 0);
    var br = brightnessVal == null ? 1 : Number(brightnessVal);
    var cur = (el.style.filter || "")
      .replace(/blur\([^)]*\)/gi, "")
      .replace(/brightness\([^)]*\)/gi, "")
      .trim();
    var parts = [];
    if (cur) parts.push(cur);
    if (val >= 0.02) {
      parts.push("blur(" + val.toFixed(2) + "px)");
    }
    if (Math.abs(br - 1) >= 0.003) {
      parts.push("brightness(" + br.toFixed(3) + ")");
    }
    el.style.filter = parts.join(" ");
  }

  /**
   * 5. applyRackFocus(tl, bgEl, fgEl, startTime, duration, opts) [or (bgEl, fgEl, startTime, duration, opts)]
   * Cinema-grade optical rack focus supporting BOTH API styles:
   * - Shorthand: { maxBlur: 4.5, direction: "bg-to-fg" | "fg-to-bg", ease: "power2.inOut" }
   * - Explicit:  { bgFromBlur, bgToBlur, fgFromBlur, fgToBlur, bgScalePull, lensGlow, ease }
   * Pairs smooth blur() (0-4.5px BG, 0-1.8px FG) with subtle optical focus-breathing
   * (scale pull +-0.018 on defocused layer) and depth brightness separation (0.94 when defocused).
   * Seek-safe: initialized deterministically at t=0 via gsap.set + proxy tween (never onComplete).
   */
  function applyRackFocus() {
    var resolved = resolveArgs(arguments, 4);
    var tl = ensureTimeline(resolved.tl);
    var bgEl = resolved.rest[0];
    var fgEl = resolved.rest[1];
    var startTime = Number(resolved.rest[2]) || 0;
    var duration = Number(resolved.rest[3]) || 1.2;
    var rawOpts = resolved.rest[4] || {};
    var opts = Object.assign(
      {
        maxBlur: 4.2,
        direction: "bg-to-fg",
        bgScalePull: 0.018,
        lensGlow: false,
        ease: "power2.inOut",
      },
      rawOpts
    );

    if ((!bgEl && !fgEl) || duration <= 0) return tl;

    var fgToBg = String(opts.direction || "bg-to-fg").toLowerCase() === "fg-to-bg";
    var maxBg = Math.min(4.5, Math.max(0, Number(opts.maxBlur) || 4.2));
    var maxFg = 0;

    var fromBg = opts.bgFromBlur != null ? Math.min(4.5, Math.max(0, Number(opts.bgFromBlur))) : fgToBg ? maxBg : 0;
    var toBg = opts.bgToBlur != null ? Math.min(4.5, Math.max(0, Number(opts.bgToBlur))) : fgToBg ? 0 : maxBg;
    var fromFg = opts.fgFromBlur != null ? Math.min(1.8, Math.max(0, Number(opts.fgFromBlur))) : 0;
    var toFg = opts.fgToBlur != null ? Math.min(1.8, Math.max(0, Number(opts.fgToBlur))) : 0;

    var pullAmp = Number(opts.bgScalePull) || 0.018;
    var animateFg = fromFg > 0 || toFg > 0;
    var state = { bgBlur: fromBg, fgBlur: fromFg };

    function syncOptical() {
      if (bgEl) {
        var bgRatio = maxBg > 0 ? Math.min(1, state.bgBlur / 4.5) : 0;
        var bgBr = 1 - 0.06 * bgRatio; // 1.0 -> 0.94 when defocused
        setOpticalFilter(bgEl, state.bgBlur, bgBr);
        bgEl.style.scale = (1 + pullAmp * bgRatio).toFixed(4);
      }
      if (fgEl && animateFg) {
        var fgRatio = Math.min(1, state.fgBlur / 1.8);
        var fgBr = 1 - 0.04 * fgRatio;
        setOpticalFilter(fgEl, state.fgBlur, fgBr);
        fgEl.style.scale = (1 + pullAmp * 0.5 * fgRatio).toFixed(4);
      }
    }

    // Immediate deterministic t=0 initialization (seek-safe, no onComplete dependency)
    syncOptical();
    if (global.gsap) {
      global.gsap.set(state, { bgBlur: fromBg, fgBlur: fromFg });
    }
    tl.to(
      state,
      {
        bgBlur: fromBg,
        fgBlur: fromFg,
        duration: 0.001,
        ease: "none",
        onUpdate: syncOptical,
        immediateRender: false,
      },
      0
    );
    tl.fromTo(
      state,
      { bgBlur: fromBg, fgBlur: fromFg },
      {
        bgBlur: toBg,
        fgBlur: toFg,
        duration: duration,
        ease: opts.ease,
        immediateRender: false,
        onUpdate: syncOptical,
      },
      startTime
    );

    if (opts.lensGlow && bgEl && bgEl.parentNode) {
      var glow = document.createElement("div");
      glow.style.cssText =
        "position:absolute;inset:0;pointer-events:none;z-index:34;mix-blend-mode:screen;opacity:0;" +
        "background:radial-gradient(circle at 50% 45%, rgba(255,220,140,0.22) 0%, rgba(255,190,90,0) 68%);";
      bgEl.parentNode.appendChild(glow);
      tl.set(glow, { opacity: 0 }, 0)
        .to(glow, { opacity: 0.65, duration: duration * 0.5, ease: "sine.inOut", immediateRender: false }, startTime)
        .to(glow, { opacity: 0, duration: duration * 0.5, ease: "sine.out", immediateRender: false }, startTime + duration * 0.5);
    }

    return tl;
  }

  /**
   * 5b. applyLensBlur(tl, el, startTime, duration, opts) [or (el, startTime, duration, opts)]
   * Single-layer cinematic lens blur pull with optical focus-breathing and depth brightness.
   */
  function applyLensBlur() {
    var resolved = resolveArgs(arguments, 3);
    var tl = ensureTimeline(resolved.tl);
    var el = resolved.rest[0];
    var startTime = Number(resolved.rest[1]) || 0;
    var duration = Number(resolved.rest[2]) || 0.8;
    var opts = Object.assign(
      { fromBlur: 0, toBlur: 3.6, scalePull: 0.016, ease: "power2.inOut" },
      resolved.rest[3] || {}
    );
    if (!el || duration <= 0) return tl;

    var fromB = Math.min(4.5, Math.max(0, Number(opts.fromBlur) || 0));
    var toB = Math.min(4.5, Math.max(0, Number(opts.toBlur) || 0));
    var state = { blur: fromB };

    function sync() {
      var ratio = Math.min(1, state.blur / 4.5);
      setOpticalFilter(el, state.blur, 1 - 0.06 * ratio);
      el.style.scale = (1 + opts.scalePull * ratio).toFixed(4);
    }

    sync();
    tl.to(state, { blur: fromB, duration: 0.001, ease: "none", onUpdate: sync, immediateRender: false }, 0);
    tl.fromTo(
      state,
      { blur: fromB },
      { blur: toB, duration: duration, ease: opts.ease, immediateRender: false, onUpdate: sync },
      startTime
    );
    return tl;
  }

  /**
   * 5c. applyMotionBlur(tl, el, startTime, duration, opts)
   * Directional SVG <feGaussianBlur stdDeviation="peak 0"> helper for fast whip/dash motion.
   * opts: { axis: "x" | "y", peak: 18, ease: "power2.out" }
   */
  function applyMotionBlur() {
    var resolved = resolveArgs(arguments, 3);
    var tl = ensureTimeline(resolved.tl);
    var el = resolved.rest[0];
    var startTime = Number(resolved.rest[1]) || 0;
    var duration = Number(resolved.rest[2]) || 0.3;
    var opts = Object.assign({ axis: "x", peak: 18, ease: "power2.out" }, resolved.rest[3] || {});
    if (!el || duration <= 0) return tl;

    instanceCounter += 1;
    var filterId = "lmk-mblur-" + instanceCounter;
    var svg = document.createElementNS(SVG_NS, "svg");
    svg.setAttribute("width", "0");
    svg.setAttribute("height", "0");
    svg.style.cssText = "position:absolute;width:0;height:0;overflow:hidden;pointer-events:none;";

    var defs = document.createElementNS(SVG_NS, "defs");
    var filter = document.createElementNS(SVG_NS, "filter");
    filter.setAttribute("id", filterId);
    filter.setAttribute("x", "-15%");
    filter.setAttribute("y", "-15%");
    filter.setAttribute("width", "130%");
    filter.setAttribute("height", "130%");

    var gblur = document.createElementNS(SVG_NS, "feGaussianBlur");
    gblur.setAttribute("in", "SourceGraphic");
    gblur.setAttribute("stdDeviation", "0 0");
    filter.appendChild(gblur);
    defs.appendChild(filter);
    svg.appendChild(defs);

    var parent = el.parentNode || document.body;
    parent.appendChild(svg);
    el.style.filter = (el.style.filter ? el.style.filter + " " : "") + "url(#" + filterId + ")";

    var isY = String(opts.axis || "x").toLowerCase() === "y";
    var peak = Math.max(0, Number(opts.peak) || 18);
    var state = { val: 0 };
    function syncBlur() {
      var v = Math.max(0, state.val).toFixed(2);
      gblur.setAttribute("stdDeviation", isY ? "0 " + v : v + " 0");
    }

    syncBlur();
    tl.to(state, { val: 0, duration: 0.001, ease: "none", onUpdate: syncBlur, immediateRender: false }, 0);
    tl.fromTo(
      state,
      { val: 0 },
      { val: peak, duration: duration * 0.4, ease: "power2.in", onUpdate: syncBlur, immediateRender: false },
      startTime
    ).to(
      state,
      { val: 0, duration: duration * 0.6, ease: opts.ease, onUpdate: syncBlur, immediateRender: false },
      startTime + duration * 0.4
    );
    return tl;
  }

  /**
   * 6. applyWeatherParticles(container, duration, type, opts) [or (tl, container, duration, type, opts)]
   * Depth-sandwiched deterministic weather particles ("embers" | "ash" | "rain")
   * supporting opts.layer = "back" | "front":
   * - "back": small, sharp, slower particles behind the character layer.
   * - "front": larger, subtly blurred, faster particles passing in front of the foreground/lens.
   */
  function applyWeatherParticles() {
    var resolved = resolveArgs(arguments, 3);
    var tl = ensureTimeline(resolved.tl);
    var container = resolved.rest[0];
    var duration = Number(resolved.rest[1]) || 2.5;
    var type = String(resolved.rest[2] || "embers").toLowerCase();
    var rawOpts = resolved.rest[3] || {};
    var isFront = String(rawOpts.layer || "back").toLowerCase() === "front";
    var opts = Object.assign(
      {
        layer: isFront ? "front" : "back",
        count: isFront ? 14 : 28,
        seed: isFront ? 8823 : 7712,
        startAt: 0,
        zIndex: isFront ? 42 : 12,
      },
      rawOpts
    );

    if (!container || duration <= 0) return tl;

    var rand = mulberry32(opts.seed);
    var svg = document.createElementNS(SVG_NS, "svg");
    svg.setAttribute("viewBox", "0 0 1080 1920");
    svg.setAttribute("preserveAspectRatio", "none");
    svg.setAttribute("data-weather-layer", opts.layer);
    svg.style.cssText =
      "position:absolute;inset:0;width:100%;height:100%;pointer-events:none;z-index:" +
      opts.zIndex +
      ";" +
      (isFront ? "filter:blur(1.8px);" : "");
    container.appendChild(svg);

    var colors =
      type === "ash"
        ? ["#cbd5e1", "#94a3b8", "#e2e8f0"]
        : type === "rain"
        ? ["#d6ecff", "#a5d8ff"]
        : ["#ffd24a", "#ff8c1a", "#ff4d00"];

    for (var i = 0; i < opts.count; i++) {
      if (type === "rain") {
        var rx = rand() * 1240 - 80;
        var rLen = isFront ? 120 + rand() * 130 : 55 + rand() * 75;
        var rCycle = isFront ? 0.22 + rand() * 0.14 : 0.42 + rand() * 0.22;
        var rOffset = rand() * rCycle;
        var rWidth = isFront ? 2.6 + rand() * 1.6 : 1.1 + rand() * 0.9;
        var rOp = isFront ? 0.35 + rand() * 0.3 : 0.18 + rand() * 0.22;

        var line = document.createElementNS(SVG_NS, "line");
        line.setAttribute("x1", rx.toFixed(1));
        line.setAttribute("y1", (-rLen).toFixed(1));
        line.setAttribute("x2", (rx - rLen * 0.22).toFixed(1));
        line.setAttribute("y2", "0");
        line.setAttribute("stroke", colors[Math.floor(rand() * colors.length)]);
        line.setAttribute("stroke-width", rWidth.toFixed(1));
        line.setAttribute("stroke-linecap", "round");
        line.setAttribute("opacity", rOp.toFixed(2));
        svg.appendChild(line);

        var rReps = Math.max(0, Math.floor(duration / rCycle));
        tl.fromTo(
          line,
          { x: 0, y: -120 },
          { x: -440, y: 2100, duration: rCycle, repeat: rReps, ease: "none" },
          opts.startAt - rOffset
        );
      } else {
        var px = rand() * 1080;
        var radius = isFront ? 5.2 + rand() * 5.0 : 1.8 + rand() * 2.2;
        var cycle = isFront ? 0.95 + rand() * 0.75 : 1.85 + rand() * 1.35;
        var offset = rand() * cycle;
        var driftX = (rand() - 0.5) * (isFront ? 240 : 120);
        var color = colors[Math.floor(rand() * colors.length)];

        var dot = document.createElementNS(SVG_NS, "circle");
        dot.setAttribute("cx", px.toFixed(1));
        dot.setAttribute("cy", "1960");
        dot.setAttribute("r", radius.toFixed(1));
        dot.setAttribute("fill", color);
        svg.appendChild(dot);

        var reps = Math.max(0, Math.floor(duration / cycle));
        tl.fromTo(
          dot,
          { x: 0, y: 0, opacity: isFront ? 0.85 : 0.75, scale: 1 },
          {
            x: driftX,
            y: -2060,
            opacity: 0.05,
            scale: isFront ? 0.6 : 0.35,
            duration: cycle,
            repeat: reps,
            ease: "none",
          },
          opts.startAt - offset
        );
      }
    }

    return tl;
  }

  /**
   * 8. applySatsueiComposite(tl, containerEl, duration, opts)
   * Unified anime studio photography ("satsuei") pass rendered ABOVE both BG and CHAR:
   * - Palette-tinted ambient light wash (mix-blend-mode: soft-light, opacity 0.14-0.22)
   * - Gently breathing directional warm/cool key-light gradient
   * - Soft bottom contact-shadow falloff anchoring cutouts into the scene
   */
  function applySatsueiComposite() {
    var resolved = resolveArgs(arguments, 2);
    var tl = ensureTimeline(resolved.tl);
    var containerEl = resolved.rest[0];
    var duration = Number(resolved.rest[1]) || 3.0;
    var rawOpts = resolved.rest[2] || {};
    var opts = Object.assign(
      {
        startAt: 0,
        zIndex: 38,
        washColor: "rgba(255, 198, 120, 1)",
        washOpacity: 0.18,
        keyColor: "rgba(255, 224, 155, 0.24)",
        fillColor: "rgba(24, 34, 68, 0.22)",
        keyAngle: 128,
        shadowOpacity: 0.52,
        breatheCycles: 2,
      },
      rawOpts
    );

    if (!containerEl || duration <= 0 || typeof document === "undefined") return tl;

    var clampedWash = Math.max(0.14, Math.min(0.22, Number(opts.washOpacity) || 0.18));
    var overlay = document.createElement("div");
    overlay.className = "satsuei-composite-pass";
    overlay.style.cssText =
      "position:absolute;inset:0;pointer-events:none;overflow:hidden;z-index:" +
      Number(opts.zIndex) +
      ";";

    var washEl = document.createElement("div");
    washEl.style.cssText =
      "position:absolute;inset:0;pointer-events:none;mix-blend-mode:soft-light;" +
      "background:" + opts.washColor + ";opacity:" + clampedWash.toFixed(3) + ";";

    var keyEl = document.createElement("div");
    keyEl.style.cssText =
      "position:absolute;inset:0;pointer-events:none;mix-blend-mode:screen;" +
      "background:linear-gradient(" +
      Number(opts.keyAngle) +
      "deg, " +
      opts.keyColor +
      " 0%, rgba(255,255,255,0) 52%, " +
      opts.fillColor +
      " 100%);opacity:0.78;";

    var shadowEl = document.createElement("div");
    shadowEl.style.cssText =
      "position:absolute;inset:0;pointer-events:none;mix-blend-mode:multiply;" +
      "background:linear-gradient(to top, rgba(6,5,10," +
      Number(opts.shadowOpacity).toFixed(2) +
      ") 0%, rgba(6,5,10,0.16) 18%, rgba(6,5,10,0) 38%);";

    overlay.appendChild(washEl);
    overlay.appendChild(keyEl);
    overlay.appendChild(shadowEl);
    containerEl.appendChild(overlay);

    var cycles = Math.max(1, Math.round(Number(opts.breatheCycles) || 2));
    var halfCycle = duration / (cycles * 2);
    if (global.gsap) {
      global.gsap.set(keyEl, { opacity: 0.74 });
    }
    for (var i = 0; i < cycles; i++) {
      var t0 = opts.startAt + i * 2 * halfCycle;
      tl.to(keyEl, { opacity: 0.96, duration: halfCycle, ease: "sine.inOut", immediateRender: false }, t0);
      tl.to(keyEl, { opacity: 0.74, duration: halfCycle, ease: "sine.inOut", immediateRender: false }, t0 + halfCycle);
    }

    return tl;
  }

  /**
   * 9. applyParallaxCamera(tl, layers, duration, opts)
   * True 3-plane 2.5D depth parallax:
   * - bgEl moves at 0.35x
   * - midEl / charEl moves at 1.0x
   * - optional blurred fgEl occluder moves at 1.8x
   * Uses smooth power1.inOut / sine.inOut momentum curves with scale >= 1.0.
   */
  function applyParallaxCamera() {
    var resolved = resolveArgs(arguments, 2);
    var tl = ensureTimeline(resolved.tl);
    var layers = resolved.rest[0] || {};
    var duration = Number(resolved.rest[1]) || 3.0;
    var rawOpts = resolved.rest[2] || {};
    var opts = Object.assign(
      {
        startAt: 0,
        dx: -24,
        dy: -10,
        scaleFrom: 1.03,
        scaleTo: 1.09,
        ease: "power1.inOut",
        bgFactor: 0.35,
        midFactor: 1.0,
        fgFactor: 1.8,
      },
      rawOpts
    );

    if (duration <= 0) return tl;

    var bgEl = layers.bgEl || null;
    var midEl = layers.midEl || layers.charEl || null;
    var fgEl = layers.fgEl || null;
    var sFrom = Math.max(1.02, Number(opts.scaleFrom) || 1.03);
    var sTo = Math.max(1.02, Number(opts.scaleTo) || 1.09);
    var dx = Number(opts.dx) || 0;
    var dy = Number(opts.dy) || 0;

    function animatePlane(el, factor, baseScaleOffset) {
      if (!el) return;
      var sx = -(dx * factor * 0.5);
      var sy = -(dy * factor * 0.5);
      var ex = dx * factor * 0.5;
      var ey = dy * factor * 0.5;
      var planeFromScale = Math.max(1.02, sFrom + baseScaleOffset);
      var planeToScale = Math.max(1.02, sTo + baseScaleOffset);

      if (global.gsap) {
        global.gsap.set(el, { x: sx, y: sy, scale: planeFromScale });
      }
      tl.fromTo(
        el,
        { x: sx, y: sy, scale: planeFromScale },
        { x: ex, y: ey, scale: planeToScale, duration: duration, ease: opts.ease, immediateRender: false },
        opts.startAt
      );
    }

    animatePlane(bgEl, Number(opts.bgFactor) || 0.35, 0.02);
    animatePlane(midEl, Number(opts.midFactor) || 1.0, 0);
    animatePlane(fgEl, Number(opts.fgFactor) || 1.8, 0.04);

    return tl;
  }

  /**
   * 10. applyAnimeHitStop(tl, cameraEl, at, opts)
   * Authentic 2-frame (0.066s) anime impact freeze + micro punch-in right before
   * major climax/action snaps so big hits feel hand-animated.
   */
  function applyAnimeHitStop() {
    var resolved = resolveArgs(arguments, 2);
    var tl = ensureTimeline(resolved.tl);
    var cameraEl = resolved.rest[0];
    var at = Number(resolved.rest[1]) || 0;
    var rawOpts = resolved.rest[2] || {};
    var opts = Object.assign(
      {
        freezeDuration: 0.066,
        punchScale: 1.038,
        baseScale: 1.0,
        punchY: -4,
        settleDuration: 0.14,
      },
      rawOpts
    );

    if (!cameraEl) return tl;

    var freezeDur = Math.max(0.033, Number(opts.freezeDuration) || 0.066);
    var punchScale = Math.max(1.0, Number(opts.punchScale) || 1.038);
    var baseScale = Math.max(1.0, Number(opts.baseScale) || 1.0);
    var punchY = Number(opts.punchY) || 0;
    var settleDur = Math.max(0.06, Number(opts.settleDuration) || 0.14);

    // Snap into impact pose, hold for 2 frames (0.066s), then release smoothly
    tl.to(
      cameraEl,
      { scale: punchScale, y: punchY, duration: 0.024, ease: "power4.out", immediateRender: false },
      at
    )
      .to(
        cameraEl,
        { scale: punchScale, y: punchY, duration: freezeDur, ease: "none", immediateRender: false },
        at + 0.024
      )
      .to(
        cameraEl,
        { scale: baseScale, y: 0, duration: settleDur, ease: "expo.out", immediateRender: false },
        at + 0.024 + freezeDur
      );

    return tl;
  }

  global.LivingMotionKit = {
    mulberry32: mulberry32,
    applyBreathing: applyBreathing,
    applyClothFlameRipple: applyClothFlameRipple,
    applyEyeGlowOrBlink: applyEyeGlowOrBlink,
    applyDynamicLight: applyDynamicLight,
    applyRackFocus: applyRackFocus,
    applyLensBlur: applyLensBlur,
    applyMotionBlur: applyMotionBlur,
    applyWeatherParticles: applyWeatherParticles,
    applySatsueiComposite: applySatsueiComposite,
    applyParallaxCamera: applyParallaxCamera,
    applyAnimeHitStop: applyAnimeHitStop,
  };
})(window);
