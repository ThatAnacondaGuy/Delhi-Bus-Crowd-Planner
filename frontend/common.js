"use strict";
/* Shared pieces for the commuter screens (home, At my stop, planner): the level table, the evidence words, the DOM helper
   that only ever uses textContent, the language, the small "saved" store and a few pure helpers.
   The pure helpers are also exported for the node tests (module.exports) and never touch the page. */
(function () {
  // ---------------------------------------------------------------- copy shared by every screen

  // Word + dots + colour always travel together. These four colours are the only strong colours inside the cards.
  const LEVEL = {
    seats: { en: "No crowd seen", hi: "भीड़ नहीं दिखी", dots: "●○○", color: "#0f766e" },
    standing: { en: "Usually standing", hi: "आमतौर पर खड़े होकर जाना पड़ता है", dots: "●●○", color: "#b45309" },
    crowded: { en: "Usually crowded", hi: "आमतौर पर भारी भीड़", dots: "●●●", color: "#8f1d1d" },
    no_data: { en: "No data", hi: "जानकारी नहीं", dots: "○○○", color: "#5f6670" },
  };
  // the evidence word under a level; "many_tickets" is the older API spelling of "firm"
  const EVIDENCE = {
    firm: { en: "Seen often in tickets", hi: "टिकटों में अक्सर दिखा" },
    many_tickets: { en: "Seen often in tickets", hi: "टिकटों में अक्सर दिखा" },
    rough: { en: "Rough guess", hi: "अंदाज़ा (कम टिकट)" },
    none: { en: "No record", hi: "रिकॉर्ड नहीं" },
  };
  const NO_RECORD = {
    en: "No usable October record for this stretch at this hour.",
    hi: "इस हिस्से के लिए इस समय अक्टूबर का कोई काम का रिकॉर्ड नहीं है।",
  };
  const WOMEN_SENTENCE = "Women riding free and pass holders are not in this data, so buses can be fuller than shown.";
  const WOMEN_SENTENCE_HI = "मुफ़्त यात्रा करने वाली महिलाएँ और पास धारक इस डेटा में शामिल नहीं हैं, इसलिए बसें दिखाए गए से ज़्यादा भरी हो सकती हैं।";

  // ---------------------------------------------------------------- pure helpers

  // "578DOWN" and "578UP" are the two directions of route 578; the rider types 578
  function routeBase(route) {
    let r = String(route == null ? "" : route).toUpperCase().replace(/\s+/g, "");
    let prev;
    do { prev = r; r = r.replace(/[-_]?(UP|DOWN|STL)$/, ""); } while (r !== prev && r);
    return r;
  }

  // prefix match on the base number, suffixes ignored on both sides; an empty query matches everything
  function matchRoute(route, query) {
    const q = routeBase(query);
    if (!q) return true;
    return routeBase(route).startsWith(q);
  }

  // the row shows the first name before " / " ("Anand Vihar ISBT / Kaushambi" -> "Anand Vihar ISBT")
  function towardsShort(t) {
    return String(t == null ? "" : t).split(" / ")[0].trim();
  }

  // a band, never one number: {lo_min: 4, hi_min: 7} -> "4–7 min"
  function etaText(eta, lang) {
    if (!eta || !Number.isFinite(Number(eta.lo_min)) || !Number.isFinite(Number(eta.hi_min))) return "";
    const hi = lang === "hi";
    const lo = Math.max(0, Math.round(Number(eta.lo_min)));
    const up = Math.max(lo, Math.round(Number(eta.hi_min)));
    const unit = hi ? "मिनट" : "min";
    if (up <= 0) return hi ? "अभी" : "Now";
    if (lo === up) return `${lo} ${unit}`;
    return `${lo}–${up} ${unit}`;
  }

  function distText(m, lang) {
    const n = Number(m);
    if (m === null || m === undefined || !Number.isFinite(n)) return "";
    if (n >= 1000) return `${(n / 1000).toFixed(1)} km`;
    return `${Math.max(10, Math.round(n / 10) * 10)} ${lang === "hi" ? "मी" : "m"}`;
  }

  // distinct routes across the sides of one stop group
  function routeCount(group) {
    const seen = new Set();
    for (const s of (group && group.sides) || []) for (const r of s.routes || []) seen.add(routeBase(r));
    return seen.size;
  }

  // the level key a response may carry; anything unknown is shown as "no data", never as a level
  function levelKey(lv) { return LEVEL[lv] ? lv : "no_data"; }

  // ---------------------------------------------------------------- the DOM (browser only)

  const inPage = typeof document !== "undefined";

  function h(tag, cls, ...kids) {
    const el = document.createElement(tag);
    if (cls) el.className = cls;
    for (const k of kids) {
      if (k === null || k === undefined || k === false) continue;
      el.append(k instanceof Node ? k : document.createTextNode(String(k)));
    }
    return el;
  }

  const ICONS = {
    pin: "M12 2a7 7 0 0 0-7 7c0 5 7 13 7 13s7-8 7-13a7 7 0 0 0-7-7zm0 9.5A2.5 2.5 0 1 1 12 6.5a2.5 2.5 0 0 1 0 5z",
    route: "M6 3a3 3 0 0 0-1 5.8V15a4 4 0 0 0 4 4h4.2a3 3 0 1 0 0-2H9a2 2 0 0 1-2-2V8.8A3 3 0 0 0 6 3zm12 12a1 1 0 1 1 0 2 1 1 0 0 1 0-2z",
    star: "M12 2l2.9 6.3 6.9.8-5.1 4.7 1.4 6.8L12 17.2 5.9 20.6l1.4-6.8L2.2 9.1l6.9-.8z",
  };
  function icon(name) {
    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("width", "28");
    svg.setAttribute("height", "28");
    svg.setAttribute("aria-hidden", "true");
    svg.setAttribute("focusable", "false");
    const p = document.createElementNS(ns, "path");
    p.setAttribute("d", ICONS[name] || ICONS.pin);
    p.setAttribute("fill", "currentColor");
    svg.append(p);
    return svg;
  }

  // ---------------------------------------------------------------- language

  const ui = { lang: "en", listeners: [] };
  function pick(o) { return o[ui.lang] || o.en; }
  function onLang(fn) { ui.listeners.push(fn); }
  function setLang(lang) {
    ui.lang = lang === "hi" ? "hi" : "en";
    for (const fn of ui.listeners) fn(ui.lang);
  }

  // one level chip: dots (decoration), the word (the meaning), then the evidence word beside it
  function chip(lv, extraClass) {
    const k = levelKey(lv);
    const L = LEVEL[k];
    const dots = h("span", "dots", L.dots);
    dots.setAttribute("aria-hidden", "true");
    return h("span", `chip lvl-${k}${extraClass ? " " + extraClass : ""}`, dots, h("span", "", pick(L)));
  }

  // ---------------------------------------------------------------- saved: recent stops and trips, in localStorage, ids and names only

  const SAVED_KEY = "saved.v1";
  const SAVED_MAX = 8;
  function readSaved() {
    try {
      const v = JSON.parse(localStorage.getItem(SAVED_KEY) || "null");
      if (v && Array.isArray(v.stops) && Array.isArray(v.trips)) return v;
    } catch (e) { /* private mode or bad value: start empty */ }
    return { stops: [], trips: [] };
  }
  function writeSaved(v) {
    try { localStorage.setItem(SAVED_KEY, JSON.stringify(v)); } catch (e) { /* private mode: fine */ }
  }
  function saveStop(stop) {
    if (!stop || !stop.stop_id) return;
    const v = readSaved();
    const rec = { stop_id: String(stop.stop_id), name: String(stop.name || ""), towards: (stop.towards || []).slice(0, 2).map(String) };
    v.stops = [rec, ...v.stops.filter((s) => s.stop_id !== rec.stop_id)].slice(0, SAVED_MAX);
    writeSaved(v);
  }
  function saveTrip(q) {
    if (!q || !q.from || !q.to) return;
    const v = readSaved();
    const rec = { from: String(q.from), to: String(q.to), depart: String(q.depart || ""), day: q.day === "weekend" ? "weekend" : "weekday" };
    const same = (t) => t.from === rec.from && t.to === rec.to && t.depart === rec.depart && t.day === rec.day;
    v.trips = [rec, ...v.trips.filter((t) => !same(t))].slice(0, SAVED_MAX);
    writeSaved(v);
  }
  function clearSaved() { writeSaved({ stops: [], trips: [] }); }

  const pure = { routeBase, matchRoute, towardsShort, etaText, distText, routeCount, levelKey, LEVEL, EVIDENCE };
  if (typeof module !== "undefined" && module.exports) module.exports = pure;
  if (inPage) {
    window.CrowdUI = Object.assign({
      h, icon, chip, pick, onLang, setLang, ui, NO_RECORD, WOMEN_SENTENCE, WOMEN_SENTENCE_HI,
      readSaved, saveStop, saveTrip, clearSaved, screens: {},
      // app.js fills these in
      openSheet: null,
    }, pure);
  }
})();
