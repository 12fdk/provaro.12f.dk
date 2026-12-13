/*
 * Umami event tracking: everything the data-umami-event attributes can't do.
 *
 * The same file runs on provaro.12f.dk and home-stories.12f.dk, so the event
 * names and properties are the same on both sites and can be compared. Keep the
 * copies identical; the per-site differences are the data-* attributes on the
 * <script> tag that loads this file.
 *
 * It only calls window.umami.track(). The tracker itself is loaded (or not) by
 * the production-hostname guard in the page head, so on localhost, in a preview,
 * with an ad blocker or with the ?umami=off opt-out this records nothing. It
 * sets no cookies, writes no storage and sends nothing anywhere itself. No
 * property holds anything about the reader: only which page, which language,
 * which link and how far down. Query strings are never recorded.
 *
 * Events (properties beyond `lang` and `page`, which every event carries):
 *   appstore-click   untagged App Store link        <store-prop>=untagged, area
 *   download         same-origin file link          file, area
 *   outbound-click   link to another site           host, url, area
 *   link-click       link within the site           to, area, section
 *   language-switch  a link in the language menu    from, to
 *   contact-click    mailto: / tel: link            method, area
 *   faq-open         a <details> opened (FAQ)       n, question
 *   video-play       a video with controls started  video
 *   form-use         first input in a form          form
 *   control-use      first use of a slider/toggle   control
 *   scroll-depth     50 % / 90 % of the page seen   depth
 *   engaged          30 s / 120 s visible           seconds
 *   print            the page is printed            -
 *   not-found        a 404 page was shown           path, from
 *
 * Elements that already carry data-umami-event (App Store buttons, downloads)
 * are left to Umami's own click handler; this only stamps `lang` and `page`
 * onto them at click time, before that handler reads the attributes.
 */
(function () {
  "use strict";
  var w = window, d = document;
  if (w.__umamiExtra) return;
  w.__umamiExtra = true;

  var me = d.currentScript;
  // Property name the site already uses for App Store click placement.
  var STORE_PROP = (me && me.getAttribute("data-store-prop")) || "placement";
  var FILE_RE = /\.(pdf|xlsx?|csv|docx?|zip|ics|txt)$/i;
  var STORE_RE = /(^|\.)apps\.apple\.com$|(^|\.)itunes\.apple\.com$/;

  var lang = (d.documentElement.getAttribute("lang") || "en").toLowerCase();
  // The page without its language prefix, so /de/move-in-report/ and
  // /move-in-report/ are the same `page` and `lang` tells them apart.
  var page = (function () {
    var segs = location.pathname.split("/");
    if (segs[1] && /^[a-z]{2}(-[a-z]{2,4})?$/i.test(segs[1]) && segs.length > 2) {
      segs.splice(1, 1);
    }
    return segs.join("/") || "/";
  })();

  // --- sending --------------------------------------------------------------
  // Events raised before the tracker has loaded wait for it (up to 15 s).
  var queue = [], waiting = false;
  function flush() {
    var u = w.umami;
    if (!u || typeof u.track !== "function") return false;
    while (queue.length) {
      var e = queue.shift();
      try { u.track(e[0], e[1]); } catch (err) { /* never break the page */ }
    }
    return true;
  }
  function track(name, data) {
    var props = { lang: lang, page: page };
    for (var k in data) if (Object.prototype.hasOwnProperty.call(data, k)) props[k] = clip(data[k], 200);
    queue.push([name, props]);
    if (flush() || waiting) return;
    waiting = true;
    var tries = 0;
    var t = setInterval(function () {
      if (flush() || ++tries > 30) { clearInterval(t); waiting = false; queue.length = 0; }
    }, 500);
  }
  function clip(v, n) {
    v = String(v == null ? "" : v).replace(/\s+/g, " ").trim();
    return v.length > n ? v.slice(0, n - 1) + "…" : v;
  }

  // --- where on the page ----------------------------------------------------
  function area(el) {
    var a = el.closest("[data-track-area]");
    if (a) return a.getAttribute("data-track-area");
    if (el.closest("footer")) return "footer";
    if (el.closest("nav.uses-crumbs, nav[aria-label='Breadcrumb'], nav[aria-label='breadcrumb']")) return "breadcrumb";
    if (el.closest(".site-header, nav")) return "nav";
    if (el.closest("aside")) return "aside";
    return "content";
  }
  var UTILITY = /^(section|prose|relative|absolute|sticky|block|hidden|group|container|grid|flex|hs-|on-|col-|row-|order-|[pm][trblxy]?-|w-|h-|max-|min-|gap-|bg-|text-|font-|border|rounded|z-|overflow|space-|items-|justify-|self-|mx-|my-|lg-|md-|sm-)/;
  function section(el) {
    var s = el.closest("section, article");
    if (!s) return "";
    if (s.id) return s.id;
    // The first class that names the section, not a utility class.
    var c = (s.getAttribute("class") || "").split(/\s+/).filter(function (x) {
      return x && !/[:\[\/]/.test(x) && !UTILITY.test(x);
    });
    return c[0] || s.tagName.toLowerCase();
  }

  // --- clicks ---------------------------------------------------------------
  // Capture on window: runs before Umami's capture listener on document.
  w.addEventListener("click", function (e) {
    var t = e.target;
    if (!t || !t.closest) return;

    var tagged = t.closest("[data-umami-event]");
    if (tagged) {
      if (!tagged.hasAttribute("data-umami-event-lang")) tagged.setAttribute("data-umami-event-lang", lang);
      if (!tagged.hasAttribute("data-umami-event-page")) tagged.setAttribute("data-umami-event-page", page);
      // Umami follows a tagged same-tab link itself (location.href = href),
      // which drops the `download` attribute and opens a PDF instead of saving
      // it. A new-tab target makes Umami leave the click to the browser, and a
      // same-origin download never actually opens the tab.
      if (tagged.tagName === "A" && tagged.hasAttribute("download") && !tagged.target) {
        tagged.target = "_blank";
      }
      return;
    }

    var a = t.closest("a[href]");
    if (!a || a.hasAttribute("data-track-bound")) return;
    var url;
    try { url = new URL(a.href, location.href); } catch (err) { return; }
    var where = area(a);

    if (url.protocol === "mailto:" || url.protocol === "tel:") {
      track("contact-click", { method: url.protocol === "mailto:" ? "email" : "phone", area: where });
      return;
    }
    if (!/^https?:$/.test(url.protocol)) return;

    if (STORE_RE.test(url.hostname)) {
      var p = { area: where };
      p[STORE_PROP] = "untagged";
      track("appstore-click", p);
      return;
    }
    if (url.hostname !== location.hostname) {
      track("outbound-click", { host: url.hostname, url: url.hostname + url.pathname, area: where });
      return;
    }
    if (FILE_RE.test(url.pathname)) {
      track("download", { file: url.pathname.split("/").pop(), area: where });
      return;
    }
    if (a.hasAttribute("hreflang") && a.closest("details, .lang-menu, [data-track-area='language']")) {
      if ((a.getAttribute("hreflang") || "").toLowerCase() !== lang) {
        track("language-switch", { from: lang, to: a.getAttribute("hreflang").toLowerCase() });
      }
      return;
    }
    var to = url.pathname === location.pathname && url.hash ? url.hash : url.pathname + url.hash;
    track("link-click", { to: to, area: where, section: section(a) });
  }, true);

  // --- FAQ: a <details> opened ------------------------------------------------
  var opened = typeof WeakSet === "function" ? new WeakSet() : null;
  d.addEventListener("toggle", function (e) {
    var el = e.target;
    if (!el || el.tagName !== "DETAILS" || !el.open) return;
    if (el.querySelector("a[hreflang]") || el.classList.contains("lang-pick") || el.classList.contains("dropdown")) return;
    if (opened) { if (opened.has(el)) return; opened.add(el); }
    var all = el.parentNode ? el.parentNode.querySelectorAll(":scope > details") : [];
    var n = Array.prototype.indexOf.call(all, el) + 1;
    var s = el.querySelector("summary");
    track("faq-open", { n: n || 1, question: s ? s.textContent : "" });
  }, true);

  // --- media and controls ---------------------------------------------------
  var seenOnce = {};
  function once(key) { if (seenOnce[key]) return false; seenOnce[key] = true; return true; }

  d.addEventListener("play", function (e) {
    var v = e.target;
    // Autoplaying, muted loops are decoration; only a reader pressing play counts.
    if (!v || v.tagName !== "VIDEO" || !v.hasAttribute("controls")) return;
    var src = v.currentSrc || v.getAttribute("src") || (v.querySelector("source") || {}).src || v.getAttribute("poster") || "video";
    var name = String(src).split("/").pop().split("?")[0];
    if (once("video:" + name)) track("video-play", { video: name });
  }, true);

  function onInput(e) {
    var el = e.target;
    if (!el || !/^(INPUT|SELECT|TEXTAREA)$/.test(el.tagName)) return;
    var form = el.closest("form");
    if (form) {
      var f = form.getAttribute("data-track-form") || form.getAttribute("data-calc") || form.id || form.getAttribute("name") || "form";
      if (once("form:" + f)) track("form-use", { form: f });
      return;
    }
    var c = el.getAttribute("data-track-control") || el.getAttribute("name") || el.id || el.type;
    if (once("control:" + c)) track("control-use", { control: c, section: section(el) });
  }
  d.addEventListener("change", onInput, true);
  d.addEventListener("input", onInput, true);

  // --- scroll depth ---------------------------------------------------------
  var depths = [50, 90], ticking = false;
  function measure() {
    ticking = false;
    var h = Math.max(d.documentElement.scrollHeight, d.body ? d.body.scrollHeight : 0);
    if (h <= w.innerHeight * 1.2) return; // nothing to scroll on a short page
    var seen = ((w.scrollY || w.pageYOffset) + w.innerHeight) / h * 100;
    while (depths.length && seen >= depths[0]) track("scroll-depth", { depth: String(depths.shift()) });
    if (!depths.length) w.removeEventListener("scroll", onScroll);
  }
  function onScroll() { if (!ticking) { ticking = true; requestAnimationFrame(measure); } }
  w.addEventListener("scroll", onScroll, { passive: true });

  // --- engaged time: seconds the tab was visible -----------------------------
  var marks = [30, 120], visible = 0;
  var timer = setInterval(function () {
    if (d.visibilityState !== "visible") return;
    visible++;
    if (visible >= marks[0]) track("engaged", { seconds: String(marks.shift()) });
    if (!marks.length) clearInterval(timer);
  }, 1000);

  // --- print ----------------------------------------------------------------
  w.addEventListener("beforeprint", function () { if (once("print")) track("print", {}); });

  // --- 404 ------------------------------------------------------------------
  function notFound() {
    if (!d.querySelector("[data-track-404]")) return;
    var r = "direct";
    try {
      if (d.referrer) {
        var ref = new URL(d.referrer);
        r = ref.hostname === location.hostname ? "internal:" + ref.pathname : ref.hostname;
      }
    } catch (err) { /* keep "direct" */ }
    track("not-found", { path: location.pathname, from: r });
  }
  if (d.readyState === "loading") d.addEventListener("DOMContentLoaded", notFound);
  else notFound();
})();
