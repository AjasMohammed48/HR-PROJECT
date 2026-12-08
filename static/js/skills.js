/* "Add skill" chips for any <input data-skills>. The original input keeps a comma-separated value for the form. */
(function () {
  "use strict";
  var MAX = 30, MAX_LEN = 40;

  function enhance(source) {
    var suggestions = [];
    try { suggestions = JSON.parse(source.getAttribute("data-suggest") || "[]"); } catch (e) { suggestions = []; }
    var skills = source.value.split(",").map(function (s) { return s.trim(); }).filter(Boolean);

    var box = document.createElement("div");
    box.className = "skills";
    var list = document.createElement("ul");
    list.className = "skills__list";
    list.setAttribute("role", "list");
    var row = document.createElement("div");
    row.className = "skills__row";
    var input = document.createElement("input");
    input.type = "text";
    input.className = "skills__input";
    input.placeholder = source.getAttribute("placeholder") || "Type a skill, then press Enter";
    input.setAttribute("autocomplete", "off");
    input.maxLength = MAX_LEN;
    var add = document.createElement("button");
    add.type = "button";
    add.className = "btn btn--ghost btn--sm skills__add";
    add.textContent = "Add skill";
    var status = document.createElement("p");
    status.className = "sr-only";
    status.setAttribute("role", "status");

    if (suggestions.length) {
      var dl = document.createElement("datalist");
      dl.id = source.id + "_suggest";
      suggestions.forEach(function (s) { var o = document.createElement("option"); o.value = s; dl.appendChild(o); });
      input.setAttribute("list", dl.id);
      box.appendChild(dl);
    }

    // The visible box takes over the label; the original becomes a hidden value holder.
    input.id = source.id;
    source.id = source.id + "_value";
    source.type = "hidden";
    if (source.getAttribute("aria-describedby")) input.setAttribute("aria-describedby", source.getAttribute("aria-describedby"));

    row.appendChild(input);
    row.appendChild(add);
    box.appendChild(list);
    box.appendChild(row);
    box.appendChild(status);
    source.parentNode.insertBefore(box, source.nextSibling);

    function sync() { source.value = skills.join(", "); }

    function draw() {
      list.innerHTML = "";
      skills.forEach(function (s, i) {
        var li = document.createElement("li");
        li.className = "skill";
        var t = document.createElement("span");
        t.textContent = s;
        var x = document.createElement("button");
        x.type = "button";
        x.className = "skill__remove";
        x.setAttribute("aria-label", "Remove " + s);
        x.innerHTML = '<svg viewBox="0 0 24 24" width="14" height="14" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/></svg>';
        x.addEventListener("click", function () {
          skills.splice(i, 1);
          sync(); draw();
          status.textContent = "Removed " + s;
          input.focus();
        });
        li.appendChild(t);
        li.appendChild(x);
        list.appendChild(li);
      });
      list.hidden = !skills.length;
      add.disabled = skills.length >= MAX;
    }

    function addFrom(text) {
      var added = [];
      text.split(",").forEach(function (raw) {
        var s = raw.replace(/\s+/g, " ").trim().slice(0, MAX_LEN);
        if (!s || skills.length >= MAX) return;
        var exists = skills.some(function (k) { return k.toLowerCase() === s.toLowerCase(); });
        if (!exists) { skills.push(s); added.push(s); }
      });
      input.value = "";
      sync(); draw();
      if (added.length) status.textContent = "Added " + added.join(", ");
    }

    input.addEventListener("keydown", function (e) {
      if (e.key === "Enter" || e.key === ",") {
        e.preventDefault();
        if (input.value.trim()) addFrom(input.value);
      } else if (e.key === "Backspace" && !input.value && skills.length) {
        var last = skills.pop();
        sync(); draw();
        status.textContent = "Removed " + last;
      }
    });
    input.addEventListener("paste", function (e) {
      var text = (e.clipboardData || window.clipboardData).getData("text");
      if (text && text.indexOf(",") !== -1) { e.preventDefault(); addFrom(text); }
    });
    // Picking a suggestion from the list adds it straight away.
    input.addEventListener("input", function (e) {
      if (e.inputType === "insertReplacementText" || (e.inputType === undefined && suggestions.indexOf(input.value) !== -1)) addFrom(input.value);
    });
    add.addEventListener("click", function () { if (input.value.trim()) addFrom(input.value); input.focus(); });
    // Don't lose a half-typed skill when the form is saved.
    if (source.form) source.form.addEventListener("submit", function () { if (input.value.trim()) addFrom(input.value); });

    draw();
  }

  document.querySelectorAll("input[data-skills]").forEach(enhance);
})();
