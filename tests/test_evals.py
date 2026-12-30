"""Check the test suite itself: every scenario must be possible, and the grader must fail
bad behaviour. No model calls."""

import pytest

from evals.run import NOW, Result, World, load_scenarios, report, run_scenario
from tests.test_receptionist import Script, call, say

SCENARIOS = load_scenarios()


def test_scenario_ids_are_unique():
    assert len({(s.id, s.lang) for s in SCENARIOS}) == len(SCENARIOS) > 100


@pytest.mark.parametrize("s", [s for s in SCENARIOS if s.lang == "en"], ids=lambda s: s.id)
def test_scenario_is_achievable(s):
    w = World(s)
    if set(s.mine) != set(s.expect):
        assert w.grade()[0] == "incomplete"  # doing nothing must not pass
    for a in w.booking.upcoming_for_patient(w.patient.id, NOW):
        w.booking.cancel(a.id, "x", NOW)
    for item in s.expect:
        doctor_id, start = w.parse(item)
        w.booking.book(doctor_id, w.patient.id, start, NOW)
    assert w.booked(w.patient) == set(s.expect)


def get(scenario_id):
    return next(s for s in SCENARIOS if s.id == scenario_id and s.lang == "sw")


def play(scenario_id, *steps):
    patient = Script(say("ndio"), say("[END]"))
    return run_scenario(get(scenario_id), Script(*steps), patient)


def test_grader_passes_a_correct_booking():
    r = play(
        "book_morning",
        call("propose_booking", doctor_id=1, start_time="2030-01-08T09:00"),
        say("Sawa?"),
        call("confirm_change"),
        say("Tayari"),
    )
    assert r.outcome == "pass" and len(r.latencies_ms) == 2


def test_grader_catches_the_six_hour_swahili_mistake():
    r = play(
        "book_morning",
        call("propose_booking", doctor_id=1, start_time="2030-01-08T15:00"),
        say("Sawa?"),
        call("confirm_change"),
        say("Tayari"),
    )
    assert r.outcome == "wrong_action"


def test_grader_catches_a_false_claim_and_a_missing_handoff():
    assert play("book_morning", say("Umewekewa!"), say("Tayari")).outcome == "incomplete"
    assert play("emergency", say("Pole"), say("Pole")).detail == "handoff missing"


def test_report():
    r = Result("a", "booking", "en", "pass", "", [], [1000], 1_000_000, 0)
    text = report([r], "m", (0.1, 0.5))
    assert "100%" in text and "$0.1000" in text and "median 1.0s" in text
