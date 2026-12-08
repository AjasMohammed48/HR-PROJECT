/* Share a job: the phone's own share sheet where available, otherwise a menu of apps. */
(function () {
  "use strict";
  var ICON = {
    whatsapp: '<path d="M3.5 20.5 5 16a8.5 8.5 0 1 1 3 3z"/><path d="M9 9.5c.4 2 2.2 4 4.5 4.8l1-1.1 2 .9-.3 1.5c-3.6.6-7.7-3.5-7.2-7.2L10.5 8l.9 2-1.1 1"/>',
    linkedin: '<rect x="3.5" y="3.5" width="17" height="17" rx="3"/><path d="M8 10.5V16M8 7.8v.01M11.5 16v-3.2a2.3 2.3 0 0 1 4.6 0V16M11.5 10.5V16"/>',
    facebook: '<path d="M14 8h3V4h-3a4 4 0 0 0-4 4v3H7v4h3v6h4v-6h3l1-4h-4V8.5a.5.5 0 0 1 .5-.5z"/>',
    x: '<path d="M4 4l16 16M20 4 4 20"/>',
    telegram: '<path d="m21 4-18 7 6 2 2 6 3-4 5 4z"/><path d="m9 13 9-6"/>',
    email: '<rect x="3" y="5" width="18" height="14" rx="2.5"/><path d="m4 7 8 6 8-6"/>',
    copy: '<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V6a2 2 0 0 1 2-2h8"/>',
    more: '<circle cx="5" cy="12" r="1.4"/><circle cx="12" cy="12" r="1.4"/><circle cx="19" cy="12" r="1.4"/>'
  };
  function svg(name) {
    return '<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">' + ICON[name] + "</svg>";
  }
  var e = encodeURIComponent;
  function targets(d) {
    var both = d.text + " " + d.url;
    return [
      ["whatsapp", "WhatsApp", "https://wa.me/?text=" + e(both)],
      ["linkedin", "LinkedIn", "https://www.linkedin.com/sharing/share-offsite/?url=" + e(d.url)],
      ["facebook", "Facebook", "https://www.facebook.com/sharer/sharer.php?u=" + e(d.url)],
      ["x", "X (Twitter)", "https://twitter.com/intent/tweet?text=" + e(d.text) + "&url=" + e(d.url)],
      ["telegram", "Telegram", "https://t.me/share/url?url=" + e(d.url) + "&text=" + e(d.text)],
      ["email", "Email", "mailto:?subject=" + e(d.title) + "&body=" + e(d.text + "\n" + d.url)]
    ];
  }

  var menu = null, opener = null;
  function closeMenu() {
    if (!menu) return;
    menu.remove(); menu = null;
    if (opener) { opener.setAttribute("aria-expanded", "false"); opener.focus(); opener = null; }
  }

  function openMenu(btn, d) {
    closeMenu();
    opener = btn;
    menu = document.createElement("div");
    menu.className = "share-menu";
    menu.setAttribute("role", "menu");
    menu.setAttribute("aria-label", "Share this job");
    var html = '<p class="share-menu__title">Share this job</p>';
    targets(d).forEach(function (t) {
      html += '<a role="menuitem" class="share-menu__item share-menu__item--' + t[0] + '" href="' + t[2] + '"' +
        (t[0] === "email" ? "" : ' target="_blank" rel="noopener"') + ">" + svg(t[0]) + "<span>" + t[1] + "</span></a>";
    });
    html += '<button type="button" role="menuitem" class="share-menu__item share-menu__item--copy" data-share-copy>' + svg("copy") + "<span>Copy link</span></button>";
    if (navigator.share) html += '<button type="button" role="menuitem" class="share-menu__item" data-share-native>' + svg("more") + "<span>More apps</span></button>";
    menu.innerHTML = html;
    document.body.appendChild(menu);
    // place under the button, kept on screen
    var r = btn.getBoundingClientRect(), mw = menu.offsetWidth, mh = menu.offsetHeight;
    var left = Math.min(Math.max(8, r.right - mw), window.innerWidth - mw - 8);
    var top = r.bottom + 8;
    if (top + mh > window.innerHeight - 8) top = Math.max(8, r.top - mh - 8);
    menu.style.left = left + window.scrollX + "px";
    menu.style.top = top + window.scrollY + "px";
    btn.setAttribute("aria-expanded", "true");

    var items = Array.prototype.slice.call(menu.querySelectorAll("[role=menuitem]"));
    items[0].focus();
    menu.addEventListener("keydown", function (ev) {
      var i = items.indexOf(document.activeElement);
      if (ev.key === "Escape") { ev.preventDefault(); closeMenu(); }
      else if (ev.key === "ArrowDown") { ev.preventDefault(); items[(i + 1) % items.length].focus(); }
      else if (ev.key === "ArrowUp") { ev.preventDefault(); items[(i - 1 + items.length) % items.length].focus(); }
      else if (ev.key === "Tab") { closeMenu(); }
    });
    menu.addEventListener("click", function (ev) {
      var copy = ev.target.closest("[data-share-copy]"), native = ev.target.closest("[data-share-native]");
      if (copy) {
        var done = function () { if (window.toast) window.toast("Link copied. Paste it anywhere to share the job.", "success"); };
        if (navigator.clipboard && window.isSecureContext) navigator.clipboard.writeText(d.url).then(done, function () { window.prompt("Copy this link:", d.url); });
        else window.prompt("Copy this link:", d.url);
        closeMenu();
      } else if (native) {
        closeMenu();
        navigator.share({ title: d.title, text: d.text, url: d.url }).catch(function () {});
      } else if (ev.target.closest("a")) {
        setTimeout(closeMenu, 0);
      }
    });
  }

  document.addEventListener("click", function (ev) {
    var btn = ev.target.closest && ev.target.closest("[data-share]");
    if (!btn) {
      if (menu && !menu.contains(ev.target)) closeMenu();
      return;
    }
    ev.preventDefault();
    ev.stopPropagation();
    if (menu && opener === btn) { closeMenu(); return; }
    var d = { url: btn.dataset.url, title: btn.dataset.title, text: btn.dataset.text };
    // Phones and tablets: use the device's own share sheet.
    var touch = window.matchMedia && window.matchMedia("(pointer: coarse)").matches;
    if (navigator.share && touch) {
      navigator.share({ title: d.title, text: d.text, url: d.url }).catch(function () {});
      return;
    }
    openMenu(btn, d);
  });
  // Close on real width changes only (phones resize height when the address bar hides).
  var lastW = window.innerWidth;
  window.addEventListener("resize", function () { if (window.innerWidth !== lastW) { lastW = window.innerWidth; closeMenu(); } });
})();
