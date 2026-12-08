/* Pop-up notifications: slide in at the side, close by themselves. window.toast(text, type) for scripts. */
(function () {
  "use strict";
  var ICONS = {
    success: '<path d="M5 12.5 10 17l9-10"/>',
    info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8v.01"/>',
    warning: '<path d="M12 3 2.5 20h19z"/><path d="M12 10v4M12 17v.01"/>',
    error: '<circle cx="12" cy="12" r="9"/><path d="M15 9l-6 6M9 9l6 6"/>'
  };
  var LIFE = { success: 5000, info: 6000, warning: 8000, error: 0 };  // 0 = stays until closed
  var box = document.querySelector("[data-toaster]");
  if (!box) {
    box = document.createElement("div");
    box.className = "toaster";
    box.setAttribute("data-toaster", "");
    document.body.appendChild(box);
  }

  function kind(el) {
    var t = el.getAttribute("data-type") || "info";
    return t.indexOf("error") !== -1 ? "error" : t.indexOf("warning") !== -1 ? "warning" : t.indexOf("success") !== -1 ? "success" : "info";
  }

  function close(el) {
    if (el.classList.contains("is-leaving")) return;
    el.classList.add("is-leaving");
    setTimeout(function () { el.remove(); }, 320);
  }

  function arm(el) {
    var type = kind(el);
    el.classList.add("toast2--" + type);
    el.setAttribute("role", type === "error" ? "alert" : "status");
    el.insertAdjacentHTML("afterbegin", '<svg class="toast2__icon" viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">' + ICONS[type] + "</svg>");
    var x = document.createElement("button");
    x.type = "button";
    x.className = "toast2__close";
    x.setAttribute("aria-label", "Dismiss");
    x.innerHTML = '<svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/></svg>';
    x.addEventListener("click", function () { close(el); });
    el.appendChild(x);
    var life = LIFE[type];
    if (life) {
      var bar = document.createElement("span");
      bar.className = "toast2__bar";
      bar.style.animationDuration = life + "ms";
      el.appendChild(bar);
      var left = life, started = Date.now(), t = setTimeout(function () { close(el); }, life);
      var pause = function () { clearTimeout(t); left -= Date.now() - started; el.classList.add("is-paused"); };
      var resume = function () { started = Date.now(); el.classList.remove("is-paused"); t = setTimeout(function () { close(el); }, Math.max(left, 1200)); };
      el.addEventListener("mouseenter", pause);
      el.addEventListener("mouseleave", resume);
      el.addEventListener("focusin", pause);
      el.addEventListener("focusout", resume);
    }
    requestAnimationFrame(function () { el.classList.add("is-in"); });
  }

  window.toast = function (text, type) {
    var el = document.createElement("div");
    el.className = "toast2";
    el.setAttribute("data-type", type || "success");
    var p = document.createElement("p");
    p.className = "toast2__text";
    p.textContent = text;
    el.appendChild(p);
    box.appendChild(el);
    arm(el);
    while (box.children.length > 4) box.firstElementChild.remove();
  };

  Array.prototype.forEach.call(box.querySelectorAll(".toast2"), function (el, i) {
    setTimeout(function () { arm(el); }, 120 + i * 120);
  });
})();
