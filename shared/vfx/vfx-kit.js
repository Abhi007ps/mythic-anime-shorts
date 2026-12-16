/**
 * Option 1: High-Contrast 2D Anime Action Cuts — Deterministic VFX Kit
 * Seek-safe GSAP/SVG helpers using Mulberry32 PRNG and finite durations.
 * Never uses Math.random() or repeat: -1.
 */
(function (global) {
  "use strict";

  function mulberry32(seed) {
    let a = seed >>> 0;
    return function () {
      a |= 0;
      a = (a + 0x6d2b79f5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  /**
   * IMPACT_FLASH:
   * Backwards-compatible with both:
   * - IMPACT_FLASH(tl, cameraEl, flashEl, at, opts)
   * - IMPACT_FLASH(tl, targetEl, at, opts)  [auto-creates seek-safe #impact-flash-auto]
   *
   * - 2-frame (0.07s) white-to-gold flash on flashEl
   * - Camera scale punch (+0.12 over 0.06s, settle over 0.18s) on cameraEl
   * - Tight micro-shake (±14px over 0.22s) on cameraEl
   */
  function IMPACT_FLASH(tl, cameraEl, flashElOrAt, atOrOpts, maybeOpts) {
    var flashEl = flashElOrAt;
    var at = atOrOpts;
    var opts = maybeOpts;

    if (typeof flashElOrAt === "number") {
      at = flashElOrAt;
      opts = atOrOpts;
      flashEl = null;
    }

    at = Number(at) || 0;
    const o = Object.assign({ seed: 101, baseScale: 1, amp: 14 }, opts || {});
    const rand = mulberry32(o.seed);

    if (!flashEl && typeof document !== "undefined") {
      var host = (cameraEl && cameraEl.parentNode) || document.getElementById("root") || document.body;
      flashEl = document.getElementById("impact-flash-auto");
      if (!flashEl && host) {
        flashEl = document.createElement("div");
        flashEl.id = "impact-flash-auto";
        flashEl.style.cssText =
          "position:absolute;inset:0;pointer-events:none;z-index:90;opacity:0;background:#ffffff;";
        host.appendChild(flashEl);
      }
    }

    if (flashEl) {
      if (flashEl.style) {
        flashEl.style.opacity = "0";
      }
      if (global.gsap) {
        global.gsap.set(flashEl, { opacity: 0 });
      }
      tl.set(flashEl, { opacity: 0 }, 0)
        .fromTo(
          flashEl,
          { opacity: 0.95, backgroundColor: "#ffffff" },
          {
            opacity: 0.75,
            backgroundColor: "#ffd24a",
            duration: 0.035,
            ease: "none",
            immediateRender: false,
          },
          at
        )
        .to(
          flashEl,
          { opacity: 0, duration: 0.035, ease: "power2.out", immediateRender: false },
          at + 0.035
        );
    }

    if (cameraEl) {
      tl.fromTo(
        cameraEl,
        { scale: o.baseScale },
        { scale: o.baseScale + 0.12, duration: 0.06, ease: "power4.out", immediateRender: false },
        at
      ).to(
        cameraEl,
        { scale: o.baseScale, duration: 0.18, ease: "power2.out", immediateRender: false },
        at + 0.06
      );

      const steps = 6;
      const stepDur = 0.22 / steps;
      for (let i = 0; i < steps; i++) {
        const decay = 1 - i / steps;
        const dx = i === steps - 1 ? 0 : Math.round((rand() * 2 - 1) * o.amp * decay);
        const dy = i === steps - 1 ? 0 : Math.round((rand() * 2 - 1) * o.amp * decay);
        tl.to(
          cameraEl,
          { x: dx, y: dy, duration: stepDur, ease: "none" },
          at + i * stepDur
        );
      }
    }
    return tl;
  }

  /**
   * SPEEDLINES:
   * Bold radial anime action lines snapping in at opacity 0.45 on peak hits.
   */
  function SPEEDLINES(tl, containerEl, at, opts) {
    const o = Object.assign(
      { seed: 202, count: 42, duration: 0.35, color: "#fff6d6", peakOpacity: 0.45 },
      opts || {}
    );
    if (!containerEl) return tl;

    const rand = mulberry32(o.seed);
    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", "0 0 1080 1920");
    svg.setAttribute("preserveAspectRatio", "none");
    svg.style.cssText = "position:absolute;inset:0;width:100%;height:100%;pointer-events:none;";

    const cx = 540;
    const cy = 880;
    for (let i = 0; i < o.count; i++) {
      const angle = (i / o.count) * Math.PI * 2 + (rand() - 0.5) * 0.08;
      const innerR = 260 + rand() * 220;
      const outerR = 1350;
      const halfW = 0.008 + rand() * 0.016;

      const x1 = cx + Math.cos(angle) * innerR;
      const y1 = cy + Math.sin(angle) * innerR;
      const x2 = cx + Math.cos(angle - halfW) * outerR;
      const y2 = cy + Math.sin(angle - halfW) * outerR;
      const x3 = cx + Math.cos(angle + halfW) * outerR;
      const y3 = cy + Math.sin(angle + halfW) * outerR;

      const poly = document.createElementNS(ns, "polygon");
      poly.setAttribute(
        "points",
        `${x1.toFixed(1)},${y1.toFixed(1)} ${x2.toFixed(1)},${y2.toFixed(1)} ${x3.toFixed(1)},${y3.toFixed(1)}`
      );
      poly.setAttribute("fill", o.color);
      svg.appendChild(poly);
    }

    var overlay = document.createElement("div");
    overlay.className = "vfx-speedlines-layer";
    overlay.style.cssText =
      "position:absolute;inset:0;pointer-events:none;z-index:88;opacity:0;";
    overlay.appendChild(svg);
    containerEl.appendChild(overlay);

    if (global.gsap) {
      global.gsap.set(overlay, { opacity: 0 });
    }
    tl.set(overlay, { opacity: 0 }, 0)
      .fromTo(
        overlay,
        { opacity: 0, scale: 0.94 },
        { opacity: o.peakOpacity, scale: 1.04, duration: 0.04, ease: "power4.out", immediateRender: false },
        at
      )
      .to(
        overlay,
        { opacity: 0, scale: 1.12, duration: Math.max(0.05, o.duration - 0.04), ease: "power2.in", immediateRender: false },
        at + 0.04
      );
    return tl;
  }

  /**
   * WHIP_TRANSITION:
   * Fast 0.28s directional whip-pan (power4.in -> power4.out with brief 1.18 motion stretch)
   * bridging overlapping tracks.
   */
  function WHIP_TRANSITION(tl, outEl, inEl, at, opts) {
    const o = Object.assign({ direction: "left", distance: 1180 }, opts || {});
    const sign = o.direction === "right" ? 1 : -1;
    const half = 0.14;

    if (outEl) {
      tl.fromTo(
        outEl,
        { x: 0, scaleX: 1 },
        { x: sign * o.distance, scaleX: 1.18, duration: half, ease: "power4.in" },
        at
      );
    }
    if (inEl) {
      tl.fromTo(
        inEl,
        { x: -sign * o.distance, scaleX: 1.18 },
        { x: 0, scaleX: 1, duration: half, ease: "power4.out" },
        at + half
      );
    }
    return tl;
  }

  /**
   * INK_SLASH_WIPE:
   * High-contrast diagonal black-and-gold brush slash wipe over 0.30s.
   */
  function INK_SLASH_WIPE(tl, containerEl, at, opts) {
    const o = Object.assign({ angle: -28 }, opts || {});
    if (!containerEl) return tl;

    containerEl.innerHTML = `
      <svg viewBox="0 0 1080 1920" preserveAspectRatio="none" style="position:absolute;inset:0;width:100%;height:100%;pointer-events:none;">
        <g transform="rotate(${o.angle} 540 960)">
          <rect class="ink-core" x="-400" y="740" width="1880" height="440" fill="#09080c" />
          <rect class="ink-gold-top" x="-400" y="718" width="1880" height="22" fill="#f5b82e" />
          <rect class="ink-gold-bot" x="-400" y="1180" width="1880" height="18" fill="#f5b82e" />
        </g>
      </svg>`;

    tl.fromTo(
      containerEl,
      { xPercent: -120, opacity: 1 },
      { xPercent: 120, opacity: 1, duration: 0.30, ease: "power4.inOut" },
      at
    ).set(containerEl, { opacity: 0 }, at + 0.30);
    return tl;
  }

  var api = {
    mulberry32: mulberry32,
    IMPACT_FLASH: IMPACT_FLASH,
    SPEEDLINES: SPEEDLINES,
    WHIP_TRANSITION: WHIP_TRANSITION,
    INK_SLASH_WIPE: INK_SLASH_WIPE,
  };

  global.MythicVFX = api;
  global.VFXKit = api;
})(window);
