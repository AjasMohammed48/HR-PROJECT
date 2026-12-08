/* Save / unsave jobs without a page reload. Falls back to a normal form post. */
(function () {
  "use strict";
  document.addEventListener("submit", function (ev) {
    var form = ev.target;
    if (!form.matches || !form.matches("[data-save]")) return;
    ev.preventDefault();
    var btn = form.querySelector("button");
    btn.disabled = true;
    fetch(form.action, {
      method: "POST",
      body: new FormData(form),
      headers: { Accept: "application/json" },
      credentials: "same-origin"
    }).then(function (res) {
      return res.json().then(function (data) { return { status: res.status, data: data }; });
    }).then(function (r) {
      if (r.status === 401 && r.data.login) { window.location.href = r.data.login; return; }
      var saved = !!r.data.saved;
      // Update every save button for this job on the page (card + detail).
      document.querySelectorAll('form[data-save][action="' + form.getAttribute("action") + '"] button').forEach(function (b) {
        b.setAttribute("aria-pressed", saved ? "true" : "false");
        b.setAttribute("aria-label", b.getAttribute(saved ? "data-label-on" : "data-label-off"));
        var t = b.querySelector("[data-save-text]");
        if (t) t.textContent = saved ? "Saved" : "Save job";
      });
      if (window.toast) window.toast(saved ? "Saved. Find it under Saved jobs." : "Removed from your saved jobs.", saved ? "success" : "info");
    }).catch(function () {
      form.submit();
    }).finally(function () {
      btn.disabled = false;
    });
  });
})();
