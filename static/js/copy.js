/* Buttons with data-copy="text": copy it and confirm on the button. */
(function () {
  "use strict";
  document.addEventListener("click", function (e) {
    var btn = e.target.closest && e.target.closest("[data-copy]");
    if (!btn) return;
    e.preventDefault();
    var text = btn.getAttribute("data-copy");
    var label = btn.querySelector("[data-copy-label]") || btn;
    var original = label.textContent;
    function done(ok) {
      label.textContent = ok ? "Copied" : "Press Ctrl+C";
      btn.classList.toggle("is-copied", ok);
      setTimeout(function () { label.textContent = original; btn.classList.remove("is-copied"); }, 2000);
    }
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(text).then(function () { done(true); }, function () { window.prompt("Copy this link:", text); });
    } else {
      window.prompt("Copy this link:", text);
    }
  });
})();
