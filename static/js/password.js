/* Show/hide button on every password box. */
(function () {
  "use strict";
  var EYE = '<svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/><circle cx="12" cy="12" r="3.2" fill="none" stroke="currentColor" stroke-width="1.8"/></svg>';
  var EYE_OFF = '<svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true"><path d="M3 3l18 18M10.6 5.1A9.8 9.8 0 0 1 12 5c6.4 0 10 7 10 7a17 17 0 0 1-3.1 3.9M6.6 6.6C3.8 8.4 2 12 2 12s3.6 7 10 7c1.7 0 3.2-.5 4.5-1.2M9.9 9.9a3.2 3.2 0 0 0 4.2 4.2" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>';

  function enhance(input) {
    if (input.dataset.pwEnhanced) return;
    input.dataset.pwEnhanced = "1";
    var wrap = document.createElement("span");
    wrap.className = "pw";
    input.parentNode.insertBefore(wrap, input);
    wrap.appendChild(input);
    var btn = document.createElement("button");
    btn.type = "button";
    btn.className = "pw__toggle";
    btn.setAttribute("aria-controls", input.id || "");
    function set(show) {
      input.type = show ? "text" : "password";
      btn.innerHTML = show ? EYE_OFF : EYE;
      btn.setAttribute("aria-label", show ? "Hide password" : "Show password");
      btn.setAttribute("aria-pressed", show ? "true" : "false");
      btn.title = show ? "Hide password" : "Show password";
    }
    btn.addEventListener("click", function () {
      var pos = input.selectionStart;
      set(input.type === "password");
      input.focus();
      try { input.setSelectionRange(pos, pos); } catch (e) { /* some types disallow it */ }
    });
    // Never submit (or let the browser remember) the password while it's visible as text.
    if (input.form) input.form.addEventListener("submit", function () { set(false); });
    set(false);
    wrap.appendChild(btn);
  }
  document.querySelectorAll('input[type="password"]').forEach(enhance);
})();
