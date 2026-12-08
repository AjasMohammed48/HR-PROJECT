/* Hero card deck: cycles roles, the front card swings out and the next comes forward. */
(function () {
  "use strict";
  var deck = document.querySelector("[data-deck]");
  if (!deck) return;
  var stack = deck.querySelector("[data-deck-stack]");
  var cards = Array.prototype.slice.call(deck.querySelectorAll(".deck__card"));
  var dots = Array.prototype.slice.call(deck.querySelectorAll("[data-dot]"));
  var pauseBtn = deck.querySelector("[data-deck-pause]");
  var n = cards.length, idx = 0, timer = null, paused = false, hovering = false;
  var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var INTERVAL = 4200;

  function posOf(i) { var p = (i - idx + n) % n; return p < 3 ? String(p) : "hidden"; }

  function layout() {
    cards.forEach(function (c, i) {
      var p = posOf(i);
      c.dataset.pos = p;
      var front = p === "0";
      c.setAttribute("aria-hidden", front ? "false" : "true");
      if ("inert" in c) c.inert = !front;
    });
    dots.forEach(function (d, i) { d.classList.toggle("is-on", i === idx); });
  }

  // Resting look of each stack position (keep in sync with .deck__card[data-pos] in app.css).
  var POS = { "0": "none", "1": "translateY(14px) scale(.955)", "2": "translateY(28px) scale(.91)", "hidden": "translateY(36px) scale(.88)" };
  var OPA = { "0": 1, "1": 0.75, "2": 0.45, "hidden": 0 };
  var busy = false;

  function deal(card, from, to, dir) {
    // dir  1: front card slides out right, passes behind the stack, settles at the back.
    // dir -1: back card slides out left, comes over the top, lands in front.
    if (!card.animate) return;
    card.classList.add("no-anim");
    var side = dir > 0 ? "translateX(64%) translateY(-8px) rotate(7deg) rotateY(-22deg) scale(.97)"
                       : "translateX(-64%) translateY(-8px) rotate(-7deg) rotateY(22deg) scale(.97)";
    // Each half gets its own easing so the slide-out and the tuck-in take about the same time.
    var anim = card.animate([
      { transform: POS[from], opacity: OPA[from], zIndex: dir > 0 ? 6 : 0, offset: 0, easing: "cubic-bezier(.25, .7, .35, 1)" },
      { transform: side, opacity: 1, zIndex: dir > 0 ? 6 : 0, offset: 0.46, easing: "linear" },
      { transform: side, opacity: 1, zIndex: dir > 0 ? 0 : 6, offset: 0.47, easing: "cubic-bezier(.45, 0, .2, 1)" },
      { transform: POS[to], opacity: OPA[to], zIndex: dir > 0 ? 0 : 6, offset: 1 }
    ], { duration: 940, easing: "linear" });
    busy = true;
    anim.onfinish = anim.oncancel = function () {
      card.classList.remove("no-anim");
      busy = false;
    };
  }

  function go(step) {
    if (n < 2 || busy) return;
    var moving = step > 0 ? cards[idx] : cards[(idx - 1 + n) % n];
    var from = posOf(cards.indexOf(moving));
    idx = (idx + step + n) % n;
    layout();
    if (!reduce) deal(moving, from, posOf(cards.indexOf(moving)), step > 0 ? 1 : -1);
  }

  function tick() { if (!paused && !hovering && !document.hidden) go(1); }
  function start() { stop(); if (!reduce && !paused && n > 1) timer = setInterval(tick, INTERVAL); }
  function stop() { if (timer) clearInterval(timer); timer = null; }

  function setPaused(v) {
    paused = v;
    deck.classList.toggle("is-paused", v);
    if (pauseBtn) {
      pauseBtn.setAttribute("aria-pressed", v ? "true" : "false");
      pauseBtn.setAttribute("aria-label", v ? "Play" : "Pause");
    }
    if (v) stop(); else start();
  }

  var prev = deck.querySelector("[data-deck-prev]");
  var next = deck.querySelector("[data-deck-next]");
  if (prev) prev.addEventListener("click", function () { go(-1); start(); });
  if (next) next.addEventListener("click", function () { go(1); start(); });
  if (pauseBtn) pauseBtn.addEventListener("click", function () { setPaused(!paused); });

  // Pause while the pointer or keyboard focus is on the deck.
  deck.addEventListener("mouseenter", function () { hovering = true; });
  deck.addEventListener("mouseleave", function () { hovering = false; });
  deck.addEventListener("focusin", function () { hovering = true; });
  deck.addEventListener("focusout", function () { hovering = false; });

  // Swipe on touch screens.
  var x0 = null;
  stack.addEventListener("pointerdown", function (e) { x0 = e.clientX; });
  stack.addEventListener("pointerup", function (e) {
    if (x0 === null) return;
    var dx = e.clientX - x0; x0 = null;
    if (Math.abs(dx) > 40) { go(dx < 0 ? 1 : -1); start(); }
  });

  layout();
  deck.classList.add("is-ready");
  if (reduce) setPaused(true); else start();
})();
