/* Job form: show apply fields for the chosen method, insert placeholders, live email preview. */
(function () {
  "use strict";
  var form = document.querySelector(".job-form");
  if (!form) return;
  var boxes = {
    email: form.querySelector("[name=apply_by_email]"),
    whatsapp: form.querySelector("[name=apply_by_whatsapp]"),
    link: form.querySelector("[name=apply_by_link]")
  };
  var subject = form.querySelector("[name=email_subject]");
  var body = form.querySelector("[name=email_body]");
  var lastFocused = body;
  var PH = /\{(\w+)\}/g;

  // Show each option's fields only while it's ticked.
  function syncMethod() {
    form.querySelectorAll("[data-for]").forEach(function (el) {
      el.hidden = !el.getAttribute("data-for").split(" ").some(function (k) { return boxes[k] && boxes[k].checked; });
    });
  }
  Object.keys(boxes).forEach(function (k) { if (boxes[k]) boxes[k].addEventListener("change", syncMethod); });
  syncMethod();

  [subject, body].forEach(function (el) {
    el.addEventListener("focus", function () { lastFocused = el; });
    el.addEventListener("input", preview);
  });

  form.querySelectorAll("[data-insert]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var el = lastFocused, text = btn.getAttribute("data-insert");
      var s = el.selectionStart, e = el.selectionEnd;
      el.value = el.value.slice(0, s) + text + el.value.slice(e);
      el.focus();
      el.setSelectionRange(s + text.length, s + text.length);
      preview();
    });
  });

  function sample() {
    var v = function (n) { var el = form.querySelector("[name=" + n + "]"); return el ? el.value : ""; };
    return {
      job_title: v("title") || "Senior Accountant",
      company: v("company") || document.querySelector(".brand__name").textContent,
      job_location: v("location") || "Chennai",
      name: "Priya Raman", email: "priya.raman@example.com", phone: "+91 98765 43210",
      location: "Chennai", current_role: "Accountant at Meridian Traders", experience: "4 years",
      notice_period: "30 days", skills: "Tally, GST filing, MIS reports",
      linkedin: "https://www.linkedin.com/in/priya-raman", portfolio: "",
      resume: "https://drive.google.com/file/d/example", cover_note: ""
    };
  }

  function val(ctx, k) { return String(ctx[k] == null ? "" : ctx[k]).trim(); }

  function preview() {
    var ctx = sample();
    var out = [];
    body.value.split(/\r?\n/).forEach(function (line) {
      var keys = (line.match(PH) || []).map(function (m) { return m.slice(1, -1); });
      if (keys.length && keys.some(function (k) { return !val(ctx, k); })) return;
      out.push(line.replace(PH, function (_, k) { return val(ctx, k); }));
    });
    form.querySelector("[data-preview-body]").textContent = out.join("\n").replace(/\n{3,}/g, "\n\n").trim();
    form.querySelector("[data-preview-subject]").textContent = subject.value
      .replace(PH, function (_, k) { return val(ctx, k); })
      .replace(/\(\s*\)/g, "").replace(/\s+/g, " ").replace(/^[\s\-|,:]+|[\s\-|,:]+$/g, "");
  }
  ["title", "company", "location"].forEach(function (n) {
    var el = form.querySelector("[name=" + n + "]");
    if (el) el.addEventListener("input", preview);
  });
  preview();
})();
