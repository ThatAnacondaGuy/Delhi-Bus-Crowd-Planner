"use strict";
/* "At my stop": three ways in (near me, search a stop, a bus number), which side of the road, then the next buses
   with a band of minutes (live) or a clock time (timetable), the usual crowding on the ride from here and how sure
   we are. Every string from the API goes in with textContent (the h() helper), never as markup.

   API (see the build brief):
     GET /v1/stops/near?lat=&lon=&limit=3      GET /v1/stops/search?q=
     GET /v1/stops/{stop_id}/next?at=HH:MM&day=weekday|weekend   (at and day default to now) */
(function () {
  const UI = window.CrowdUI;
  if (!UI) return;
  const CD = window.CrowdData || { static: false, fetch: window.fetch.bind(window) };
  const api = CD.fetch;
  const { h, chip, icon, etaText, distText, routeCount, towardsShort, matchRoute } = UI;

  const POLL_MS = 20000;          // the server reads the feed at most every 20 s, so asking faster gains nothing
  const STALE_AFTER_S = 60;       // a list we fetched more than a minute ago is shown grey
  const TAP_GUARD_MS = 1200;      // never re-order the list in the second before a tap
  const FIRST_N = 5;

  const T = {
    entryTitle: { en: "Find your stop", hi: "अपना स्टॉप चुनें" },
    tabNear: { en: "Near me", hi: "मेरे पास" },
    tabSearch: { en: "Search a stop", hi: "स्टॉप खोजें" },
    tabBus: { en: "Bus number", hi: "बस नंबर" },
    waysLabel: { en: "Three ways to find your stop", hi: "स्टॉप ढूँढने के तीन तरीके" },
    useLoc: { en: "Use my location", hi: "मेरी लोकेशन इस्तेमाल करें" },
    locNote: { en: "Your position is used once, to find the nearest stops.", hi: "आपकी लोकेशन सिर्फ़ पास के स्टॉप ढूँढने के लिए एक बार इस्तेमाल होती है।" },
    locWait: { en: "Finding your position…", hi: "लोकेशन ढूँढ रहे हैं…" },
    locDenied: { en: "Location is off. Search for your stop instead.", hi: "लोकेशन बंद है। इसके बजाय स्टॉप खोजें।" },
    locFail: { en: "Could not get your position. Search for your stop instead.", hi: "आपकी लोकेशन नहीं मिली। इसके बजाय स्टॉप खोजें।" },
    searchLabel: { en: "Stop name", hi: "स्टॉप का नाम" },
    searchHint: { en: "Type at least 2 letters.", hi: "कम से कम 2 अक्षर लिखें।" },
    searching: { en: "Searching…", hi: "खोज रहे हैं…" },
    noStops: { en: "No stop matches that.", hi: "इस नाम का कोई स्टॉप नहीं मिला।" },
    busLabel: { en: "Bus number", hi: "बस नंबर" },
    busHint: { en: "Type the number, like 578. UP and DOWN do not matter. Its stops will show up to pick from.", hi: "नंबर लिखें, जैसे 578। UP या DOWN लिखना ज़रूरी नहीं। उसके स्टॉप चुनने के लिए दिखेंगे।" },
    routeWait: { en: "Looking up this bus…", hi: "यह बस ढूँढ रहे हैं…" },
    routeNone: { en: "No bus with that number was found.", hi: "इस नंबर की कोई बस नहीं मिली।" },
    routeDidYou: { en: "Did you mean:", hi: "क्या आपका मतलब है:" },
    routePick: { en: "Tap your stop on this bus", hi: "इस बस पर अपना स्टॉप दबाएँ" },
    routeFind: { en: "Find a stop on this route", hi: "इस रूट पर स्टॉप खोजें" },
    routeDirs: { en: "Direction", hi: "दिशा" },
    routeLast: { en: "last stop", hi: "आख़िरी स्टॉप" },
    routeNoStop: { en: "No stop on this route matches that.", hi: "इस रूट का कोई स्टॉप इससे मेल नहीं खाता।" },
    whereTitle: { en: "Where to?", hi: "कहाँ जाना है?" },
    whereNote: { en: "Places one bus reaches from here; some run only a few times a day. Tap one to plan the trip.", hi: "यहाँ से एक बस में पहुँचने की जगहें; कुछ बसें दिन में बस कुछ ही बार चलती हैं। यात्रा की योजना देखने के लिए दबाएँ।" },
    busNext: { en: "Next: pick my stop", hi: "आगे: मेरा स्टॉप चुनें" },
    busBad: { en: "Type a bus number first.", hi: "पहले बस नंबर लिखें।" },
    busPicked: { en: "Now pick your stop", hi: "अब अपना स्टॉप चुनें" },
    busClear: { en: "Clear", hi: "हटाएँ" },
    recent: { en: "Recent stops", hi: "हाल के स्टॉप" },
    recentNote: { en: "Saved only on this phone: the stop name and id.", hi: "सिर्फ़ इस फ़ोन में सहेजा गया: स्टॉप का नाम और आईडी।" },
    whichSide: { en: "Which side are you on?", hi: "आप किस तरफ़ खड़े हैं?" },
    sideHint: { en: "Pick the side whose buses go the way you want to travel.", hi: "वह तरफ़ चुनें जिसकी बसें आपकी दिशा में जाती हैं।" },
    back: { en: "Back", hi: "वापस" },
    liveNow: { en: "Live now", hi: "अभी चल रही" },
    timetable: { en: "Timetable", hi: "समय-सारणी" },
    ttShort: { en: "timetable", hi: "समय-सारणी" },
    ttNote: { en: "Not live: these are the scheduled times.", hi: "लाइव नहीं: ये तय समय हैं।" },
    showAll: { en: "Show all", hi: "सभी देखें" },
    showFewer: { en: "Show fewer", hi: "कम दिखाएँ" },
    filterLabel: { en: "Filter by bus number", hi: "बस नंबर से छाँटें" },
    noMatch: { en: "No bus matches that number.", hi: "इस नंबर की कोई बस नहीं मिली।" },
    showEvery: { en: "Show all buses", hi: "सभी बसें दिखाएँ" },
    noRows: { en: "No buses are listed for this stop at this time.", hi: "इस समय इस स्टॉप के लिए कोई बस सूचीबद्ध नहीं है।" },
    changeStop: { en: "Change stop", hi: "स्टॉप बदलें" },
    changeSide: { en: "Change side", hi: "तरफ़ बदलें" },
    planFrom: { en: "Plan a trip from here", hi: "यहाँ से यात्रा की योजना" },
    howSure: { en: "How sure", hi: "कितना पक्का" },
    nextStops: { en: "Next stops", hi: "अगले स्टॉप" },
    liveCredit: { en: "Live positions: Delhi Open Transit Data", hi: "लाइव लोकेशन: Delhi Open Transit Data" },
    retry: { en: "Try again", hi: "फिर कोशिश करें" },
    loading: { en: "Loading buses…", hi: "बसें ढूँढ रहे हैं…" },
    netDown: { en: "Cannot reach the app. Showing the last list.", hi: "ऐप तक नहीं पहुँच पा रहे। आख़िरी सूची दिख रही है।" },
    noFirst: { en: "Could not load this stop. Check your connection and try again.", hi: "यह स्टॉप लोड नहीं हो सका। कनेक्शन जाँचकर दोबारा कोशिश करें।" },
    notFound: { en: "We do not know that stop.", hi: "यह स्टॉप हमारे पास नहीं है।" },
    replayGroup: { en: "Replay", hi: "रीप्ले" },
    replayShort: { en: "replay", hi: "रीप्ले" },
    replayNote: { en: "Not live: these buses were recorded on that day, at this time of day.", hi: "लाइव नहीं: ये बसें उसी दिन, इसी समय पर रिकॉर्ड की गई थीं।" },
    osmCredit: { en: "Nearby places: © OpenStreetMap contributors (ODbL). Places that are close by, not the reason for the crowd.", hi: "आसपास की जगहें: © OpenStreetMap योगदानकर्ता (ODbL)। ये पास की जगहें हैं, भीड़ की वजह नहीं।" },
    replayCredit: { en: "Recorded positions: Delhi Open Transit Data", hi: "रिकॉर्ड की गई लोकेशन: Delhi Open Transit Data" },
    offlineLive: { en: "Live feed is off. Showing the timetable.", hi: "लाइव फ़ीड बंद है। समय-सारणी दिख रही है।" },
    demoOnly: {
      en: "This web demo has the trip planner only. At my stop runs from the code, with live buses.",
      hi: "यह वेब डेमो सिर्फ़ यात्रा योजना दिखाता है। \"मेरे स्टॉप पर\" कोड से चलता है, लाइव बसों के साथ।",
    },
    demoPlan: { en: "Open the trip planner", hi: "यात्रा योजना खोलें" },
    pinnedGroup: { en: "Pinned", hi: "पिन की गई" },
    pin: { en: "Pin", hi: "पिन करें" },
    unpin: { en: "Unpin", hi: "पिन हटाएँ" },
    rrTitle: { en: "Rider reports (not in the model)", hi: "सवारियों की रिपोर्ट (मॉडल में शामिल नहीं)" },
    rrAsk: { en: "Tap how this bus is right now:", hi: "इस बस में अभी कैसा है, दबाकर बताएँ:" },
    rrNote: { en: "Anonymous, one tap. Not used in the crowding levels above.", hi: "गुमनाम, एक टैप। ऊपर के भीड़ स्तरों में इस्तेमाल नहीं होती।" },
    rrWait: { en: "Loading reports…", hi: "रिपोर्ट आ रही हैं…" },
    rrSending: { en: "Sending…", hi: "भेज रहे हैं…" },
    rrThanks: { en: "Thanks, your report was added.", hi: "धन्यवाद, आपकी रिपोर्ट जुड़ गई।" },
    rrToday: { en: "today", hi: "आज" },
    rrLimit: { en: "Too many reports from this phone. Try again later.", hi: "इस फ़ोन से बहुत रिपोर्टें आ गईं। बाद में कोशिश करें।" },
    rrFail: { en: "Could not send. Try again.", hi: "भेज नहीं सके। फिर कोशिश करें।" },
  };
  const tx = (k) => UI.pick(T[k]);
  const hi = () => UI.ui.lang === "hi";

  function towardsLine(t) { return hi() ? `${t} की ओर` : `Towards ${t}`; }
  function routesN(n) { return hi() ? `${n} रूट` : `${n} ${n === 1 ? "route" : "routes"}`; }
  function secAgo(n) { return hi() ? `${n} सेकंड पहले` : `${n} s ago`; }
  function minAgo(n) { return hi() ? `${n} मिनट पहले` : `${n} min ago`; }
  function agoText(sec) { return sec < 90 ? secAgo(Math.max(0, Math.round(sec))) : minAgo(Math.round(sec / 60)); }

  // ---------------------------------------------------------------- state

  const S = {
    tab: "near", route: "", q: "", busQ: "", near: null, found: null, pickGroup: null, group: null,
    stopId: null, data: null, lastOk: 0, net: "ok", error: null, filter: "", open: new Set(), more: { live: false, timetable: false },
    tt: null, routeRes: null, routeDir: 0, routeFilter: "", where: null, whereFor: null, pins: [], rr: new Map(), rrP: new Map(), reported: new Map(), offlineAt: null, req: 0, qreq: 0, timer: null, tick: null, lastTap: 0, placeFor: null, placeName: null, visible: false, saved: null,
  };
  let root = null;
  let ui = null;        // handles to the list frame

  const rootEl = () => root || (root = document.getElementById("stop-root"));
  const clock = () => { try { const p = new URLSearchParams(location.search); return { at: p.get("at"), day: p.get("day") }; } catch (e) { return {}; } };

  // ---------------------------------------------------------------- small widgets

  function letterKeys(input, onChange) {
    const row = h("div", "letterkeys");
    row.setAttribute("role", "group");
    row.setAttribute("aria-label", hi() ? "अक्षर" : "Letters");
    for (const k of ["A", "B", "D-", "E"]) {
      const b = h("button", "lkey", k);
      b.type = "button";
      b.addEventListener("click", () => { input.value = (input.value + k).slice(0, 12); input.focus(); onChange(); });
      row.append(b);
    }
    return row;
  }

  function busInput(id, value, onChange) {
    const input = h("input", "input");
    input.id = id;
    input.type = "text";
    input.inputMode = "numeric";
    input.autocomplete = "off";
    input.autocapitalize = "characters";
    input.maxLength = 12;
    input.value = value || "";
    input.addEventListener("input", onChange);
    return input;
  }

  function field(label, id, input, hint) {
    const lab = h("label", "field", h("span", "", label), input);
    lab.htmlFor = id;
    return h("div", "fieldwrap", lab, hint ? h("p", "hint", hint) : null);
  }

  function notice(text, cls) {
    const p = h("p", "notice" + (cls ? " " + cls : ""), text);
    return p;
  }

  // ---------------------------------------------------------------- entry: find your stop

  function groupButton(g) {
    const n = routeCount(g);
    const d = distText(g.distance_m, UI.ui.lang);
    const sub = [d, n ? routesN(n) : ""].filter(Boolean).join(" · ");
    const b = h("button", "group-btn", h("span", "group-icon", icon("pin")), h("span", "group-text", h("span", "group-name", UI.pickStr(g.name || "", g.name_hi, UI.ui.lang)), sub ? h("span", "group-sub", sub) : null));
    b.type = "button";
    b.addEventListener("click", () => pickGroup(g));
    return h("li", "", b);
  }

  function paintGroups(box, groups, emptyText) {
    if (!groups) { box.replaceChildren(); return; }
    if (!groups.length) { box.replaceChildren(notice(emptyText)); return; }
    const ul = h("ul", "groups");
    for (const g of groups) ul.append(groupButton(g));
    box.replaceChildren(ul);
  }

  function pickGroup(g) {
    S.group = g;
    const sides = g.sides || [];
    if (sides.length <= 1) {
      if (!sides.length) return;
      go(sides[0].stop_id);
      return;
    }
    S.pickGroup = g;
    render();
    focusTitle();
  }

  function go(stopId) {
    S.filter = S.route || "";
    S.pickGroup = null;
    location.hash = "#/stop/" + encodeURIComponent(stopId);
  }

  function focusTitle() { const t = document.getElementById("stop-title"); if (t) t.focus({ preventScroll: true }); }

  async function useLocation(box, btn) {
    if (!navigator.geolocation) { box.replaceChildren(notice(tx("locFail"))); return; }
    btn.disabled = true;
    box.replaceChildren(notice(tx("locWait")));
    navigator.geolocation.getCurrentPosition(async (pos) => {
      const id = ++S.qreq;
      try {
        const p = new URLSearchParams({ lat: pos.coords.latitude.toFixed(5), lon: pos.coords.longitude.toFixed(5), limit: "3" });
        const res = await api("/v1/stops/near?" + p.toString());
        if (id !== S.qreq) return;
        if (!res.ok) throw new Error(String(res.status));
        S.near = (await res.json()).stops || [];
        paintGroups(box, S.near, tx("noStops"));
      } catch (e) {
        box.replaceChildren(notice(tx("noFirst")));
      } finally { btn.disabled = false; }
    }, (err) => {
      btn.disabled = false;
      box.replaceChildren(notice(err && err.code === 1 ? tx("locDenied") : tx("locFail")));
    }, { enableHighAccuracy: false, timeout: 10000, maximumAge: 60000 });
  }

  let searchTimer = null;
  function onSearch(input, box) {
    clearTimeout(searchTimer);
    S.q = input.value;
    const q = input.value.trim();
    if (q.length < 2) { S.found = null; paintGroups(box, null); return; }
    searchTimer = setTimeout(async () => {
      const id = ++S.qreq;
      box.replaceChildren(notice(tx("searching")));
      try {
        const res = await api("/v1/stops/search?" + new URLSearchParams({ q }).toString());
        if (id !== S.qreq) return;
        if (!res.ok) throw new Error(String(res.status));
        S.found = (await res.json()).stops || [];
        paintGroups(box, S.found, tx("noStops"));
      } catch (e) {
        if (id === S.qreq) box.replaceChildren(notice(tx("noFirst")));
      }
    }, 250);
  }

  function recentBlock() {
    const stops = UI.readSaved().stops.slice(0, 3);
    if (!stops.length) return null;
    const ul = h("ul", "groups");
    for (const s of stops) {
      const b = h("button", "group-btn", h("span", "group-icon", icon("star")), h("span", "group-text", h("span", "group-name", s.name || s.stop_id),
        s.towards && s.towards.length ? h("span", "group-sub", towardsLine(towardsShort(s.towards[0]))) : null));
      b.type = "button";
      b.addEventListener("click", () => { S.group = null; go(s.stop_id); });
      ul.append(h("li", "", b));
    }
    return h("section", "recent", h("h3", "sub-h", tx("recent")), ul, h("p", "hint", tx("recentNote")));
  }

  function buildEntry() {
    const wrap = h("div", "stop-entry");
    if (S.route) {
      const clear = h("button", "linkbtn", tx("busClear"));
      clear.type = "button";
      clear.addEventListener("click", () => { S.route = ""; S.busQ = ""; render(); });
      wrap.append(h("div", "route-chosen", h("span", "route-pill", S.route), h("span", "route-chosen-text", tx("busPicked")), clear));
    }
    wrap.append(h("h3", "sub-h", tx("entryTitle")));

    const tabs = h("div", "tabs");
    tabs.setAttribute("role", "group");
    tabs.setAttribute("aria-label", tx("waysLabel"));
    const panels = {};
    const names = [["near", "tabNear"], ["search", "tabSearch"], ["bus", "tabBus"]];
    const buttons = {};
    for (const [key, label] of names) {
      const b = h("button", "tab", tx(label));
      b.type = "button";
      b.setAttribute("aria-pressed", String(S.tab === key));
      b.addEventListener("click", () => {
        S.tab = key;
        for (const [k2] of names) { buttons[k2].setAttribute("aria-pressed", String(k2 === key)); panels[k2].hidden = k2 !== key; }
      });
      buttons[key] = b;
      tabs.append(b);
    }
    wrap.append(tabs);

    // near me
    const nearBox = h("div", "results-box");
    const locBtn = h("button", "primary big", tx("useLoc"));
    locBtn.type = "button";
    locBtn.addEventListener("click", () => useLocation(nearBox, locBtn));
    panels.near = h("div", "panel", locBtn, h("p", "hint", tx("locNote")), nearBox);
    if (S.near) paintGroups(nearBox, S.near, tx("noStops"));

    // search
    const searchBox = h("div", "results-box");
    const sInput = h("input", "input");
    sInput.id = "stop-q";
    sInput.type = "search";
    sInput.autocomplete = "off";
    sInput.maxLength = 80;
    sInput.value = S.q;
    sInput.addEventListener("input", () => onSearch(sInput, searchBox));
    panels.search = h("div", "panel", field(tx("searchLabel"), "stop-q", sInput, tx("searchHint")), searchBox);
    if (S.found && S.q.trim().length >= 2) paintGroups(searchBox, S.found, tx("noStops"));

    // bus number: type it, its stops appear (both directions), tap yours
    const bMsg = h("div", "results-box");
    const bInput = busInput("bus-q", S.busQ, () => { S.busQ = bInput.value; onBus(bInput, bMsg); });
    const next = h("button", "primary big", tx("busNext"));
    next.type = "button";
    next.addEventListener("click", () => {
      const v = bInput.value.trim();
      if (!/^[0-9A-Za-z][0-9A-Za-z\- ]{0,11}$/.test(v)) { bMsg.replaceChildren(notice(tx("busBad"))); bInput.focus(); return; }
      S.route = v.toUpperCase();
      S.tab = "near";
      render();
    });
    panels.bus = h("div", "panel", field(tx("busLabel"), "bus-q", bInput, tx("busHint")), letterKeys(bInput, () => { S.busQ = bInput.value; onBus(bInput, bMsg); }), bMsg, next);
    if (S.routeRes && S.busQ.trim()) paintRoute(bMsg);

    for (const [key] of names) { panels[key].hidden = S.tab !== key; wrap.append(panels[key]); }
    const rec = recentBlock();
    if (rec) wrap.append(rec);
    return wrap;
  }

  // ---------------------------------------------------------------- a bus number: its stops, to pick yours from

  const BUS_RE = /^[0-9A-Za-z][0-9A-Za-z\- ]{0,11}$/;
  let busTimer = null;

  function onBus(input, box) {
    clearTimeout(busTimer);
    const v = input.value.trim();
    ++S.qreq;                                               // an older answer must not land on newer typing
    if (!BUS_RE.test(v)) { S.routeRes = null; box.replaceChildren(); return; }
    busTimer = setTimeout(() => loadRoute(v, input, box), 350);
  }

  async function loadRoute(v, input, box) {
    const id = ++S.qreq;
    box.replaceChildren(notice(tx("routeWait")));
    try {
      const res = await api("/v1/routes/" + encodeURIComponent(v) + "/stops");
      if (id !== S.qreq) return;
      if (res.status === 404) {
        const body = await res.json().catch(() => ({}));
        S.routeRes = null;
        paintRouteNone(box, Array.isArray(body.similar) ? body.similar : [], input);
        return;
      }
      if (!res.ok) throw new Error(String(res.status));
      S.routeRes = await res.json();
      S.routeDir = 0;
      S.routeFilter = "";
      paintRoute(box);
    } catch (e) {
      if (id === S.qreq) box.replaceChildren(notice(tx("noFirst")));
    }
  }

  function paintRouteNone(box, similar, input) {
    const kids = [notice(tx("routeNone"))];
    if (similar.length) {
      const row = h("div", "rsimilar");
      row.append(h("span", "", tx("routeDidYou")));
      for (const k of similar.slice(0, 6)) {
        const b = h("button", "lkey", String(k));
        b.type = "button";
        b.addEventListener("click", () => { input.value = String(k); S.busQ = input.value; input.focus(); onBus(input, box); });
        row.append(b);
      }
      kids.push(row);
    }
    box.replaceChildren(...kids);
  }

  function paintRoute(box) {
    const r = S.routeRes;
    const dirs = (r && r.routes) || [];
    if (!dirs.length) { box.replaceChildren(); return; }
    const sel = Math.max(0, Math.min(S.routeDir, dirs.length - 1));
    const kids = [h("h4", "sub-h", `${tx("routePick")} · ${r.route}`)];
    if (dirs.length > 1) {
      const row = h("div", "rdirs");
      row.setAttribute("role", "group");
      row.setAttribute("aria-label", tx("routeDirs"));
      dirs.forEach((d, i) => {
        const b = h("button", "rdir", towardsLine(towardsShort(d.towards)), h("small", "", d.route));
        b.type = "button";
        b.setAttribute("aria-pressed", String(i === sel));
        b.addEventListener("click", () => { S.routeDir = i; S.routeFilter = ""; paintRoute(box); });
        row.append(b);
      });
      kids.push(row);
    } else {
      kids.push(h("p", "hint", `${dirs[0].route} · ${towardsLine(towardsShort(dirs[0].towards))}`));
    }
    const list = h("ul", "rstops");
    const f = h("input", "input");
    f.type = "search";
    f.autocomplete = "off";
    f.maxLength = 40;
    f.value = S.routeFilter;
    f.placeholder = tx("routeFind");
    f.setAttribute("aria-label", tx("routeFind"));
    const fill = () => {
      const q = S.routeFilter.trim().toLowerCase();
      const shown = dirs[sel].stops.filter((s) => !q || String(s.name).toLowerCase().includes(q));
      if (!shown.length) { list.replaceChildren(h("li", "", notice(tx("routeNoStop")))); return; }
      list.replaceChildren(...shown.map((s) => routeStopItem(r.route, s)));
    };
    f.addEventListener("input", () => { S.routeFilter = f.value; fill(); });
    fill();
    kids.push(f, list);
    box.replaceChildren(...kids);
  }

  function routeStopItem(route, s) {
    const num = h("span", "rstop-n", String(s.seq));
    if (!s.can_board) return h("li", "rstop rstop--last", num, h("span", "rstop-name", s.name), h("small", "", tx("routeLast")));
    const b = h("button", "rstop-btn", num, h("span", "rstop-name", s.name));
    b.type = "button";
    b.addEventListener("click", () => { S.route = route; S.group = null; S.pickGroup = null; go(s.stop_id); });
    return h("li", "rstop", b);
  }

  function buildSides() {
    const g = S.pickGroup;
    const wrap = h("div", "stop-sides");
    const back = h("button", "linkbtn", `‹ ${tx("back")}`);
    back.type = "button";
    back.addEventListener("click", () => { S.pickGroup = null; render(); });
    wrap.append(back, h("h3", "side-q", tx("whichSide")), h("p", "hint", `${UI.pickStr(g.name || "", g.name_hi, UI.ui.lang)} · ${tx("sideHint")}`));
    const ul = h("ul", "groups sides");
    for (const side of g.sides || []) {
      const names = (side.towards || []).slice(0, 2).map(towardsShort).filter(Boolean);
      const label = names.length ? towardsLine(names.join(" / ")) : side.stop_id;
      const rs = (side.routes || []).slice(0, 4).join(", ");
      const b = h("button", "group-btn side-btn", h("span", "group-icon", icon("route")), h("span", "group-text", h("span", "group-name", label),
        h("span", "group-sub", [routesN(new Set((side.routes || []).map(UI.routeBase)).size), rs].filter(Boolean).join(" · "))));
      b.type = "button";
      b.addEventListener("click", () => go(side.stop_id));
      ul.append(h("li", "", b));
    }
    wrap.append(ul);
    return wrap;
  }

  // ---------------------------------------------------------------- the list: next buses at one stop

  const rowKey = (r) => `${r.route_id || r.route}|${r.source}|${towardsShort(r.towards)}`;

  function levelBlock(r) {
    const noRecord = r.level === "no_data" || r.evidence === "none" || !UI.LEVEL[r.level];
    const lv = noRecord ? "no_data" : r.level;
    const ev = noRecord ? UI.EVIDENCE.none : UI.EVIDENCE[r.evidence];
    const box = h("span", "lvlbox", chip(lv));
    if (ev) box.append(h("span", "evword" + (r.evidence === "rough" ? " ev-rough" : ""), UI.pick(ev)));
    return box;
  }

  const MONTHS = {
    en: ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
    hi: ["जन॰", "फ़र॰", "मार्च", "अप्रैल", "मई", "जून", "जुला॰", "अग॰", "सित॰", "अक्तू॰", "नव॰", "दिस॰"],
  };
  function replayDate(d) {
    const m = d && typeof d.replay_date === "string" ? /^(\d{4})-(\d{2})-(\d{2})$/.exec(d.replay_date) : null;
    if (!m) return null;
    const mon = (hi() ? MONTHS.hi : MONTHS.en)[Number(m[2]) - 1];
    return mon ? `${Number(m[3])} ${mon} ${m[1]}` : d.replay_date;
  }
  const isReplay = (d) => !!(d && d.live && d.live.status === "replay");

  function rowEl(r, stale) {
    const key = rowKey(r);
    const isLive = r.source === "live";
    const li = h("li", "srow" + (isLive ? " is-live" : " is-timetable") + (stale ? " is-stale" : ""));
    const etaStr = isLive ? etaText(r.eta, UI.ui.lang) : (r.time || "");
    const top = h("span", "srow-top", h("span", "route-pill", String(r.route).replace(/_/g, " ")), h("span", "srow-towards", towardsLine(towardsShort(r.towards))));
    const eta = h("span", "srow-eta", etaStr || "–");
    if (!isLive && r.time) eta.append(h("small", "srow-tag", tx("ttShort")));
    if (isLive && isReplay(S.data)) eta.append(h("small", "srow-tag srow-tag--replay", tx("replayShort")));
    const main = h("button", "srow-main", top, eta, levelBlock(r));
    main.type = "button";
    const open = S.open.has(key);
    main.setAttribute("aria-expanded", String(open));

    const more = h("div", "srow-more");
    more.hidden = !open;
    if (r.level === "no_data" || r.evidence === "none") more.append(h("p", "", UI.pick(UI.NO_RECORD)));
    const sure = UI.pickStr(r.how_sure, r.how_sure_hi, UI.ui.lang);
    if (sure) more.append(h("p", "", h("b", "", `${tx("howSure")}: `), sure));
    const near = UI.pickStr(r.why, r.why_hi, UI.ui.lang);       // "Nearby: ..." from OpenStreetMap for the stretch the level is about
    if (near) more.append(h("p", "srow-near", near));
    const stops = (r.next_stops || []).slice(0, 10);
    if (stops.length) more.append(h("p", "", h("b", "", `${tx("nextStops")}: `), stops.join(" › ")));
    if (!more.childNodes.length) more.append(h("p", "", towardsLine(towardsShort(r.towards))));
    const rr = isReplay(S.data) ? null : reportBlock(r);        // a replayed day is not "now": no reports on it
    if (rr) more.append(rr);

    main.addEventListener("click", () => {
      S.lastTap = Date.now();
      const now = !S.open.has(key);
      if (now) S.open.add(key); else S.open.delete(key);
      more.hidden = !now;
      main.setAttribute("aria-expanded", String(now));
      if (now && rr) ensureSummary(r, rr);
    });
    if (open && rr) ensureSummary(r, rr);

    // pin: the star sits at the bottom right of the row; pinned routes are listed first
    const pinned = UI.isPinned(S.stopId, r.route, S.pins);
    const pin = h("button", "pin-btn", icon("star"));
    pin.type = "button";
    pin.setAttribute("aria-pressed", String(pinned));
    pin.setAttribute("aria-label", `${tx(pinned ? "unpin" : "pin")}: ${r.route}`);
    pin.title = tx(pinned ? "unpin" : "pin");
    pin.addEventListener("click", () => {
      S.lastTap = Date.now();
      S.pins = UI.togglePin(S.stopId, r.route, (S.data && S.data.stop && S.data.stop.name) || "");
      paint();
    });
    li.append(h("div", "srow-head", main, pin), more);
    return li;
  }

  // ---------------------------------------------------------------- rider reports: one tap, always apart from the model

  const repKey = (r) => `${S.stopId}|${r.route}`;
  const SUMMARY_FRESH_MS = 45000;

  function sumText(r) {
    const e = S.rr.get(repKey(r));
    return e && e.sum ? UI.reportSummaryText(e.sum, UI.ui.lang) : tx("rrWait");
  }

  // the server also says where reports are kept (it may clear them when it restarts); that sentence is English only
  const noteText = (sum) => tx("rrNote") + (!hi() && sum && sum.note ? ` ${sum.note}` : "");

  function reportBlock(r) {
    const key = repKey(r);
    const e = S.rr.get(key);
    if (e && e.off) return null;                                 // this server has no reports endpoint
    const box = h("div", "rr");
    const sum = h("p", "rr-sum", sumText(r));
    sum.setAttribute("role", "status");
    const msg = h("p", "rr-msg");
    msg.setAttribute("role", "status");
    const btns = h("div", "rr-btns");
    btns.setAttribute("role", "group");
    btns.setAttribute("aria-label", tx("rrAsk"));
    const sent = S.reported.get(key);
    const lock = !!sent && Date.now() - sent.at < 60000;
    if (sent && lock) msg.textContent = sent.text;
    for (const k of UI.REPORT_ORDER) {
      const b = h("button", "rr-btn", UI.pick(UI.REPORT_LEVELS[k]));
      b.type = "button";
      b.dataset.level = k;
      b.disabled = lock;
      b.addEventListener("click", () => sendReport(r, k, btns, msg, sum));
      btns.append(b);
    }
    const note = h("p", "rr-note", noteText(e && e.sum));
    box._note = note;
    box.append(h("h4", "rr-h", tx("rrTitle")), sum, h("p", "rr-ask", tx("rrAsk")), btns, msg, note);
    box._sum = sum;
    return box;
  }

  // one summary fetch per stop+route at a time; a repaint in the middle still gets its text when the answer lands
  async function fetchSummary(r) {
    const key = repKey(r);
    try {
      const res = await api(`/v1/reports/summary?${new URLSearchParams({ stop_id: S.stopId, route: r.route }).toString()}`);
      if (res.status === 404 || res.status === 405 || res.status === 501 || res.status === 503) { S.rr.set(key, { off: true, at: Date.now() }); return; }
      if (!res.ok) throw new Error(String(res.status));
      S.rr.set(key, { sum: await res.json(), at: Date.now() });
    } catch (err) {
      const old = S.rr.get(key) || {};
      S.rr.set(key, { sum: old.sum, at: Date.now() });
    }
  }

  async function ensureSummary(r, box) {
    const key = repKey(r);
    const e = S.rr.get(key);
    if (e && e.off) return;
    let p = S.rrP.get(key);
    if (!p) {
      if (e && Date.now() - e.at < SUMMARY_FRESH_MS) return;
      p = fetchSummary(r).finally(() => S.rrP.delete(key));
      S.rrP.set(key, p);
    }
    await p;
    const now = S.rr.get(key) || {};
    if (now.off) { box.hidden = true; return; }
    if (box._sum && box._sum.isConnected) box._sum.textContent = now.sum ? UI.reportSummaryText(now.sum, UI.ui.lang) : "";
    if (box._note && box._note.isConnected) box._note.textContent = noteText(now.sum);
  }

  async function sendReport(r, level, btns, msg, sumEl) {
    S.lastTap = Date.now();
    const key = repKey(r);
    for (const b of btns.querySelectorAll("button")) b.disabled = true;
    msg.textContent = tx("rrSending");
    let text = tx("rrFail"), ok = false;
    try {
      const res = await api("/v1/reports", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ stop_id: String(S.stopId), route: String(r.route), level }),
      });
      if (res.status === 429) text = tx("rrLimit");
      else if (res.ok) {
        const body = await res.json().catch(() => ({}));
        ok = true;
        const n = Number(body.count_today);
        text = Number.isFinite(n) && n > 0 ? `${tx("rrThanks")} (${hi() ? "आज" : "today"}: ${n})` : tx("rrThanks");
      }
    } catch (err) { /* offline: the message below says so */ }
    const limited = text === tx("rrLimit");
    if (ok || limited) S.reported.set(key, { at: Date.now(), text }); else S.reported.delete(key);
    msg.textContent = text;
    if (ok) {
      S.rr.delete(key);
      await fetchSummary(r);
      const now = S.rr.get(key) || {};
      if (now.sum && sumEl.isConnected) sumEl.textContent = UI.reportSummaryText(now.sum, UI.ui.lang);
    }
    if (!ok && !limited) for (const b of btns.querySelectorAll("button")) b.disabled = false;
  }

  function groupBlock(kind, rows, stale, open, onToggle) {
    if (kind === "pinned") {
      const sec = h("section", "grp grp--pinned");
      sec.append(h("h3", "grp-h", h("span", "grp-title", tx("pinnedGroup")), h("span", "grp-count", String(rows.length))));
      const ul = h("ul", "rows");
      for (const r of rows) ul.append(rowEl(r, stale && r.source === "live"));
      sec.append(ul);
      return sec;
    }
    const isLive = kind === "live";
    const title = isLive ? (isReplay(S.data) ? tx("replayGroup") : tx("liveNow")) : tx("timetable");
    const count = String(rows.length);
    const sec = h("section", "grp grp--" + kind);
    const head = h("h3", "grp-h");
    if (isLive) {
      head.append(h("span", "grp-title", title), h("span", "grp-count", routesN(new Set(rows.map((r) => UI.routeBase(r.route))).size)));
      sec.append(head);
    } else {
      const btn = h("button", "grp-toggle", h("span", "grp-title", title), h("span", "grp-count", count), h("span", "grp-caret", open ? "▾" : "▸"));
      btn.type = "button";
      btn.setAttribute("aria-expanded", String(open));
      btn.addEventListener("click", () => { S.lastTap = Date.now(); onToggle(); });
      head.append(btn);
      sec.append(head);
    }
    if (!isLive && open) sec.append(h("p", "hint", tx("ttNote")));
    if (isLive && isReplay(S.data)) sec.append(h("p", "hint", tx("replayNote")));
    if (!open) return sec;
    const showAll = S.more[kind];
    const shown = showAll ? rows : rows.slice(0, FIRST_N);
    const ul = h("ul", "rows");
    for (const r of shown) ul.append(rowEl(r, stale && isLive));
    sec.append(ul);
    if (rows.length > FIRST_N) {
      const b = h("button", "morebtn", showAll ? tx("showFewer") : `${tx("showAll")} (${rows.length})`);
      b.type = "button";
      b.addEventListener("click", () => { S.lastTap = Date.now(); S.more[kind] = !showAll; paint(); });
      sec.append(b);
    }
    return sec;
  }

  function bannerFor(d, age) {
    const live = (d && d.live) || {};
    if (S.offlineAt) return { cls: "warn", text: hi() ? `सहेजी हुई सूची, ${agoText(age)}। समय बदल चुके हो सकते हैं।` : `Saved list from ${agoText(age)}. Times may have changed.` };
    if (S.net === "down") return { cls: "warn", text: `${tx("netDown")} (${agoText(age)})` };
    if (live.status === "replay") {
      const dt = replayDate(d) || "";
      return { cls: "replay", text: hi() ? `रीप्ले: ${dt} को रिकॉर्ड की गई असली बसें, इसी समय पर` : `Replay: real buses recorded on ${dt}, same time of day` };
    }
    if (live.status === "offline") return { cls: "warn", text: tx("offlineLive") };
    if (live.status === "stale") {
      const m = Number.isFinite(live.feed_age_s) ? Math.max(1, Math.round(live.feed_age_s / 60)) : null;
      return { cls: "warn", text: hi() ? `लाइव लोकेशन ${m ? m + " मिनट" : "काफ़ी"} पुरानी हैं। समय बदल सकता है।` : `Live positions are ${m ? m + " min" : "a while"} old. Times may be off.` };
    }
    const fa = Number.isFinite(live.feed_age_s) ? live.feed_age_s : 0;
    const total = fa + (age || 0);
    return { cls: age > STALE_AFTER_S ? "warn" : "ok", text: hi() ? `अभी की स्थिति · ${agoText(total)}` : `Live now · updated ${agoText(total)}` };
  }

  function buildList() {
    const wrap = h("div", "stop-list");
    const name = h("h3", "stop-name");
    const towards = h("p", "stop-towards");
    const btns = h("div", "stop-head-btns");
    const head = h("section", "card stop-head", name, towards, btns);
    const banner = h("p", "banner");
    banner.setAttribute("role", "status");
    const notes = h("div", "stop-notes");

    const fInput = busInput("filter-q", S.filter, () => { S.filter = fInput.value; paint(); });
    fInput.placeholder = tx("filterLabel");
    fInput.setAttribute("aria-label", tx("filterLabel"));
    const filterBox = h("div", "filterbox", fInput, letterKeys(fInput, () => { S.filter = fInput.value; paint(); }));
    const list = h("div", "list");
    list.addEventListener("pointerdown", () => { S.lastTap = Date.now(); });
    const caveat = h("p", "caveat", hi() ? UI.WOMEN_SENTENCE_HI : UI.WOMEN_SENTENCE);
    const where = h("section", "where");
    where.hidden = true;
    const planWrap = h("div", "plan-link-wrap");
    const credit = h("p", "credit");
    const osmCredit = h("p", "credit credit--osm");      // only while a row shows "Nearby: ..." (OpenStreetMap, ODbL)
    osmCredit.hidden = true;
    wrap.append(head, banner, filterBox, list, where, notes, caveat, planWrap, credit, osmCredit);
    ui = { wrap, name, towards, btns, banner, notes, fInput, filterBox, list, where, caveat, planWrap, credit, osmCredit };
    return wrap;
  }

  function paintStatus() {
    if (!ui) return;
    const d = S.data;
    const age = S.lastOk ? (Date.now() - S.lastOk) / 1000 : 0;
    if (!d) { ui.banner.hidden = true; return; }
    const b = bannerFor(d, age);
    ui.banner.hidden = false;
    ui.banner.className = "banner banner--" + b.cls;
    ui.banner.textContent = b.text;
    const stale = S.net === "down" || age > STALE_AFTER_S || (d.live && d.live.status === "stale");
    ui.list.classList.toggle("is-stale", stale);
  }

  function paint() {
    if (!ui) return;
    const d = S.data;
    if (!d) {
      ui.name.textContent = "";
      ui.towards.textContent = "";
      ui.list.replaceChildren(S.error === "net"
        ? (() => { const b = h("button", "primary", tx("retry")); b.type = "button"; b.addEventListener("click", () => { S.error = null; paint(); load(); }); return h("div", "", notice(tx("noFirst")), b); })()
        : S.error === "notfound" ? notice(tx("notFound")) : notice(tx("loading")));
      ui.banner.hidden = true;
      ui.filterBox.hidden = true;
      ui.caveat.hidden = ui.planWrap.hidden = ui.credit.hidden = ui.osmCredit.hidden = true;
      return;
    }
    ui.filterBox.hidden = false;
    ui.caveat.hidden = false;
    const stop = d.stop || {};
    ui.name.textContent = stop.name || "";
    const tw = (stop.towards || []).slice(0, 2).map(towardsShort).filter(Boolean);
    ui.towards.textContent = tw.length ? towardsLine(tw.join(" / ")) : "";
    const btns = [];
    if (S.group && (S.group.sides || []).length > 1) {
      const b = h("button", "btn", tx("changeSide"));
      b.type = "button";
      b.addEventListener("click", () => { S.pickGroup = S.group; location.hash = "#/stop"; });
      btns.push(b);
    }
    const cs = h("a", "btn", tx("changeStop"));
    cs.href = "#/stop";
    cs.addEventListener("click", () => { S.pickGroup = null; });
    btns.push(cs);
    ui.btns.replaceChildren(...btns);
    ui.fInput.placeholder = tx("filterLabel");
    ui.fInput.setAttribute("aria-label", tx("filterLabel"));

    ui.notes.replaceChildren(...UI.pickParallel(d.notes || [], d.notes_hi, UI.ui.lang).map((n) => h("p", "stop-note", n)));
    paintStatus();

    const age = S.lastOk ? (Date.now() - S.lastOk) / 1000 : 0;
    const stale = S.net === "down" || age > STALE_AFTER_S || (d.live && d.live.status === "stale");
    const all = d.rows || [];
    const matched = all.filter((r) => matchRoute(r.route, S.filter));
    const split = UI.pinFirst(matched, S.stopId, S.pins);
    const rows = split.rest;
    const live = rows.filter((r) => r.source === "live");
    const table = rows.filter((r) => r.source !== "live");
    const liveAll = all.filter((r) => r.source === "live").length;
    const kids = [];
    if (split.pinned.length) kids.push(groupBlock("pinned", split.pinned, stale, true, null));
    if (live.length) kids.push(groupBlock("live", live, stale, true, null));
    if (table.length) {
      const open = S.tt !== null ? S.tt : (liveAll === 0 || !!S.filter.trim());
      kids.push(groupBlock("timetable", table, stale, open, () => { S.tt = !open; paint(); }));
    }
    if (!kids.length) {
      const empty = notice(all.length ? tx("noMatch") : tx("noRows"));
      if (all.length && S.filter.trim()) {
        const clear = h("button", "morebtn", tx("showEvery"));
        clear.type = "button";
        clear.addEventListener("click", () => { S.filter = ""; ui.fInput.value = ""; paint(); });
        kids.push(empty, clear);
      } else kids.push(empty);
    }
    ui.list.replaceChildren(...kids);
    paintWhere();

    const credited = (d.notes || []).some((n) => /open transit data/i.test(n));
    ui.credit.hidden = credited || !all.some((r) => r.source === "live");
    ui.credit.textContent = ui.credit.hidden ? "" : tx(isReplay(d) ? "replayCredit" : "liveCredit");
    ui.osmCredit.hidden = !all.some((r) => r.why || r.why_hi);
    ui.osmCredit.textContent = ui.osmCredit.hidden ? "" : tx("osmCredit");
    paintPlanLink(stop.name);
  }

  // ---------------------------------------------------------------- "Where to?": hubs one bus from here, each opens the planner

  // today's time in Delhi, for the planner link ("depart now"); the page's own at/day (a replay link) win when present
  function istNow() {
    try {
      const f = new Intl.DateTimeFormat("en-GB", { timeZone: "Asia/Kolkata", weekday: "short", hour: "2-digit", minute: "2-digit", hour12: false });
      const p = Object.fromEntries(f.formatToParts(new Date()).map((x) => [x.type, x.value]));
      return { depart: `${p.hour === "24" ? "00" : p.hour}:${p.minute}`, day: p.weekday === "Sat" || p.weekday === "Sun" ? "weekend" : "weekday" };
    } catch (e) { return { depart: "09:00", day: "weekday" }; }
  }

  function planHref(d, label) {
    const now = istNow();
    const c = clock();
    const at = c.at && /^\d\d?:\d\d$/.test(c.at) ? c.at : now.depart;
    const day = c.day === "weekday" || c.day === "weekend" ? c.day : now.day;
    const stopName = (S.data && S.data.stop && S.data.stop.name) || "";
    const u = new URL(location.href);
    u.search = new URLSearchParams({ from: "stop:" + S.stopId, fl: stopName, to: String(d.id), tl: label, depart: at, day }).toString();
    u.hash = "#/plan";
    return u.pathname + u.search + u.hash;
  }

  function whereChip(d) {
    const label = hi() && d.name_hi ? d.name_hi : d.name;
    const a = h("a", "where-chip", h("span", "where-name", label), h("small", "where-sub", routesN(Number(d.n_routes) || 0)));
    a.href = planHref(d, label);
    return h("li", "", a);
  }

  function paintWhere() {
    if (!ui || !ui.where) return;
    const list = (S.whereFor === S.stopId && S.where) || [];
    const key = list.length ? [UI.ui.lang, S.stopId, ...list.map((d) => d.id)].join("|") : "";
    if (ui.where.dataset.k === key) return;                  // the 20 s repaint must not rebuild links someone is focused on
    ui.where.dataset.k = key;
    ui.where.hidden = !list.length;
    if (!list.length) { ui.where.replaceChildren(); return; }
    const ul = h("ul", "where-chips");
    for (const d of list.slice(0, 6)) ul.append(whereChip(d));
    ui.where.replaceChildren(h("h3", "grp-h", tx("whereTitle")), h("p", "hint", tx("whereNote")), ul);
  }

  async function loadWhere(stopId) {
    S.whereFor = stopId;
    S.where = null;
    try {
      const res = await api(`/v1/stops/${encodeURIComponent(stopId)}/where-to`);
      if (S.stopId !== stopId) return;
      if (res.status === 404 || res.status === 405 || res.status === 501) { S.where = []; return; }        // this server has no chips
      if (!res.ok) throw new Error(String(res.status));
      const body = await res.json();
      S.where = Array.isArray(body.destinations) ? body.destinations : [];
    } catch (e) {
      if (S.stopId === stopId) S.whereFor = null;           // asked again on the next load
    } finally {
      if (S.visible && S.stopId === stopId) paintWhere();
    }
  }

  // "Plan a trip from here" only when the stop's name is a place the planner knows
  function paintPlanLink(name) {
    if (!ui || !name) return;
    if (S.placeFor !== name) {
      S.placeFor = name;
      S.placeName = null;
      checkPlace(name);
    }
    const old = ui.planWrap.firstChild;
    const show = !!S.placeName;
    ui.planWrap.hidden = !show;
    if (!show) { ui.planWrap.replaceChildren(); return; }
    const a = h("a", "btn btn--maroon", tx("planFrom"));
    const u = new URL(location.href);
    u.search = new URLSearchParams({ from: S.placeName }).toString();
    u.hash = "#/plan";
    a.href = u.pathname + u.search + u.hash;
    if (!old || old.getAttribute("href") !== a.getAttribute("href") || old.textContent !== a.textContent) ui.planWrap.replaceChildren(a);
  }

  async function checkPlace(name) {
    try {
      const res = await api("/v1/places/search?" + new URLSearchParams({ q: name, limit: "8" }).toString());
      if (!res.ok || S.placeFor !== name) return;
      const body = await res.json();
      const m = (body.places || []).find((p) => String(p.name).toLowerCase() === name.toLowerCase());
      S.placeName = m ? m.name : null;
      if (S.visible) paintPlanLink(name);
    } catch (e) { /* the link just stays hidden */ }
  }

  // ---------------------------------------------------------------- loading and polling

  function stopTimers() { clearTimeout(S.timer); clearInterval(S.tick); S.timer = S.tick = null; }

  function schedule() {
    clearTimeout(S.timer);
    const c = clock();
    if (!S.visible || !S.stopId || c.at) return;                // a fixed time (replay) never changes
    S.timer = setTimeout(() => { if (!document.hidden) load(); else schedule(); }, POLL_MS);
  }

  function later(fn) {
    const wait = TAP_GUARD_MS - (Date.now() - S.lastTap);
    if (wait > 0) setTimeout(fn, wait); else fn();
  }

  async function load() {
    const stopId = S.stopId;
    if (!stopId) return;
    const id = ++S.req;
    const c = clock();
    const p = new URLSearchParams();
    if (c.at && /^\d\d?:\d\d$/.test(c.at)) p.set("at", c.at);
    if (c.day === "weekday" || c.day === "weekend") p.set("day", c.day);
    const qs = p.toString();
    try {
      const res = await api(`/v1/stops/${encodeURIComponent(stopId)}/next${qs ? "?" + qs : ""}`);
      if (id !== S.req || stopId !== S.stopId) return;
      const savedAt = UI.noteResponse(res);              // the service worker's saved copy: say so, with its age
      if (res.status === 404) { S.data = null; S.error = "notfound"; later(paint); return; }
      if (!res.ok) throw new Error(String(res.status));
      const body = await res.json();
      if (id !== S.req || stopId !== S.stopId) return;
      const first = !S.data;
      S.data = body;
      S.offlineAt = savedAt;
      S.lastOk = savedAt || Date.now();
      S.net = "ok";
      S.error = null;
      if (first && body.stop) UI.saveStop({ stop_id: stopId, name: body.stop.name, towards: body.stop.towards });
      if (S.whereFor !== stopId) loadWhere(stopId);
    } catch (e) {
      if (id !== S.req) return;
      S.net = "down";
      if (!S.data) S.error = "net";
    }
    later(paint);
    schedule();
  }

  // ---------------------------------------------------------------- show / hide / render

  function render() {
    const r = rootEl();
    if (!r) return;
    ui = null;
    if (CD.static) {
      const a = h("a", "btn btn--maroon", tx("demoPlan"));
      a.href = "#/plan";
      r.replaceChildren(h("div", "card", notice(tx("demoOnly")), a));
      return;
    }
    if (S.stopId) { r.replaceChildren(buildList()); paint(); return; }
    if (S.pickGroup) { r.replaceChildren(buildSides()); return; }
    r.replaceChildren(buildEntry());
  }

  function show(stopId) {
    S.visible = true;
    S.pins = UI.readPins();
    const next = stopId ? String(stopId) : null;
    if (next !== S.stopId) {
      S.stopId = next;
      S.data = null;
      S.error = null;
      S.net = "ok";
      S.lastOk = 0;
      S.offlineAt = null;
      S.open = new Set();
      S.more = { live: false, timetable: false };
      S.tt = null;
      S.placeFor = null;
      S.placeName = null;
      S.where = null;
      S.whereFor = null;
      S.req++;
      stopTimers();
    }
    render();
    if (S.stopId && !CD.static) {
      if (!S.data) load();
      clearInterval(S.tick);
      S.tick = setInterval(paintStatus, 5000);
      schedule();
    }
  }

  function hide() { S.visible = false; stopTimers(); }

  UI.onLang(() => { if (S.visible) { render(); } });
  window.addEventListener("online", () => { if (S.visible && S.stopId && !clock().at) load(); });
  document.addEventListener("visibilitychange", () => {
    if (S.visible && S.stopId && !document.hidden && !clock().at) load();
  });

  UI.screens.stop = { show, hide };
})();
