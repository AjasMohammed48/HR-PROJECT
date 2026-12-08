/* Live application email draft. Mirrors jobs/emailing.py; keep the two in sync. */
(function () {
  "use strict";
  var dataEl = document.getElementById("apply-data");
  if (!dataEl) return;
  var data = JSON.parse(dataEl.textContent);
  var root = document.getElementById("apply");
  var subjectEl = root.querySelector("[data-subject]");
  var bodyEl = root.querySelector("[data-body]");
  var resetBtn = root.querySelector("[data-reset]");
  var quick = root.querySelector("[data-quick]");
  var STORE_KEY = "thr.quickApply";
  var PH = /\{(\w+)\}/g;
  var candidate = Object.assign({}, data.candidate);
  var dirty = false;

  function val(ctx, k) { return String(ctx[k] == null ? "" : ctx[k]).trim(); }

  function fillBody(tpl, ctx) {
    var out = [];
    tpl.split(/\r?\n/).forEach(function (line) {
      var keys = (line.match(PH) || []).map(function (m) { return m.slice(1, -1); });
      if (keys.length && keys.some(function (k) { return !val(ctx, k); })) return;
      out.push(line.replace(PH, function (_, k) { return val(ctx, k); }));
    });
    return out.join("\n").replace(/\n{3,}/g, "\n\n").trim();
  }

  function fillSubject(tpl, ctx) {
    return tpl.replace(PH, function (_, k) { return val(ctx, k); })
      .replace(/\(\s*\)/g, "").replace(/\s+/g, " ")
      .replace(/^[\s\-|,:]+|[\s\-|,:]+$/g, "");
  }

  function render() {
    if (dirty) return;
    var ctx = Object.assign({}, candidate, data.job);
    subjectEl.value = fillSubject(data.subjectTemplate, ctx);
    bodyEl.value = fillBody(data.bodyTemplate, ctx);
    refreshLinks();
  }

  function refreshLinks() {
    root.querySelectorAll("a[data-send]").forEach(function (a) { a.href = hrefFor(a.getAttribute("data-send")); });
  }

  function q(params) {
    return Object.keys(params).filter(function (k) { return params[k]; })
      .map(function (k) { return k + "=" + encodeURIComponent(params[k]); }).join("&");
  }

  function hrefFor(kind) {
    var s = subjectEl.value, b = bodyEl.value;
    if (kind === "gmail") {
      return "https://mail.google.com/mail/?view=cm&fs=1&" + q({ to: data.to, cc: data.cc, su: s, body: b });
    }
    if (kind === "whatsapp") {
      // WhatsApp has no subject; send it as a bold first line.
      return "https://wa.me/" + data.whatsapp + "?text=" + encodeURIComponent((s ? "*" + s + "*\n\n" : "") + b);
    }
    if (kind === "outlook") {
      return "https://outlook.live.com/mail/0/deeplink/compose?" + q({ to: data.to, cc: data.cc, subject: s, body: b });
    }
    return "mailto:" + data.to + "?" + q({ cc: data.cc, subject: s, body: b });
  }

  function track(method) {
    var payload = JSON.stringify({ method: method, name: candidate.name, email: candidate.email, phone: candidate.phone, resume_id: resumeId });
    try {
      if (navigator.sendBeacon) {
        navigator.sendBeacon(data.trackUrl, new Blob([payload], { type: "application/json" }));
        return;
      }
    } catch (e) { /* fall through */ }
    fetch(data.trackUrl, { method: "POST", body: payload, keepalive: true, headers: { "Content-Type": "application/json" } })
      .catch(function () {});
  }

  // Quick details for candidates without a filled profile.
  if (quick) {
    var saved = {};
    try { saved = JSON.parse(localStorage.getItem(STORE_KEY) || "{}") || {}; } catch (e) { saved = {}; }
    quick.querySelectorAll("input[name]").forEach(function (input) {
      if (!input.value && saved[input.name]) input.value = saved[input.name];
      candidate[input.name] = input.value;
      input.addEventListener("input", function () {
        candidate[input.name] = input.value;
        saved[input.name] = input.value;
        try { localStorage.setItem(STORE_KEY, JSON.stringify(saved)); } catch (e) { /* storage unavailable */ }
        render();
      });
    });
    // Mobile number = country code + local number, e.g. "+971 501234567".
    var cc = quick.querySelector("[data-phone-cc]");
    var local = quick.querySelector("[data-phone-local]");
    if (cc && local) {
      if (!local.value && saved.phone_local) local.value = saved.phone_local;
      if (saved.phone_cc && cc.querySelector('option[value="' + saved.phone_cc + '"]')) {
        cc.value = saved.phone_cc;
        cc.dispatchEvent(new Event("change"));
      }
      var composePhone = function () {
        var digits = local.value.replace(/\D/g, "");
        if (cc.value !== "39") digits = digits.replace(/^0+/, "");
        candidate.phone = digits ? "+" + cc.value + " " + digits : "";
        saved.phone_cc = cc.value;
        saved.phone_local = local.value;
        try { localStorage.setItem(STORE_KEY, JSON.stringify(saved)); } catch (e) { /* storage unavailable */ }
        render();
      };
      cc.addEventListener("change", composePhone);
      local.addEventListener("input", composePhone);
      var d0 = local.value.replace(/\D/g, "");
      if (cc.value !== "39") d0 = d0.replace(/^0+/, "");
      candidate.phone = d0 ? "+" + cc.value + " " + d0 : "";
    }
    // "Fill from my resume": read the file on the server (not stored) and fill the boxes.
    var fill = quick.querySelector("[data-resume-fill]");
    if (fill) {
      var fileInput = fill.querySelector("[data-resume-fill-input]");
      var fillStatus = fill.querySelector("[data-resume-fill-status]");
      var fillLabel = fill.querySelector("[data-resume-fill-label]");
      var say = function (msg, bad) { fillStatus.hidden = false; fillStatus.textContent = msg; fillStatus.classList.toggle("is-bad", !!bad); };
      fileInput.addEventListener("change", function () {
        var file = fileInput.files && fileInput.files[0];
        if (!file) return;
        var body = new FormData();
        body.append("file", file);
        body.append("csrfmiddlewaretoken", fill.querySelector("[name=csrfmiddlewaretoken]").value);
        fillLabel.textContent = "Reading your resume…";
        fetch(fill.getAttribute("data-url"), { method: "POST", body: body, credentials: "same-origin", headers: { Accept: "application/json" } })
          .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
          .then(function (res) {
            if (!res.ok) { say(res.d.error || "We couldn't read that file.", true); return; }
            var f = res.d.found || {}, done = [];
            var put = function (name, value, label) {
              var el = quick.querySelector('input[name="' + name + '"]');
              if (el && value && !el.value.trim()) { el.value = value; el.dispatchEvent(new Event("input", { bubbles: true })); done.push(label); }
            };
            put("name", f.name, "name"); put("email", f.email, "email");
            put("experience", f.experience, "experience"); put("current_role", f.current_role, "current role");
            put("linkedin", f.linkedin, "LinkedIn");
            if (f.phone_local && cc && local && !local.value.trim()) {
              if (cc.querySelector('option[value="' + f.phone_cc + '"]')) { cc.value = f.phone_cc; cc.dispatchEvent(new Event("change")); }
              local.value = f.phone_local; local.dispatchEvent(new Event("input", { bubbles: true })); done.push("mobile number");
            }
            say(done.length ? "Filled your " + done.join(", ") + ". Check them, then send." : "Nothing new found. Your boxes are already filled, or the resume has no readable details.", !done.length);
          })
          .catch(function () { say("We couldn't read that file. Type your details instead.", true); })
          .then(function () { fillLabel.textContent = "Fill from another resume"; fileInput.value = ""; });
      });
    }
    var skip = quick.querySelector("[data-skip]");
    skip.addEventListener("click", function () {
      quick.classList.add("quick--skipped");
      quick.querySelector("[data-quick-fields]").hidden = true;
      skip.hidden = true;
      bodyEl.focus();
      bodyEl.setSelectionRange(0, 0);
    });
    render();
  }

  // Which resume goes in this application.
  var pick = root.querySelector("[data-resume-pick]");
  var resumeId = "";
  if (pick && data.resumes && data.resumes.length) {
    var current = data.resumes[+pick.value] || data.resumes[0];
    resumeId = current.id;
    pick.addEventListener("change", function () {
      var next = data.resumes[+pick.value];
      if (!next) return;
      var prevUrl = candidate.resume;
      candidate.resume = next.url;
      resumeId = next.id;
      if (dirty && prevUrl) {
        // Keep the candidate's own edits; just swap the link.
        bodyEl.value = bodyEl.value.split(prevUrl).join(next.url);
        refreshLinks();
      } else {
        render();
      }
    });
  }

  [subjectEl, bodyEl].forEach(function (el) {
    el.addEventListener("input", function () { dirty = true; resetBtn.hidden = false; refreshLinks(); });
  });
  resetBtn.addEventListener("click", function () { dirty = false; resetBtn.hidden = true; render(); });

  root.querySelectorAll("[data-send]").forEach(function (el) {
    var kind = el.getAttribute("data-send");
    if (kind === "copy") {
      el.addEventListener("click", function () {
        var head = [];
        if (data.to) head.push("To: " + data.to);
        if (data.cc) head.push("Cc: " + data.cc);
        if (data.whatsapp) head.push("WhatsApp: +" + data.whatsapp);
        head.push("Subject: " + subjectEl.value);
        var text = head.join("\n") + "\n\n" + bodyEl.value;
        var done = function () {
          var msg = root.querySelector("[data-copied]");
          msg.hidden = false;
          setTimeout(function () { msg.hidden = true; }, 4000);
          track("copy");
        };
        if (navigator.clipboard) navigator.clipboard.writeText(text).then(done, function () {});
      });
      return;
    }
    // Build the link at click time so it carries the latest edits.
    el.addEventListener("click", function () {
      el.href = hrefFor(kind);
      track(kind);
    });
  });
  refreshLinks();
})();
