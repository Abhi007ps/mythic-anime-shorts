/**
 * shared/vfx/manga-kit.js
 * Deterministic, Zero-WebGL Kinetic Manga VFX & Multi-Cut Shot Engine (v4)
 * Safe for HyperFrames frame-by-frame capture on CPU laptops & GitHub Codespaces.
 */
(function (global) {
  "use strict";

  function createRng(seed) {
    let a = seed >>> 0;
    return function () {
      a |= 0;
      a = (a + 0x6d2b79f5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  function clamp(v, min, max) {
    return Math.max(min, Math.min(max, v));
  }

  function easeOutExpo(t) {
    return t >= 1 ? 1 : 1 - Math.pow(2, -10 * t);
  }

  function easeOutCubic(t) {
    return 1 - Math.pow(1 - clamp(t, 0, 1), 3);
  }

  function sampleRms(envelope, timeSec, maxShakePx = 9) {
    if (!envelope || !Array.isArray(envelope.frames) || envelope.frames.length === 0) {
      return { rms: 0, shakeX: 0, shakeY: 0, rimBoost: 0 };
    }
    const fps = envelope.fps || 30;
    const idx = clamp(Math.floor(timeSec * fps), 0, envelope.frames.length - 1);
    const rms = envelope.frames[idx] || 0;
    const rng = createRng(idx * 7919 + 17);

    const energy = clamp((rms - 0.45) / 0.55, 0, 1);
    const amp = energy * energy * maxShakePx;
    return {
      rms,
      shakeX: (rng() * 2 - 1) * amp,
      shakeY: (rng() * 2 - 1) * amp,
      rimBoost: energy,
    };
  }

  function applyImpactFlash(stageEl, timeSec, impactTimes = [], fps = 30, flashFrames = 2) {
    if (!stageEl) return false;
    const windowSec = flashFrames * (1 / fps);
    let active = false;

    for (let i = 0; i < impactTimes.length; i++) {
      const dt = timeSec - impactTimes[i];
      if (dt >= 0 && dt < windowSec) {
        active = true;
        break;
      }
    }

    stageEl.style.filter = active ? "invert(1) contrast(320%) saturate(0)" : "";
    return active;
  }

  function applyRackFocus(bgEl, charEl, progress, focusTarget = "char", maxBlurPx = 10) {
    const p = easeOutCubic(progress);
    const bgBlur = focusTarget === "char" ? p * maxBlurPx : (1 - p) * maxBlurPx;
    const charBlur = focusTarget === "char" ? (1 - p) * (maxBlurPx * 0.8) : p * (maxBlurPx * 0.8);

    if (bgEl) bgEl.style.filter = bgBlur > 0.1 ? `blur(${bgBlur.toFixed(2)}px)` : "";
    if (charEl) charEl.style.filter = charBlur > 0.1 ? `blur(${charBlur.toFixed(2)}px)` : "";
  }

  function applyShotChain(panelEl, artEl, timeSec, cuts = [], shake = { shakeX: 0, shakeY: 0 }) {
    if (!panelEl || !artEl || !cuts.length) return null;

    let active = cuts[cuts.length - 1];
    for (let i = 0; i < cuts.length; i++) {
      if (timeSec >= cuts[i].start && timeSec < cuts[i].end) {
        active = cuts[i];
        break;
      }
    }

    const dur = Math.max(0.05, active.end - active.start);
    const localT = clamp((timeSec - active.start) / dur, 0, 1);
    const snap = easeOutExpo(clamp(localT / 0.22, 0, 1));

    const ox = active.originX ?? 50;
    const oy = active.originY ?? 38;
    const z0 = active.zoomFrom ?? 1.25;
    const z1 = active.zoomTo ?? 1.08;
    const scale = z0 + (z1 - z0) * easeOutCubic(localT);
    const tx = (active.panX ?? 0) * localT + (shake.shakeX || 0);
    const ty = (active.panY ?? 0) * localT + (shake.shakeY || 0);

    if (active.type === "eye-strip") {
      const topPct = 34 - 2 * snap;
      const botPct = 34 - 2 * snap;
      panelEl.style.clipPath = `inset(${topPct.toFixed(2)}% 0% ${botPct.toFixed(2)}% 0%)`;
      panelEl.style.boxShadow = "inset 0 8px 0 #0a0a0c, inset 0 -8px 0 #0a0a0c";
    } else if (active.type === "diagonal-wipe") {
      const lead = clamp(snap * 135, 18, 135);
      const trail = clamp(lead - 25, 0, 100);
      panelEl.style.clipPath = `polygon(0% 0%, ${Math.min(100, lead).toFixed(1)}% 0%, ${Math.min(100, trail).toFixed(1)}% 100%, 0% 100%)`;
      panelEl.style.boxShadow = "none";
    } else {
      panelEl.style.clipPath = "inset(0% 0% 0% 0%)";
      panelEl.style.boxShadow = "none";
    }

    const tilt = active.type === "low-angle" ? -1.8 * (1 - localT * 0.5) : 0;
    artEl.style.transformOrigin = `${ox}% ${oy}%`;
    artEl.style.transform = `translate3d(${tx.toFixed(2)}px, ${ty.toFixed(2)}px, 0) scale(${scale.toFixed(4)}) rotate(${tilt.toFixed(2)}deg)`;

    return active;
  }

  function mountDepthWord(stageEl, text, opts = {}) {
    let el = stageEl.querySelector(".mk-depth-word");
    if (!el) {
      el = document.createElement("div");
      el.className = "mk-depth-word";
      Object.assign(el.style, {
        position: "absolute",
        inset: "0",
        display: "flex",
        alignItems: opts.align || "center",
        justifyContent: "center",
        zIndex: "20",
        pointerEvents: "none",
        fontFamily: opts.fontFamily || "'Noto Sans Devanagari', 'Impact', sans-serif",
        fontWeight: "900",
        fontSize: opts.fontSize || "210px",
        lineHeight: "0.9",
        letterSpacing: "-0.02em",
        color: opts.color || "#F5A623",
        textShadow: "0 14px 40px rgba(0,0,0,0.65)",
        WebkitTextStroke: opts.stroke || "4px rgba(10,10,12,0.85)",
        textAlign: "center",
        padding: "0 40px",
        transform: `translateY(${opts.offsetY || "-12%"})`,
      });
      stageEl.appendChild(el);
    }
    el.textContent = text;
    return el;
  }

  function renderCanvasVfx(canvas, timeSec, opts = {}) {
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    const w = canvas.width;
    const h = canvas.height;
    const fps = opts.fps || 30;
    const frame = Math.floor(timeSec * fps);
    const rng = createRng(frame * 104729 + 31);

    ctx.clearRect(0, 0, w, h);

    if (opts.halftone !== false) {
      const alpha = opts.halftoneAlpha ?? 0.14;
      ctx.fillStyle = `rgba(10, 10, 14, ${alpha})`;
      const step = 18;
      for (let y = 0; y < h; y += step) {
        const edgeY = Math.abs(y / h - 0.5) * 2;
        if (edgeY < 0.58) continue;
        const r = (edgeY - 0.55) * 8.5;
        for (let x = (y % (step * 2) === 0 ? 0 : step / 2); x < w; x += step) {
          ctx.beginPath();
          ctx.arc(x, y, r, 0, Math.PI * 2);
          ctx.fill();
        }
      }
    }

    const speedIntensity = clamp(opts.speedlines ?? 0, 0, 1);
    if (speedIntensity > 0.05) {
      const cx = w * (opts.focalX ?? 0.5);
      const cy = h * (opts.focalY ?? 0.42);
      const count = Math.floor(38 + speedIntensity * 65);
      const maxR = Math.hypot(w, h) * 0.72;

      ctx.save();
      ctx.strokeStyle = opts.lineColor || `rgba(255, 250, 240, ${(0.22 + speedIntensity * 0.48).toFixed(2)})`;
      for (let i = 0; i < count; i++) {
        const angle = (i / count) * Math.PI * 2 + (rng() - 0.5) * 0.09;
        const innerR = maxR * (0.28 + rng() * 0.34 - speedIntensity * 0.1);
        ctx.lineWidth = 1.5 + rng() * (3.5 + speedIntensity * 4);
        ctx.beginPath();
        ctx.moveTo(cx + Math.cos(angle) * innerR, cy + Math.sin(angle) * innerR);
        ctx.lineTo(cx + Math.cos(angle) * maxR, cy + Math.sin(angle) * maxR);
        ctx.stroke();
      }
      ctx.restore();
    }

    const emberCount = opts.embers ?? 22;
    if (emberCount > 0) {
      const emberRng = createRng(9001);
      const boost = 1 + (opts.rms || 0) * 1.4;
      ctx.save();
      for (let i = 0; i < emberCount; i++) {
        const x0 = emberRng() * w;
        const y0 = emberRng() * h;
        const speed = (140 + emberRng() * 260) * boost;
        const size = 2.5 + emberRng() * 4.5;
        const y = ((y0 - timeSec * speed) % h + h) % h;
        const x = (x0 + Math.sin(timeSec * 2.2 + i) * 28 + w) % w;

        ctx.fillStyle = i % 3 === 0 ? "rgba(230, 57, 70, 0.85)" : "rgba(245, 166, 35, 0.85)";
        ctx.beginPath();
        ctx.ellipse(x, y, size * 0.55, size * 1.8, -0.25, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.restore();
    }
  }

  global.MangaKit = {
    createRng,
    sampleRms,
    applyImpactFlash,
    applyRackFocus,
    applyShotChain,
    mountDepthWord,
    renderCanvasVfx,
  };
})(window);
