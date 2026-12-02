"""Model-free chain (ARCHITECTURE.md, I8 reduced). Offline, synthetic frames only."""
import numpy as np
import pytest

cv2 = pytest.importorskip("cv2")

from security_augmented.activity_filter import US, FilterParams  # noqa: E402
from security_augmented.chain import ChainConfig, run  # noqa: E402
from security_augmented.incidents import IMMOBILE, INTRUSION, Zone  # noqa: E402

V3 = FilterParams(scale_width=384, grid=4, motion_threshold=0.004, change_threshold=0.032, post_windows=0)
W, H = 960, 540  # native size for the boards (smaller than 1080p to keep the test fast)
DURATION = 80 * US


def position(t_us):
    """A person walks in from the left at 20 s, stops in cell 6 (x 480-720, y 135-270 native) at 30 s, stays."""
    if t_us < 20 * US:
        return None
    x = min(500, 40 + int((t_us - 20 * US) / US * 46))
    return x, 160


def native(t_us):
    rng = np.random.default_rng(int(t_us // 200_000))  # sensor noise, deterministic per sample
    img = np.clip(np.full((H, W, 3), 90.0) + rng.normal(0, 5.5, (H, W, 3)), 0, 255).astype(np.uint8)
    if (p := position(t_us)) is not None:
        x, y = p
        img[y:y + 90, x:x + 30] = 220
    return img


def analysis():
    for k in range(DURATION // 200_000):
        t = k * 200_000
        grey = cv2.cvtColor(cv2.resize(native(t), (384, 216), interpolation=cv2.INTER_AREA), cv2.COLOR_RGB2GRAY)
        yield t, grey


def chain(**kw):
    cfg = ChainConfig(camera="CAM", filter=V3, source_size=(W, H), **kw)
    return run(analysis(), DURATION, native, cfg)


# ---------- acceptance (ARCHITECTURE.md, I8: two runs give the same result) ----------

def test_two_runs_give_the_same_windows_incidents_and_board_bytes():
    zone = Zone("CAM", 4, tuple(c in (5, 6) for c in range(16)), ((0, 24 * 3600),), "alert")
    a, boards_a = chain(zone=zone)
    b, boards_b = chain(zone=zone)
    assert a == b and boards_a == boards_b
    assert a["windows_sent"] and len(boards_a) == len(a["boards_by_window"]) >= len(a["windows_sent"])  # + candidates


# ---------- what the chain produces ----------

def test_intrusion_and_still_person_open_incidents_with_their_rule():
    zone = Zone("CAM", 4, tuple(c in (5, 6) for c in range(16)), ((0, 24 * 3600),), "alert")
    res, boards = chain(zone=zone)
    by_cls = {i["cls"]: i for i in res["incidents"]}
    assert by_cls[INTRUSION]["rules"] == ["R1"] and by_cls[INTRUSION]["pre_alert_at_us"] is not None
    assert by_cls[IMMOBILE]["rules"] == ["R2"] and by_cls[IMMOBILE]["state"] == "open"
    assert by_cls[IMMOBILE]["opened_us"] >= 30 * US  # after the person stops and the dwell
    assert res["triage"] == []
    entry = next(x for x in res["windows_sent"] if "activity" in x["reasons"])
    assert entry["start_s"] == 20 and entry["active_cells"]  # the walk-in opens the window of 20-30 s
    first = res["windows_sent"][0]
    jpg = cv2.imdecode(np.frombuffer(boards[first["board"]], np.uint8), cv2.IMREAD_COLOR)
    assert jpg.shape == (1080, 1440, 3)


def test_without_zone_r2_goes_to_triage_and_no_incident_opens():
    """The committed configuration: no forbidden zone, R2 in triage mode (r2_still_plan_2.json)."""
    res, _ = chain()
    assert res["r2_mode"] == "triage" and res["incidents"] == []
    assert res["triage"] and all(t["rule"] == "R2" for t in res["triage"])


# ---------- optional R1 confirmation by a person detector (off by default) ----------

class BrightBlob:
    """Stub detector: the bright synthetic person (grey 220) becomes a box of the given class."""
    name = "stub"

    def __init__(self, cls="person"):
        self.cls, self.calls = cls, 0

    def __call__(self, image):
        self.calls += 1
        ys, xs = np.nonzero(image.min(axis=2) > 200)
        if not len(xs):
            return []
        return [(float(xs.min()), float(ys.min()), float(xs.max() + 1), float(ys.max() + 1), 0.9, self.cls)]


ZONE = Zone("CAM", 4, tuple(c in (5, 6) for c in range(16)), ((0, 24 * 3600),), "triage")


def test_r1_confirmed_by_a_detected_person_opens_the_incident_with_the_detection():
    det = BrightBlob("person")
    res, _ = run(analysis(), DURATION, native, ChainConfig(camera="CAM", filter=V3, source_size=(W, H), zone=ZONE,
                                                           r1_confirm=True), detector=det)
    (inc,) = [i for i in res["incidents"] if i["cls"] == INTRUSION]
    note = inc["evidence"][0]["confirmation"]
    assert note["person"] and note["detector"] == "stub" and note["confidence"] == 0.9 and det.calls >= 1
    assert inc["pre_alert_at_us"] is not None and res["rejected"] == []


def test_r1_without_a_person_opens_nothing_and_is_kept_as_rejected():
    for det in (BrightBlob("car"), lambda image: []):
        res, _ = run(analysis(), DURATION, native, ChainConfig(camera="CAM", filter=V3, source_size=(W, H), zone=ZONE,
                                                               r1_confirm=True), detector=det)
        assert [i for i in res["incidents"] if i["cls"] == INTRUSION] == []
        assert res["rejected"] and all(not r["confirmation"]["person"] for r in res["rejected"])
        assert all(len(r["confirmation"]["checked_us"]) == 3 for r in res["rejected"])  # peak, first, last


def test_confirmation_is_off_by_default():
    calls = []
    res, _ = run(analysis(), DURATION, native, ChainConfig(camera="CAM", filter=V3, source_size=(W, H), zone=ZONE),
                 detector=lambda image: calls.append(1) or [])
    assert calls == [] and res["r1_confirm"] is False
    assert [i["cls"] for i in res["incidents"]] == [INTRUSION]  # R1 alerts on motion, as validated


# ---------- R2 candidates in windows V3 did not send (bug: candidate without a board) ----------

def test_an_r2_candidate_in_a_window_v3_did_not_send_gets_its_own_board():
    """A person who stops stays still: V3 sends nothing more, R2 reports after its dwell. That window must still get
    a board, centred on the candidate's cells, or the triage path has nothing to send (KeyError: None)."""
    from security_augmented.triage_gemini import plan_calls
    res, boards = chain()  # committed configuration: R2 in triage mode
    sent = {w["window"] for w in res["windows_sent"]}
    r2_windows = {t["window"] for t in res["triage"]}
    assert r2_windows - sent, "the scene must have an R2 candidate outside V3's sent windows"
    calls = plan_calls(res)
    assert calls and all(c.board is not None and c.board in boards for c in calls)
    for k in r2_windows - sent:
        entry = res["boards_by_window"][k]
        cells = {c for t in res["triage"] if t["window"] == k for c in t["cells"]}
        assert entry["why"] == "candidate" and entry["regions"][0]["cell"] in cells
        assert entry["regions"][0]["why"] == "candidate"


def test_r2_confirmation_drops_r2_candidates_without_a_person():
    """Demo path: an R2 candidate reaches Gemini only if the detector finds a person in its cells."""
    base, _ = chain()
    assert base["triage"]
    found, _ = run(analysis(), DURATION, native, ChainConfig(camera="CAM", filter=V3, source_size=(W, H), r2_confirm=True),
                   detector=BrightBlob("person"))
    assert found["triage"] and all(t["rule"] == "R2" for t in found["triage"])
    nobody, _ = run(analysis(), DURATION, native, ChainConfig(camera="CAM", filter=V3, source_size=(W, H), r2_confirm=True),
                    detector=lambda image: [])
    assert nobody["triage"] == [] and nobody["rejected"] and all(r["rule"] == "R2" for r in nobody["rejected"])


# ---------- hybrid path (ARCHITECTURE.md version 1, step 1) ----------

def test_hybrid_chain_sends_every_v3_window_and_every_rule_window_once_with_z_zooms():
    from security_augmented.hybrid import plan
    a, boards_a = run(analysis(), DURATION, native, ChainConfig(camera="CAM", filter=V3, source_size=(W, H), zone=ZONE,
                                                                r1_confirm=True, hybrid=True), detector=BrightBlob("car"))
    b, boards_b = run(analysis(), DURATION, native, ChainConfig(camera="CAM", filter=V3, source_size=(W, H), zone=ZONE,
                                                                r1_confirm=True, hybrid=True), detector=BrightBlob("car"))
    assert a == b and boards_a == boards_b  # two replays identical
    h = a["hybrid"]
    assert h["frame_size"] == [W, H] and a["clock_start_s"] == 0.0  # for anchor boxes and wall-clock times
    sent = {x["window"] for x in a["windows_sent"]}
    assert h["v3_windows"] == len(sent) and {e["window"] for e in h["windows"]} >= sent
    # The detector saw a car, not a person: R1 pieces are turned down, yet their windows go, with the R1 role.
    r1_windows = {e["window"] for e in h["windows"] if "R1" in e["reasons"]}
    assert r1_windows and all(p["rejected"] for e in h["windows"] for p in e["pieces"] if p["role"] == "R1")
    assert [i for i in a["incidents"] if i["cls"] == INTRUSION] == []  # no pre-alert without a person
    # R2 pieces without a person wait for the object automaton (step 2): not sent, counted.
    assert h["object_pending"] and h["r2_unchecked"] == []
    calls = plan(a)
    assert len({c.key for c in calls}) == len(calls) == len(h["windows"])
    for e in h["windows"]:
        assert e["board"] in boards_a and all(r["name"].startswith("Z") for r in e["regions"])
    first_r1 = next(e for e in h["windows"] if "R1" in e["reasons"])
    assert first_r1["regions"][0]["why"] == "R1"  # the R1 piece gets the first zoom
    assert any("FORBIDDEN ZONE" in c.question for c in calls if "R1" in c.reasons)


def test_hybrid_chain_routes_r2_by_the_detector():
    res, _ = run(analysis(), DURATION, native, ChainConfig(camera="CAM", filter=V3, source_size=(W, H), hybrid=True),
                 detector=BrightBlob("person"))
    roles = {p["role"] for e in res["hybrid"]["windows"] for p in e["pieces"]}
    assert roles == {"person"} and res["r2_mode"] == "triage" and res["incidents"] == []
    person = next(e for e in res["hybrid"]["windows"] if "person" in e["reasons"])
    assert person["regions"][0]["why"] == "person"


def test_object_candidates_need_the_hybrid_path():
    with pytest.raises(ValueError):
        run(analysis(), DURATION, native, ChainConfig(camera="CAM", filter=V3, source_size=(W, H)), objects={3: [[5]]})
