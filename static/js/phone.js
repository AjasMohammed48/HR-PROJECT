/* Country code pickers: show a compact "+91" while the native list keeps full country names. */
(function () {
  "use strict";
  function enhance(box) {
    var select = box.querySelector("select");
    var label = box.querySelector("[data-cc-label]");
    if (!select || !label) return;
    box.classList.add("phone--enhanced");
    var sync = function () { label.textContent = "+" + select.value; };
    select.addEventListener("change", sync);
    sync();
  }
  document.querySelectorAll("[data-phone]").forEach(enhance);
})();
