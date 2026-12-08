/* Message thread: keep scrolled to the newest message, pick up new ones, Ctrl/Cmd+Enter sends. */
(function () {
  "use strict";
  var list = document.querySelector("[data-thread]");
  if (!list) return;
  var form = document.querySelector("[data-composer]");
  var box = form && form.querySelector("textarea");
  var POLL_MS = 8000;

  function toBottom() { list.scrollTop = list.scrollHeight; }
  toBottom();
  if (location.hash === "#latest" && box) box.focus();

  function poll() {
    if (document.hidden) return;
    var url = list.getAttribute("data-poll") + "?after=" + encodeURIComponent(list.getAttribute("data-last") || "0");
    fetch(url, { credentials: "same-origin", headers: { Accept: "application/json" } })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (data) {
        if (!data || !data.html) return;
        var nearBottom = list.scrollHeight - list.scrollTop - list.clientHeight < 120;
        list.insertAdjacentHTML("beforeend", data.html);
        list.setAttribute("data-last", data.last_id);
        var empty = document.querySelector("[data-thread-empty]");
        if (empty) empty.remove();
        if (nearBottom) toBottom();
      })
      .catch(function () { /* offline: try again next tick */ });
  }
  setInterval(poll, POLL_MS);
  document.addEventListener("visibilitychange", function () { if (!document.hidden) poll(); });

  if (form && box) {
    box.addEventListener("keydown", function (e) {
      if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
        e.preventDefault();
        if (box.value.trim()) form.requestSubmit ? form.requestSubmit() : form.submit();
      }
    });
    form.addEventListener("submit", function () {
      var btn = form.querySelector("button[type=submit]");
      if (btn) { btn.disabled = true; btn.textContent = "Sending…"; }
    });
  }
})();
