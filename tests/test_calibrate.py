"""Tests for flashbrief.calibrate, using tiny hand-made TEST data (not real or synthetic-panel data)."""
import pytest
from flashbrief.calibrate import (TOWN_QUESTION as T, calibrate, effective_n, parse_csv_rows,
                                  rake_town, real_dists_from_summary)

Q = "Heating?"


def rows(spec):  # spec: [(town, answer, count)]
    return [{T: t, Q: a} for t, a, n in spec for _ in range(n)]


def test_matching_target_leaves_weights_at_one():
    r = rows([("A", "oil", 5), ("B", "gas", 5)])
    w, used, unc = rake_town(r, {"A": .5, "B": .5})
    assert all(abs(x - 1) < 1e-9 for x in w) and not unc


def test_skewed_town_mix_is_corrected():
    r = rows([("A", "oil", 15), ("B", "gas", 5)])           # 75/25
    c = calibrate(r, {"A": .5, "B": .5})
    assert c.town_after["A"] == pytest.approx(50, abs=1e-6)
    assert c.town_after["B"] == pytest.approx(50, abs=1e-6)
    h = next(q for q in c.questions if q["question"] == Q)
    assert h["before"]["oil"] == pytest.approx(75) and h["after"]["oil"] == pytest.approx(50)


def test_uncovered_town_is_reported_and_dropped():
    r = rows([("A", "oil", 6), ("B", "gas", 4)])
    c = calibrate(r, {"A": .4, "B": .4, "C": .2})
    assert c.uncovered_towns == ["C"] and "C" not in c.target_shares
    assert sum(c.target_shares.values()) == pytest.approx(1)
    assert any("C" in w for w in c.warnings)


def test_weight_cap_and_effective_n_warning():
    r = rows([("A", "oil", 19), ("B", "gas", 1)])           # B would need ~10x
    c = calibrate(r, {"A": .5, "B": .5})
    assert max(c.weights) <= 4.0 + 1e-6 or max(c.weights) < 5      # capped (then renormalized)
    assert sum(c.weights) / len(c.weights) == pytest.approx(1)
    assert c.effective_n < len(r) and any("cap" in w or "Heavy" in w for w in c.warnings)


def test_scoring_against_real_responses():
    r = rows([("A", "oil", 15), ("B", "gas", 5)])
    real = {Q: {"oil": 50.0, "gas": 50.0}}
    c = calibrate(r, {"A": .5, "B": .5}, real_dists=real)
    assert c.mae_after < c.mae_before and c.mae_after == pytest.approx(0, abs=1e-6)


def test_effective_n_of_equal_weights_is_n():
    assert effective_n([1.0] * 10) == pytest.approx(10)


def test_parse_csv_rows_matches_columns_loosely():
    text = "Here you go:\n```csv\nWhich town do you live in?,heating?,junk\nLee,oil,x\nAdams,gas,y\n```"
    out = parse_csv_rows(text, [T, Q])
    assert out == [{T: "Lee", Q: "oil"}, {T: "Adams", Q: "gas"}]


def test_real_dists_from_summary():
    d = real_dists_from_summary({"choice_questions": {Q: {"oil": 3, "gas": 1}}})
    assert d[Q] == {"oil": 75.0, "gas": 25.0}
