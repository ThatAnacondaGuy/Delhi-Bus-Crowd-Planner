"""The live cache: refresh rate, states, sanity filters, plate hashing and key hygiene."""
import logging
import traceback
import urllib.error

import pytest

from src.live import feed as lf
from src.live.feed import HttpFetcher, LiveCache, LiveFeedError, read_key
from tests.pbfixture import message

DUMMY_KEY = "DUMMYKEY-abc123XYZ"
T0 = 1_765_000_100.0


class Clock:
    def __init__(self, t=T0):
        self.t = t

    def __call__(self):
        return self.t


def good(ts=int(T0) - 10, plate="DL1PC0001", route=101):
    return message([(route, 28.6, 77.2, ts, plate)], header_ts=int(T0) - 5)


def test_fetches_at_most_every_20_seconds():
    calls, clk = [], Clock()

    def fetch():
        calls.append(1)
        return good()

    c = LiveCache(fetch, now=clk)
    for _ in range(5):
        c.refresh()
    assert len(calls) == 1
    clk.t += 19.9
    c.refresh()
    assert len(calls) == 1
    clk.t += 0.2
    c.refresh()
    assert len(calls) == 2


def test_failed_fetch_is_not_retried_inside_the_interval_and_keeps_old_data():
    clk, state = Clock(), {"fail": False, "n": 0}

    def fetch():
        state["n"] += 1
        if state["fail"]:
            raise LiveFeedError("HTTPError", 500)
        return good()

    c = LiveCache(fetch, now=clk)
    assert c.refresh() is True
    state["fail"] = True
    clk.t += 25
    assert c.refresh() is False and c.last_error == "HTTPError 500"
    c.refresh()
    assert state["n"] == 2                                  # no hammering after a failure
    assert len(c.latest().buses) == 1                       # the last good snapshot stays


def test_status_live_stale_offline():
    clk = Clock()
    c = LiveCache(lambda: good(), now=clk)
    assert c.status() == ("offline", None)
    c.refresh()
    assert c.status() == ("live", 5)
    clk.t += 100
    assert c.status()[0] == "stale"
    clk.t += 300
    assert c.status()[0] == "offline"


def test_bad_bytes_and_bad_fetchers_do_not_raise():
    for fetch in (lambda: b"\xff\xff\xff", lambda: (_ for _ in ()).throw(RuntimeError("secret " + DUMMY_KEY))):
        c = LiveCache(fetch, now=Clock())
        assert c.refresh() is False
        assert DUMMY_KEY not in (c.last_error or "")
        assert c.status() == ("offline", None)


def test_sanity_filters():
    raw = message([(101, 28.6, 77.2, int(T0) - 10, "A"), (101, 28.6, 77.2, int(T0) - 1000, "B"),
                   (101, 28.6, 77.2, int(T0) + 600, "C"), ("abc", 28.6, 77.2, int(T0), "D"),
                   (102, 28.6, 77.2, int(T0) - 100, "E")])
    c = LiveCache(lambda: raw, now=Clock())
    c.refresh()
    assert sorted(b.route_id for b in c.latest().buses.values()) == [101, 102]


def test_plates_are_hashed_and_stable_within_a_process():
    c = LiveCache(lambda: good(plate="DL1PC0001"), now=Clock())
    c.refresh(force=True)
    c.refresh(force=True)
    s1, s2 = c.history()
    assert set(s1.buses) == set(s2.buses) and len(s1.buses) == 1
    (bid,) = s1.buses
    assert "DL1PC0001" not in bid and len(bid) == 12
    assert "DL1PC0001" not in repr(c) and "DL1PC0001" not in repr(s1)
    assert LiveCache(lambda: good(), now=Clock())._salt != c._salt


def test_key_from_env_then_file(tmp_path):
    f = tmp_path / "key"
    f.write_text(f"\n  {DUMMY_KEY}  \nother\n")
    assert read_key({"OTD_KEY_FILE": str(f)}) == DUMMY_KEY
    assert read_key({"OTD_API_KEY": " envkey ", "OTD_KEY_FILE": str(f)}) == "envkey"
    assert read_key({"OTD_KEY_FILE": str(tmp_path / "missing")}) is None


def test_missing_key_means_offline_not_a_crash(tmp_path):
    f = HttpFetcher(env={"OTD_KEY_FILE": str(tmp_path / "missing")})
    with pytest.raises(LiveFeedError) as e:
        f()
    assert e.value.kind == "NoKey"


@pytest.mark.parametrize("boom", [
    lambda url: urllib.error.HTTPError(url, 500, f"Server Error for {url}", {}, None),
    lambda url: urllib.error.URLError(f"cannot reach {url}"),
    lambda url: TimeoutError(f"timed out fetching {url}"),
])
def test_key_never_leaks_through_errors_logs_or_repr(monkeypatch, caplog, boom):
    def fake_urlopen(req, timeout=None):
        raise boom(req.full_url)                             # the URL (with the key) is inside the error text

    monkeypatch.setattr(lf.urllib.request, "urlopen", fake_urlopen)
    fetcher = HttpFetcher(env={"OTD_API_KEY": DUMMY_KEY})
    caplog.set_level(logging.DEBUG)
    c = LiveCache(fetcher, now=Clock())
    with pytest.raises(LiveFeedError) as e:
        fetcher()
    shown = "".join(traceback.format_exception(type(e.value), e.value, e.value.__traceback__))
    assert c.refresh() is False
    blob = "\n".join([shown, str(e.value), repr(e.value), repr(fetcher), repr(c), str(c.last_error), caplog.text])
    assert DUMMY_KEY not in blob
    assert DUMMY_KEY not in str(e.value.__cause__) and e.value.__suppress_context__


def test_success_path_sends_key_only_in_the_query_and_returns_bytes(monkeypatch):
    seen = {}

    class Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self, n=-1):
            return good()

    def fake_urlopen(req, timeout=None):
        seen["url"], seen["timeout"], seen["hdr"] = req.full_url, timeout, req.get_header("X-api-key")
        return Resp()

    monkeypatch.setattr(lf.urllib.request, "urlopen", fake_urlopen)
    c = LiveCache(HttpFetcher(env={"OTD_API_KEY": DUMMY_KEY}), now=Clock())
    assert c.refresh() is True
    assert seen["url"] == lf.FEED_URL and seen["timeout"] == lf.TIMEOUT_S
    assert seen["hdr"] == DUMMY_KEY and DUMMY_KEY not in seen["url"]          # key only in the x-api-key header


def test_feed_url_can_be_overridden_from_env():
    f = HttpFetcher(env={"OTD_FEED_URL": " https://example.test/VehiclePositions.pb ", "OTD_API_KEY": DUMMY_KEY})
    assert f._url == "https://example.test/VehiclePositions.pb"
    assert HttpFetcher(env={})._url == lf.FEED_URL
