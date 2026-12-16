/**
 * True Anime Studio v3 — Deterministic Transitions Kit
 * Seek-safe, mathematically locked implementations of all 8 anime transitions.
 * Zero Math.random(), zero repeat: -1, zero < 1.0 scale edge gaps.
 * Exported as window.TransitionsKit.
 */
(function (global) {
  "use strict";

  var SVG_NS = "http://www.w3.org/2000/svg";
  var filterCounter = 0;

  function attachDirectionalBlurFilter(el, axis) {
    if (!el || typeof document === "undefined") return null;
    filterCounter += 1;
    var filterId = "tk-mblur-" + filterCounter;
    var svg = document.createElementNS(SVG_NS, "svg");
    svg.setAttribute("width", "0");
    svg.setAttribute("height", "0");
    svg.style.cssText = "position:absolute;width:0;height:0;overflow:hidden;pointer-events:none;";

    var defs = document.createElementNS(SVG_NS, "defs");
    var filter = document.createElementNS(SVG_NS, "filter");
    filter.setAttribute("id", filterId);
    filter.setAttribute("x", "-20%");
    filter.setAttribute("y", "-20%");
    filter.setAttribute("width", "140%");
    filter.setAttribute("height", "140%");

    var blur = document.createElementNS(SVG_NS, "feGaussianBlur");
    blur.setAttribute("in", "SourceGraphic");
    blur.setAttribute("stdDeviation", "0 0");
    filter.appendChild(blur);
    defs.appendChild(filter);
    svg.appendChild(defs);

    var parent = el.parentNode || document.body;
    parent.appendChild(svg);
    el.style.filter = (el.style.filter ? el.style.filter + " " : "") + "url(#" + filterId + ")";

    return {
      setBlur: function (val) {
        var v = Math.max(0, Number(val) || 0).toFixed(2);
        blur.setAttribute("stdDeviation", axis === "y" ? "0 " + v : v + " 0");
      },
    };
  }

  function setCssBlur(el, px) {
    if (!el) return;
    var val = Math.max(0, Number(px) || 0);
    var cur = (el.style.filter || "").replace(/blur\([^)]*\)/gi, "").trim();
    el.style.filter = val < 0.02 ? cur : (cur ? cur + " " : "") + "blur(" + val.toFixed(2) + "px)";
  }

  /**
   * 1a. WHIP_IN(tl, containerEl, duration, opts)
   * Incoming whip-entry across the 0.30s overlap using directional SVG <feGaussianBlur>
   * streak + expo.out easing. Uses exact 1080/1920 canvas size + 12px overlap cushion.
   */
  function WHIP_IN(tl, containerEl, duration, opts) {
    var dur = Number(duration) || 0.3;
    var o = Object.assign({ direction: "left", motionBlur: 22, distance: null, cushion: 12, startAt: 0 }, opts || {});
    if (!tl || !containerEl || dur <= 0) return tl;

    var dir = String(o.direction || "left").toLowerCase();
    var isVertical = dir === "up" || dir === "down";
    var sign = dir === "right" || dir === "down" ? -1 : 1;
    var baseDist = o.distance != null ? Number(o.distance) : (isVertical ? 1920 : 1080);
    var travelDist = baseDist + (Number(o.cushion) || 0);
    var motionBlurVal = Math.max(0, Number(o.motionBlur) || 0);
    var blurCtrl = motionBlurVal > 0 ? attachDirectionalBlurFilter(containerEl, isVertical ? "y" : "x") : null;
    var state = { blur: motionBlurVal };

    function syncBlur() {
      if (blurCtrl) blurCtrl.setBlur(state.blur);
    }

    var startPos = isVertical ? { x: 0, y: sign * travelDist } : { x: sign * travelDist, y: 0 };
    var endPos = { x: 0, y: 0, duration: dur, ease: "expo.out", immediateRender: false };

    if (global.gsap) {
      global.gsap.set(containerEl, startPos);
    }
    syncBlur();

    tl.fromTo(containerEl, startPos, endPos, o.startAt);
    if (blurCtrl) {
      tl.fromTo(
        state,
        { blur: motionBlurVal },
        {
          blur: 0,
          duration: dur,
          ease: "expo.out",
          onUpdate: syncBlur,
          onComplete: function () {
            state.blur = 0;
            syncBlur();
          },
          immediateRender: false,
        },
        o.startAt
      );
    }
    return tl;
  }

  /**
   * 1b. WHIP_OUT(tl, containerEl, startAt, duration, opts)
   * Outgoing whip-exit across the 0.30s overlap using directional SVG <feGaussianBlur>
   * streak + expo.in easing. Uses exact 1080/1920 canvas size + 12px overlap cushion.
   */
  function WHIP_OUT(tl, containerEl, startAt, duration, opts) {
    var at = Number(startAt) || 0;
    var dur = Number(duration) || 0.3;
    var o = Object.assign({ direction: "left", motionBlur: 22, distance: null, cushion: 12 }, opts || {});
    if (!tl || !containerEl || dur <= 0) return tl;

    var dir = String(o.direction || "left").toLowerCase();
    var isVertical = dir === "up" || dir === "down";
    var sign = dir === "right" || dir === "down" ? 1 : -1;
    var baseDist = o.distance != null ? Number(o.distance) : (isVertical ? 1920 : 1080);
    var travelDist = baseDist + (Number(o.cushion) || 0);
    var motionBlurVal = Math.max(0, Number(o.motionBlur) || 0);
    var blurCtrl = motionBlurVal > 0 ? attachDirectionalBlurFilter(containerEl, isVertical ? "y" : "x") : null;
    var state = { blur: 0 };

    function syncBlur() {
      if (blurCtrl) blurCtrl.setBlur(state.blur);
    }

    var targetVars = isVertical
      ? { y: sign * travelDist, duration: dur, ease: "expo.in", immediateRender: false }
      : { x: sign * travelDist, duration: dur, ease: "expo.in", immediateRender: false };

    syncBlur();
    if (blurCtrl && at > 0) {
      tl.to(state, { blur: 0, duration: 0.001, ease: "none", onUpdate: syncBlur, immediateRender: false }, 0);
    }
    tl.to(containerEl, targetVars, at);
    if (blurCtrl) {
      tl.fromTo(
        state,
        { blur: 0 },
        { blur: motionBlurVal, duration: dur, ease: "expo.in", onUpdate: syncBlur, immediateRender: false },
        at
      );
    }
    return tl;
  }

  /**
   * 2. INK_SLASH_WIPE(tl, gradeEl, slashContainer, duration, opts)
   * Drives BOTH the tilted clipPath polygon seam AND the multi-layered tapered
   * brush-slash SVG from a single normalized progress proxy p: 0 -> 1 (power4.inOut)
   * so the ink slash rides pixel-perfectly over the reveal edge at every frame.
   */
  function INK_SLASH_WIPE(tl, gradeEl, slashContainer, duration, opts) {
    var dur = Number(duration) || 0.32;
    var o = Object.assign(
      { angle: -24, goldColor: "#f5b82e", inkColor: "#09080c", startAt: 0 },
      opts || {}
    );
    if (!tl || !gradeEl || dur <= 0) return tl;

    var slopeOffset = (960 / 1080) * 100 * Math.tan((o.angle * Math.PI) / 180);
    var sweepPad = Math.abs(slopeOffset) + 12;
    var sweepStart = -sweepPad;
    var sweepEnd = 100 + sweepPad;
    if (slashContainer) {
      slashContainer.innerHTML =
        '<svg viewBox="0 0 1080 1920" preserveAspectRatio="none" style="position:absolute;inset:0;width:100%;height:100%;pointer-events:none;overflow:visible;">' +
        '<g transform="rotate(' +
        o.angle +
        ' 540 960)">' +
        '<polygon points="485,-420 595,-420 565,2340 515,2340" fill="' +
        o.inkColor +
        '" />' +
        '<polygon points="472,-420 487,-420 516,2340 502,2340" fill="' +
        o.goldColor +
        '" />' +
        '<polygon points="593,-420 607,-420 578,2340 564,2340" fill="' +
        o.goldColor +
        '" />' +
        "</g></svg>";
    }

    var proxy = { p: 0 };
    function syncWipe() {
      var p = Math.max(0, Math.min(1, proxy.p));
      var edgeCenter = sweepStart + p * (sweepEnd - sweepStart);
      var topX = (edgeCenter + slopeOffset).toFixed(2);
      var botX = (edgeCenter - slopeOffset).toFixed(2);
      if (p <= 0.001) {
        gradeEl.style.clipPath = "polygon(0% 0%, 0% 0%, 0% 100%, 0% 100%)";
      } else if (p >= 0.999) {
        gradeEl.style.clipPath = "polygon(0% 0%, 100% 0%, 100% 100%, 0% 100%)";
      } else {
        gradeEl.style.clipPath =
          "polygon(0% 0%, " + topX + "% 0%, " + botX + "% 100%, 0% 100%)";
      }
      if (slashContainer) {
        var slashShiftPx = ((edgeCenter - 50) / 100) * 1080;
        slashContainer.style.transform = "translate3d(" + slashShiftPx.toFixed(1) + "px, 0, 0)";
        slashContainer.style.opacity = p > 0.005 && p < 0.995 ? "1" : "0";
      }
    }

    syncWipe();
    if (o.startAt > 0) {
      tl.to(proxy, { p: 0, duration: 0.001, ease: "none", onUpdate: syncWipe, immediateRender: false }, 0);
    }
    tl.fromTo(
      proxy,
      { p: 0 },
      {
        p: 1,
        duration: dur,
        ease: "power4.inOut",
        onUpdate: syncWipe,
        onComplete: function () {
          proxy.p = 1;
          syncWipe();
        },
        immediateRender: false,
      },
      o.startAt
    );
    return tl;
  }

  /**
   * 3. OBJECT_PASS_WIPE(tl, gradeEl, wiperEl, duration, opts)
   * Drives BOTH clipPath: inset(...) edge and wiperEl x position from one shared
   * progress p: 0 -> 1 so the reveal seam stays mathematically locked behind the
   * exact center of the passing pillar/cape/sword.
   */
  function OBJECT_PASS_WIPE(tl, gradeEl, wiperEl, duration, opts) {
    var dur = Number(duration) || 0.34;
    var o = Object.assign({ direction: "left", wiperWidth: 320, startAt: 0, ease: "power3.inOut" }, opts || {});
    if (!tl || !gradeEl || dur <= 0) return tl;

    var fromRight = String(o.direction || "left").toLowerCase() === "right";
    var halfW = (Number(o.wiperWidth) || 320) / 2;
    var proxy = { p: 0 };

    if (wiperEl) {
      wiperEl.style.left = "0px";
      if (!wiperEl.style.top) {
        wiperEl.style.top = "0px";
      }
    }

    function syncObjectWipe() {
      var p = Math.max(0, Math.min(1, proxy.p));
      // Center travels from -halfW to 1080 + halfW (or reverse)
      var cx = fromRight ? 1080 + halfW - p * (1080 + 2 * halfW) : -halfW + p * (1080 + 2 * halfW);
      var pct = Math.max(0, Math.min(100, (cx / 1080) * 100));
      if (fromRight) {
        gradeEl.style.clipPath = "inset(0% 0% 0% " + pct.toFixed(2) + "%)";
      } else {
        gradeEl.style.clipPath = "inset(0% " + (100 - pct).toFixed(2) + "% 0% 0%)";
      }
      if (wiperEl) {
        wiperEl.style.transform = "translate3d(" + (cx - halfW).toFixed(1) + "px, 0, 0)";
        wiperEl.style.opacity = p > 0.005 && p < 0.995 ? "1" : "0";
      }
    }

    syncObjectWipe();
    if (o.startAt > 0) {
      tl.to(proxy, { p: 0, duration: 0.001, ease: "none", onUpdate: syncObjectWipe, immediateRender: false }, 0);
    }
    tl.fromTo(
      proxy,
      { p: 0 },
      {
        p: 1,
        duration: dur,
        ease: o.ease,
        onUpdate: syncObjectWipe,
        onComplete: function () {
          proxy.p = 1;
          syncObjectWipe();
        },
        immediateRender: false,
      },
      o.startAt
    );
    return tl;
  }

  /**
   * 4a. ZOOM_THROUGH_IN(tl, cameraEl, gradeEl, duration, opts)
   * Incoming enters overscaled (1.26 -> 1.0, expo.out, never < 1.0 so zero
   * rectangular border gap ever appears) paired with a fast smooth opacity blend
   * (0 -> 1 over the first 45% of dur, power2.inOut) + subtle radial light flare.
   */
  function ZOOM_THROUGH_IN(tl, cameraEl, gradeEl, duration, opts) {
    var dur = Number(duration) || 0.35;
    var o = Object.assign({ flareColor: "rgba(255, 210, 74, 0.55)", startScale: 1.26, startAt: 0 }, opts || {});
    if (!tl || !cameraEl || dur <= 0) return tl;

    var startScale = Math.max(1.0, Number(o.startScale) || 1.26);
    if (global.gsap) {
      global.gsap.set(cameraEl, { scale: startScale });
    }
    tl.fromTo(
      cameraEl,
      { scale: startScale },
      { scale: 1.0, duration: dur, ease: "expo.out", immediateRender: false },
      o.startAt
    );

    if (gradeEl) {
      if (global.gsap) {
        global.gsap.set(gradeEl, { opacity: 0 });
      }
      if (o.startAt > 0) {
        tl.set(gradeEl, { opacity: 0 }, 0);
      }
      tl.fromTo(
        gradeEl,
        { opacity: 0 },
        { opacity: 1, duration: dur * 0.45, ease: "power2.inOut", immediateRender: false },
        o.startAt
      );

      var blurState = { b: 3.2 };
      setCssBlur(gradeEl, 3.2);
      tl.fromTo(
        blurState,
        { b: 3.2 },
        {
          b: 0,
          duration: dur * 0.85,
          ease: "power2.out",
          immediateRender: false,
          onUpdate: function () {
            setCssBlur(gradeEl, blurState.b);
          },
          onComplete: function () {
            setCssBlur(gradeEl, 0);
          },
        },
        o.startAt
      );

      var host = gradeEl.parentNode || cameraEl.parentNode;
      if (host && typeof document !== "undefined") {
        var flare = document.createElement("div");
        flare.style.cssText =
          "position:absolute;inset:0;pointer-events:none;z-index:85;mix-blend-mode:screen;opacity:0;" +
          "background:radial-gradient(circle at 50% 50%, " +
          o.flareColor +
          " 0%, rgba(255,210,74,0) 68%);";
        host.appendChild(flare);
        tl.set(flare, { opacity: 0 }, 0)
          .fromTo(
            flare,
            { opacity: 0.85, scale: 1.15 },
            { opacity: 0, scale: 1.0, duration: dur, ease: "power2.out", immediateRender: false },
            o.startAt
          );
      }
    }
    return tl;
  }

  /**
   * 4b. ZOOM_THROUGH_OUT(tl, cameraEl, startAt, duration)
   * Outgoing zooms aggressively (1.0 -> 2.15, power3.in) with progressive optical blur.
   */
  function ZOOM_THROUGH_OUT(tl, cameraEl, startAt, duration) {
    var at = Number(startAt) || 0;
    var dur = Number(duration) || 0.35;
    if (!tl || !cameraEl || dur <= 0) return tl;

    var blurState = { b: 0 };
    setCssBlur(cameraEl, 0);
    tl.to(
      blurState,
      {
        b: 0,
        duration: 0.001,
        ease: "none",
        immediateRender: false,
        onUpdate: function () {
          setCssBlur(cameraEl, blurState.b);
        },
      },
      0
    );
    tl.to(cameraEl, { scale: 2.15, duration: dur, ease: "power3.in", immediateRender: false }, at);
    tl.fromTo(
      blurState,
      { b: 0 },
      {
        b: 4.5,
        duration: dur,
        ease: "power3.in",
        immediateRender: false,
        onUpdate: function () {
          setCssBlur(cameraEl, blurState.b);
        },
      },
      at
    );
    return tl;
  }

  /**
   * 5. MANDALA_IRIS_REVEAL(tl, gradeEl, ringSvg, duration, opts)
   * Smooth circular iris (0% -> 125%, expo.out) synced to a feathered glowing
   * mandala ring with soft edge halo.
   */
  function MANDALA_IRIS_REVEAL(tl, gradeEl, ringSvg, duration, opts) {
    var dur = Number(duration) || 0.38;
    var o = Object.assign({ cx: 50, cy: 50, color: "#ffd24a", startAt: 0 }, opts || {});
    if (!tl || !gradeEl || dur <= 0) return tl;

    var proxy = { p: 0 };
    function syncIris() {
      var p = Math.max(0, Math.min(1, proxy.p));
      var r = (p * 125).toFixed(2);
      gradeEl.style.clipPath = "circle(" + r + "% at " + o.cx + "% " + o.cy + "%)";
      if (ringSvg) {
        var s = 0.08 + p * 2.35;
        ringSvg.style.transform =
          "translate(-50%, -50%) scale(" + s.toFixed(3) + ") rotate(" + (p * 42).toFixed(1) + "deg)";
        ringSvg.style.left = o.cx + "%";
        ringSvg.style.top = o.cy + "%";
        ringSvg.style.filter = "drop-shadow(0 0 18px " + o.color + ")";
        ringSvg.style.opacity = p > 0.01 && p < 0.96 ? (1 - Math.pow(p, 2)).toFixed(3) : "0";
      }
    }

    syncIris();
    if (o.startAt > 0) {
      tl.to(proxy, { p: 0, duration: 0.001, ease: "none", onUpdate: syncIris, immediateRender: false }, 0);
    }
    tl.fromTo(
      proxy,
      { p: 0 },
      {
        p: 1,
        duration: dur,
        ease: "expo.out",
        onUpdate: syncIris,
        onComplete: function () {
          proxy.p = 1;
          syncIris();
        },
        immediateRender: false,
      },
      o.startAt
    );
    return tl;
  }

  /**
   * 6. LIGHT_AURA_BLOOM(tl, gradeEl, bloomEl, duration, opts)
   * Warm optical light bloom peaking cleanly across the cut midpoint with soft
   * screen-blend dissipation.
   */
  function LIGHT_AURA_BLOOM(tl, gradeEl, bloomEl, duration, opts) {
    var dur = Number(duration) || 0.38;
    var o = Object.assign({ color: "#ffd24a", cx: 50, cy: 48, startAt: 0 }, opts || {});
    if (!tl || !gradeEl || dur <= 0) return tl;

    var half = dur * 0.5;
    if (global.gsap) {
      global.gsap.set(gradeEl, { opacity: 0 });
    }
    tl.set(gradeEl, { opacity: 0 }, 0)
      .to(gradeEl, { opacity: 1, duration: half * 1.1, ease: "power2.inOut", immediateRender: false }, o.startAt + half * 0.35);

    if (bloomEl) {
      bloomEl.style.mixBlendMode = "screen";
      bloomEl.style.background =
        "radial-gradient(circle at " +
        o.cx +
        "% " +
        o.cy +
        "%, #ffffff 0%, " +
        o.color +
        " 38%, rgba(255,210,74,0) 76%)";
      tl.set(bloomEl, { opacity: 0, scale: 0.7 }, 0)
        .fromTo(
          bloomEl,
          { opacity: 0, scale: 0.7 },
          { opacity: 0.95, scale: 1.25, duration: half, ease: "power2.out", immediateRender: false },
          o.startAt
        )
        .to(
          bloomEl,
          { opacity: 0, scale: 1.5, duration: half, ease: "power2.in", immediateRender: false },
          o.startAt + half
        );
    }
    return tl;
  }

  /**
   * 7. MATCH_CUT_IN(tl, gradeEl, anchorEl, duration, opts)
   * Smooth geometric anchor alignment (scaleFrom: 1.14 -> 1.0, power3.inOut)
   * paired with clean opacity cross-blend (0 -> 1 over first 40% of dur, power2.inOut)
   * and optical micro-blur bridge.
   */
  function MATCH_CUT_IN(tl, gradeEl, anchorEl, duration, opts) {
    var dur = Number(duration) || 0.34;
    var o = Object.assign({ scaleFrom: 1.14, rotFrom: -8, startAt: 0 }, opts || {});
    if (!tl || !gradeEl || dur <= 0) return tl;

    var target = anchorEl || gradeEl;
    var startScale = Math.max(1.0, Number(o.scaleFrom) || 1.14);
    if (global.gsap) {
      global.gsap.set(target, { scale: startScale, rotation: o.rotFrom });
      global.gsap.set(gradeEl, { opacity: 0 });
    }
    if (o.startAt > 0) {
      tl.set(gradeEl, { opacity: 0 }, 0);
    }
    tl.fromTo(
      gradeEl,
      { opacity: 0 },
      { opacity: 1, duration: dur * 0.4, ease: "power2.inOut", immediateRender: false },
      o.startAt
    );
    tl.fromTo(
      target,
      { scale: startScale, rotation: o.rotFrom },
      { scale: 1.0, rotation: 0, duration: dur, ease: "power3.inOut", immediateRender: false },
      o.startAt
    );

    var blurState = { b: 2.2 };
    setCssBlur(gradeEl, 2.2);
    tl.fromTo(
      blurState,
      { b: 2.2 },
      {
        b: 0,
        duration: dur,
        ease: "power2.out",
        immediateRender: false,
        onUpdate: function () {
          setCssBlur(gradeEl, blurState.b);
        },
        onComplete: function () {
          setCssBlur(gradeEl, 0);
        },
      },
      o.startAt
    );
    return tl;
  }

  /**
   * 8. MANGA_SPLIT_PANELS(tl, panelEls, duration, opts)
   * Chamfered double-bevel panel stagger with overshoot settle (back.out(1.2)),
   * soft motion blur clearing on lock, and smooth backdrop fade (opts.gradeEl).
   */
  function MANGA_SPLIT_PANELS(tl, panelEls, duration, opts) {
    var panels = Array.prototype.slice.call(panelEls || []);
    var dur = Number(duration) || 0.36;
    var o = Object.assign({ stagger: 0.07, startAt: 0, direction: "left", gradeEl: null }, opts || {});
    if (!tl || !panels.length || dur <= 0) return tl;

    if (o.gradeEl) {
      if (global.gsap) {
        global.gsap.set(o.gradeEl, { opacity: 0 });
      }
      if (o.startAt > 0) {
        tl.set(o.gradeEl, { opacity: 0 }, 0);
      }
      tl.fromTo(
        o.gradeEl,
        { opacity: 0 },
        { opacity: 1, duration: Math.min(0.16, dur), ease: "power2.out", immediateRender: false },
        o.startAt
      );
    }

    var fromX = String(o.direction || "left").toLowerCase() === "right" ? 180 : -180;
    panels.forEach(function (panel, idx) {
      var at = o.startAt + idx * o.stagger;
      var pDur = Math.max(0.18, dur - idx * 0.03);
      var blurState = { b: 2.5 };

      if (global.gsap) {
        global.gsap.set(panel, { opacity: 0, x: fromX * (idx % 2 === 0 ? 1 : -1), scale: 0.94 });
      }
      setCssBlur(panel, 2.5);
      tl.set(panel, { opacity: 0 }, 0)
        .fromTo(
          panel,
          { opacity: 0, x: fromX * (idx % 2 === 0 ? 1 : -1), scale: 0.94 },
          { opacity: 1, x: 0, scale: 1, duration: pDur, ease: "back.out(1.2)", immediateRender: false },
          at
        )
        .fromTo(
          blurState,
          { b: 2.5 },
          {
            b: 0,
            duration: pDur * 0.85,
            ease: "power2.out",
            immediateRender: false,
            onUpdate: function () {
              setCssBlur(panel, blurState.b);
            },
            onComplete: function () {
              setCssBlur(panel, 0);
            },
          },
          at
        );
    });
    return tl;
  }

  /**
   * 9. CROSS_DISSOLVE_CAMERA(tl, gradeEl, cameraEl, duration, opts)
   * Film-editor momentum dissolve: smooth 0.32s power2.inOut opacity ramp paired
   * with matching directional camera carry-through for emotional/dialogue cuts.
   */
  function CROSS_DISSOLVE_CAMERA(tl, gradeEl, cameraEl, duration, opts) {
    var dur = Number(duration) || 0.32;
    var o = Object.assign({ dx: 0, dy: 0, scaleFrom: 1.04, scaleTo: 1.0, startAt: 0 }, opts || {});
    if (!tl || (!gradeEl && !cameraEl) || dur <= 0) return tl;

    if (gradeEl) {
      if (global.gsap) {
        global.gsap.set(gradeEl, { opacity: 0 });
      }
      if (o.startAt > 0) {
        tl.set(gradeEl, { opacity: 0 }, 0);
      }
      tl.fromTo(
        gradeEl,
        { opacity: 0 },
        { opacity: 1, duration: dur, ease: "power2.inOut", immediateRender: false },
        o.startAt
      );
    }

    if (cameraEl) {
      var sFrom = Math.max(1.0, Number(o.scaleFrom) || 1.04);
      var sTo = Math.max(1.0, Number(o.scaleTo) || 1.0);
      var dx = Number(o.dx) || 0;
      var dy = Number(o.dy) || 0;
      if (global.gsap) {
        global.gsap.set(cameraEl, { scale: sFrom, x: dx, y: dy });
      }
      tl.fromTo(
        cameraEl,
        { scale: sFrom, x: dx, y: dy },
        { scale: sTo, x: 0, y: 0, duration: dur * 1.15, ease: "power2.out", immediateRender: false },
        o.startAt
      );
    }
    return tl;
  }

  global.TransitionsKit = {
    WHIP_IN: WHIP_IN,
    WHIP_OUT: WHIP_OUT,
    INK_SLASH_WIPE: INK_SLASH_WIPE,
    OBJECT_PASS_WIPE: OBJECT_PASS_WIPE,
    ZOOM_THROUGH_IN: ZOOM_THROUGH_IN,
    ZOOM_THROUGH_OUT: ZOOM_THROUGH_OUT,
    MANDALA_IRIS_REVEAL: MANDALA_IRIS_REVEAL,
    LIGHT_AURA_BLOOM: LIGHT_AURA_BLOOM,
    MATCH_CUT_IN: MATCH_CUT_IN,
    MANGA_SPLIT_PANELS: MANGA_SPLIT_PANELS,
    CROSS_DISSOLVE_CAMERA: CROSS_DISSOLVE_CAMERA,
  };
})(window);
