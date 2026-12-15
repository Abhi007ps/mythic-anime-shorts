/**
 * Option 1: High-Contrast 2D Anime Action Cuts — Living Secondary Motion Kit
 * Strictly deterministic, seek-safe GSAP/SVG helpers using finite durations
 * and Mulberry32 PRNG. Never uses Math.random() or repeat: -1.
 *
 * Studio VFX Module: Shared secondary motion primitives for HyperFrames scenes.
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
   * Sets transformOrigin to "50% 100%" (feet/waist anchor) and animates subtle
   * rhythmic scaleY (1.00 -> 1.015) with inverse scaleX (1.00 -> 0.995) and
   * micro y-shift over finite cycles.
   * Pace adapts to mood: "battle" (1.6s), "drama" (2.4s), "spiritual" (3.2s).
   */
  function applyBreathing() {
    var resolved = resolveArgs(arguments, 3);
    var tl = ensureTimeline(resolved.tl);
    var el = resolved.rest[0];
    var duration = Number(resolved.rest[1]) || 2.4;
    var mood = (resolved.rest[2] || "drama").toLowerCase();
    var opts = Object.assign({ startAt: 0, ampScaleY: 0.015, ampScaleX: 0.005, ampY: -2 }, resolved.rest[3] || {});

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
      global.gsap.set(el, { transformOrigin: "50% 100%" });
    }
    tl.set(el, { transformOrigin: "50% 100%", scaleX: 1, scaleY: 1, y: 0 }, opts.startAt);

    var elapsed = 0;
    var inhale = true;
    while (elapsed < duration - 0.01) {
      var step = Math.min(halfCycle, duration - elapsed);
      var tAt = opts.startAt + elapsed;
      if (inhale) {
        tl.to(
          el,
          {
            scaleY: 1 + opts.ampScaleY,
            scaleX: 1 - opts.ampScaleX,
            y: opts.ampY,
            duration: step,
            ease: "sine.inOut",
          },
          tAt
        );
      } else {
        tl.to(
          el,
          {
            scaleY: 1,
            scaleX: 1,
            y: 0,
            duration: step,
            ease: "sine.inOut",
          },
          tAt
        );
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
    var mode = (resolved.rest[2] || "flare").toLowerCase();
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
      resolved.rest[3] || {}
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
    var preset = (resolved.rest[2] || "divine-shimmer").toLowerCase();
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

  global.LivingMotionKit = {
    mulberry32: mulberry32,
    applyBreathing: applyBreathing,
    applyClothFlameRipple: applyClothFlameRipple,
    applyEyeGlowOrBlink: applyEyeGlowOrBlink,
    applyDynamicLight: applyDynamicLight,
  };
})(window);
