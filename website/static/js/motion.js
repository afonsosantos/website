// Motion: the scripted half of motion.css. Loaded with `defer`, so the DOM
// is parsed by the time this runs. Each part is independent and bails out
// quietly when its element isn't on the page.
(function () {
  "use strict";

  var root = document.documentElement;
  var reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // Hero headline -----------------------------------------------------------
  // Wraps each word and letter in a span so CSS can raise the letters one
  // by one. The heading keeps its text for assistive tech via aria-label;
  // the spans themselves are hidden from it.
  function splitHeadline(el) {
    var text = el.textContent.trim();
    var index = 0;
    el.setAttribute("aria-label", text);
    el.textContent = "";
    text.split(/\s+/).forEach(function (word, wordIndex, words) {
      var wordEl = document.createElement("span");
      wordEl.className = "word";
      wordEl.setAttribute("aria-hidden", "true");
      Array.from(word).forEach(function (letter) {
        var charEl = document.createElement("span");
        charEl.className = "char";
        charEl.style.setProperty("--i", index++);
        charEl.textContent = letter;
        wordEl.appendChild(charEl);
      });
      el.appendChild(wordEl);
      if (wordIndex < words.length - 1) {
        el.appendChild(document.createTextNode(" "));
      }
    });
    el.classList.add("is-split");
  }

  var headline = document.querySelector("[data-split]");
  if (headline && !reduceMotion) {
    splitHeadline(headline);
  }

  // Scroll reveals ----------------------------------------------------------
  // Targets are listed here rather than marked up in every template.
  // Elements that enter together (one observer callback) are staggered.
  var REVEAL_SELECTOR = [
    "[data-reveal]",
    ".section-heading",
    ".index-row",
    ".cv-entry",
    ".cert-item",
    ".gallery",
    ".cta .stack",
    ".marquee",
  ].join(",");

  if (!reduceMotion && "IntersectionObserver" in window) {
    var revealObserver = new IntersectionObserver(
      function (entries) {
        var order = 0;
        entries.forEach(function (entry) {
          if (!entry.isIntersecting) {
            return;
          }
          entry.target.style.setProperty("--reveal-delay", order++ * 80 + "ms");
          entry.target.classList.add("is-visible");
          revealObserver.unobserve(entry.target);
        });
      },
      { rootMargin: "0px 0px -8% 0px", threshold: 0.05 }
    );

    document.querySelectorAll(REVEAL_SELECTOR).forEach(function (el) {
      el.classList.add("reveal");
      revealObserver.observe(el);
    });
  }

  // Hero streamline field ---------------------------------------------------
  // A few hundred particles follow a slowly changing flow field and leave
  // fading trails: streamlines drifting left to right, curling around the
  // pointer. Drawn on a transparent canvas (trails are faded by erasing
  // alpha, not by painting the background colour), so it sits on either
  // theme unchanged; the two stroke colours are read from the CSS tokens.
  function streamlines(canvas) {
    var ctx = canvas.getContext("2d");
    if (!ctx) {
      return;
    }

    var host = canvas.parentElement;
    var width = 0;
    var height = 0;
    var particles = [];
    var colors = ["#2c3fcf", "#17160f"];
    var time = 0;
    var frame = 0;
    var visible = false;
    var pointer = { x: -9999, y: -9999 };
    var POINTER_RADIUS = 170;

    function readColors() {
      var styles = getComputedStyle(root);
      colors = [
        styles.getPropertyValue("--color-accent").trim() || colors[0],
        styles.getPropertyValue("--color-text").trim() || colors[1],
      ];
    }

    function spawn(particle) {
      particle.x = Math.random() * width;
      particle.y = Math.random() * height;
      particle.life = 80 + Math.random() * 220;
      particle.speed = 0.9 + Math.random() * 1.6;
      return particle;
    }

    function resize() {
      var rect = canvas.getBoundingClientRect();
      if (Math.abs(rect.width - width) < 1 && Math.abs(rect.height - height) < 1) {
        return;
      }
      var dpr = Math.min(window.devicePixelRatio || 1, 2);
      width = rect.width;
      height = rect.height;
      canvas.width = Math.round(width * dpr);
      canvas.height = Math.round(height * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

      var count = Math.min(1300, Math.round((width * height) / 800));
      particles = [];
      for (var i = 0; i < count; i++) {
        var particle = spawn({});
        // Two of every three lines are the accent, the rest ink.
        particle.color = i % 3 === 2 ? 1 : 0;
        particles.push(particle);
      }
      if (reduceMotion) {
        drawStill();
      }
    }

    // Direction of flow at a point: three slow waves summed, kept within
    // about +-75 degrees of "rightward" so the whole field reads as one
    // current rather than as noise.
    function flowAngle(x, y) {
      return (
        (Math.sin(x * 0.0031 + time * 0.21) +
          Math.cos(y * 0.0043 - time * 0.17) +
          Math.sin((x + y) * 0.0017 + time * 0.11)) *
        0.44
      );
    }

    function step(fade) {
      if (fade) {
        ctx.globalCompositeOperation = "destination-out";
        // Not lower than this: 8-bit alpha stops decaying once a step
        // rounds to nothing, and a slower fade leaves a permanent haze.
        ctx.fillStyle = "rgba(0, 0, 0, 0.075)";
        ctx.fillRect(0, 0, width, height);
        ctx.globalCompositeOperation = "source-over";
      }
      ctx.lineWidth = 1.25;
      ctx.lineCap = "round";

      var radiusSq = POINTER_RADIUS * POINTER_RADIUS;
      // One path per colour keeps canvas state changes to two per frame.
      for (var color = 0; color < 2; color++) {
        ctx.strokeStyle = colors[color];
        ctx.globalAlpha = color === 0 ? 0.85 : 0.3;
        ctx.beginPath();
        for (var i = 0; i < particles.length; i++) {
          var p = particles[i];
          if (p.color !== color) {
            continue;
          }
          var angle = flowAngle(p.x, p.y);
          var vx = Math.cos(angle) * p.speed;
          var vy = Math.sin(angle) * p.speed;

          // Near the pointer the flow bends around it: mostly tangential
          // (a swirl), with a little push outward.
          var dx = p.x - pointer.x;
          var dy = p.y - pointer.y;
          var distSq = dx * dx + dy * dy;
          if (distSq < radiusSq) {
            var dist = Math.sqrt(distSq) || 1;
            var force = (1 - distSq / radiusSq) * 2.4;
            vx += (-dy / dist) * force + (dx / dist) * force * 0.45;
            vy += (dx / dist) * force + (dy / dist) * force * 0.45;
          }

          var nx = p.x + vx;
          var ny = p.y + vy;
          ctx.moveTo(p.x, p.y);
          ctx.lineTo(nx, ny);
          p.x = nx;
          p.y = ny;
          p.life -= 1;
          if (p.life <= 0 || nx < -5 || nx > width + 5 || ny < -5 || ny > height + 5) {
            spawn(p);
          }
        }
        ctx.stroke();
      }
      ctx.globalAlpha = 1;
      time += 0.016;
    }

    // Reduced motion: no animation, but still the picture - advance the
    // field a fixed number of steps without fading and leave it standing.
    function drawStill() {
      ctx.clearRect(0, 0, width, height);
      for (var i = 0; i < 110; i++) {
        step(false);
      }
    }

    function tick() {
      step(true);
      frame = window.requestAnimationFrame(tick);
    }

    function setRunning(shouldRun) {
      if (reduceMotion) {
        return;
      }
      if (shouldRun && !frame) {
        frame = window.requestAnimationFrame(tick);
      } else if (!shouldRun && frame) {
        window.cancelAnimationFrame(frame);
        frame = 0;
      }
    }

    readColors();
    resize();

    if ("ResizeObserver" in window) {
      new ResizeObserver(resize).observe(canvas);
    } else {
      window.addEventListener("resize", resize);
    }

    // Recolour when the theme changes, by the toggle or by the OS.
    new MutationObserver(function () {
      readColors();
      if (reduceMotion) {
        drawStill();
      }
    }).observe(root, { attributes: true, attributeFilter: ["data-theme"] });
    window
      .matchMedia("(prefers-color-scheme: dark)")
      .addEventListener("change", readColors);

    // Only animate while the hero is on screen and the tab is in front.
    if ("IntersectionObserver" in window) {
      new IntersectionObserver(function (entries) {
        visible = entries[0].isIntersecting;
        setRunning(visible && !document.hidden);
      }).observe(canvas);
    } else {
      visible = true;
      setRunning(true);
    }
    document.addEventListener("visibilitychange", function () {
      setRunning(visible && !document.hidden);
    });

    // The canvas ignores pointer events (it sits under the text), so the
    // hero section reports the pointer for it.
    host.addEventListener("pointermove", function (event) {
      var rect = canvas.getBoundingClientRect();
      pointer.x = event.clientX - rect.left;
      pointer.y = event.clientY - rect.top;
    });
    host.addEventListener("pointerleave", function () {
      pointer.x = -9999;
      pointer.y = -9999;
    });
  }

  var field = document.querySelector("[data-flow-field]");
  if (field) {
    streamlines(field);
  }
})();
