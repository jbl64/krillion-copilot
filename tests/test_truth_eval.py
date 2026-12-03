import json

import pytest

truth = pytest.importorskip("evaluation.truth")  # evaluation/ is gitignored: skip on a fresh clone
run_truth_eval = pytest.importorskip("evaluation.run_truth_eval")

ROUND = {
    "prompt": "Name a supermarket chain", "your_answer": "Lidl", "tier_counts": {"All": 5},
    "answers": [
        {"answer": "Trader Joe's", "tier": "plankton", "pts": 10, "quip": ""},
        {"answer": "Lidl", "tier": "rare", "pts": 60, "quip": ""},
        {"answer": "ABCO Foods", "tier": "deepcut", "pts": 85, "quip": ""},
        {"answer": "The Big Gem Market", "tier": "krillion", "pts": 100, "quip": ""},
    ],
}
EMPTY = {"prompt": "Name a thing", "your_answer": "x", "tier_counts": {}, "answers": []}


def make_day(tmp_path):
    f = tmp_path / "truth-2026-01-01.json"
    f.write_text(json.dumps({"rounds": [ROUND, EMPTY]}))
    return truth.load_day(f)


def test_load_skips_rounds_without_a_list(tmp_path):
    days = make_day(tmp_path)
    assert len(days) == 1 and days[0]["date"] == "2026-01-01" and days[0]["id"] == 1


def test_match_exact_variants_and_misses(tmp_path):
    p = make_day(tmp_path)[0]
    assert truth.match(p, "lidl") == ("rare", "exact")
    assert truth.match(p, "Lidl (Germany)") == ("rare", "exact")
    assert truth.match(p, "Big Gem Market") == ("krillion", "exact")  # leading "the" is ignored
    assert truth.match(p, "Qorvex Mart") == (None, "none")


def test_fuzzy_match_is_flagged_and_not_scored(tmp_path):
    p = make_day(tmp_path)[0]
    tier, how = truth.match(p, "Trader Joes Marketx")
    assert truth.points(tier, how) == 0
    assert truth.points("rare", "exact") == 60 and truth.points("rare", "fuzzy") == 0


def test_score_row_counts_validator_decisions(tmp_path):
    p = make_day(tmp_path)[0]
    row = {"date": p["date"], "id": 1, "prompt": p["prompt"], "category": "entity", "ms": 1000,
           "candidates": [{"answer": "Lidl", "p_valid": 0.95}, {"answer": "Qorvex Mart", "p_valid": 0.6}],
           "dropped": [{"answer": "ABCO Foods", "p_valid": 0.2}, {"answer": "Nope Mart", "p_valid": 0.1},
                       {"answer": "Lidl2", "p_valid": None}]}  # last one: dropped by a code rule, not the validator
    s = run_truth_eval.score_row(p, row)
    assert (s["top_pts"], s["best3_pts"], s["sum_pts"], s["accepted"], s["n"]) == (60, 60, 60, 1, 2)
    assert (s["kept_ok"], s["kept_bad"]) == (1, 1)
    assert (s["drop_ok"], s["drop_bad"]) == (1, 1)  # ABCO Foods was a false drop; the code-rule drop is not counted
    assert (s["unsure_n"], s["unsure_ok"]) == (1, 0)
    m = run_truth_eval.metrics([s])
    assert m["accepted %"] == 50 and m["false drops %"] == 50
