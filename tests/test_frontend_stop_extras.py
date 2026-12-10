"""Static checks for the stop screen additions: Where to? chips, a bus number's stop list, Hindi hub names."""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

FRONT = Path(__file__).resolve().parents[1] / "frontend"
NODE = shutil.which("node")


def text(name: str) -> str:
    return (FRONT / name).read_text(encoding="utf-8")


def test_where_to_chips_ask_the_api_and_open_the_planner_from_this_stop():
    js = text("stop.js")
    assert "/where-to" in js and "destinations" in js and "n_routes" in js
    assert 'from: "stop:" + S.stopId' in js and "to: String(d.id)" in js         # exact ids, no name guessing
    assert re.search(r"\bfl:\s*stopName", js) and re.search(r"\btl:\s*label", js)          # labels so the box reads as names
    assert 'u.hash = "#/plan"' in js and "depart: at, day" in js
    assert "d.name_hi" in js                                                        # Hindi name in Hindi mode
    assert "slice(0, 6)" in js                                                      # up to six chips
    assert "कहाँ जाना है?" in js and "Where to?" in js


def test_where_to_is_quiet_when_there_is_nothing_to_show():
    js = text("stop.js")
    assert "ui.where.hidden = !list.length" in js
    assert "res.status === 404" in js and "S.whereFor = null" in js            # no chips on a server without the endpoint; retry on errors
    assert "dataset.k" in js                                                       # the 20 s repaint leaves a focused chip alone


def test_chips_are_48px_taps_in_the_theme_colours():
    css = text("stop.css")
    assert re.search(r"\.where-chip\s*\{[^}]*min-height:\s*48px", css)
    assert re.search(r"\.where-chip\s*\{[^}]*color:\s*var\(--maroon\)", css)
    assert re.search(r"\.rstop-btn\s*\{[^}]*min-height:\s*48px", css)
    assert re.search(r"\.rdir\s*\{[^}]*min-height:\s*56px", css)
    assert not re.search(r"\.(where|rstop|rdir)[^{]*\{[^}]*(#0f766e|#b45309|#8f1d1d)", css)        # level colours stay in cards


def test_bus_number_shows_its_stops_and_each_stop_opens_the_screen():
    js = text("stop.js")
    assert '"/v1/routes/" + encodeURIComponent(v) + "/stops"' in js
    assert "can_board" in js and "routeStopItem" in js and "similar" in js
    assert re.search(r"S\.route = route;[^}]*go\(s\.stop_id\)", js)                # the stop screen opens filtered to that bus
    assert "setTimeout(() => loadRoute" in js                                       # typing is debounced
    assert "id !== S.qreq" in js                                                    # an older answer never lands on newer typing
    assert "textContent" in text("common.js") or "createTextNode" in text("common.js")
    for hi in ("इस बस पर अपना स्टॉप दबाएँ", "इस नंबर की कोई बस नहीं मिली।", "क्या आपका मतलब है:"):
        assert hi in js, hi


def test_the_next_button_stays_as_the_fallback():
    js = text("stop.js")
    assert 'tx("busNext")' in js and "S.route = v.toUpperCase();" in js


def test_hindi_names_show_in_hindi_mode_for_stops_and_planner_suggestions():
    js, app = text("stop.js"), text("app.js")
    assert js.count("g.name_hi") >= 2                                              # group list and side picker
    assert "o.label = p.name_hi" in app
    assert "labelOf" in app and "refOf" in app and "state.labels" in app
    assert 'p.get("fl")' not in app and 'p.get(lab)' in app                          # labels are read from fl / tl only
    assert "slice(0, 120)" in app                                                   # and capped
    assert 'UI.saveTrip(Object.assign({}, q, { from: labelOf(q.from), to: labelOf(q.to) }))' in app


def test_ids_from_the_chips_never_reach_the_saved_trips_or_the_screen_raw():
    app = text("app.js")
    assert "fillForm(q)" in app and "updateSummary()" in app
    assert re.search(r"q\.from = refOf\(", app) or "from: refOf(" in app            # a box left as shown still means the id


def test_no_new_markup_or_percent_signs():
    for n in ("stop.js", "app.js"):
        js = text(n)
        assert "innerHTML" not in js and "%" not in js, n


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_scripts_still_parse():
    for name in ("stop.js", "app.js"):
        out = subprocess.run([NODE, "--check", str(FRONT / name)], capture_output=True, text=True, timeout=30)
        assert out.returncode == 0, f"{name}: {out.stderr}"
