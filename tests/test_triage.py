import os
import sys
import tempfile

import pytest

os.environ["CLINTASK_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from db.database import list_triage_log
from tools.triage_tool import risk_level, score_vitals, triage_clinical_note

NORMAL = dict(respiratory_rate=16, spo2=98, on_oxygen=False, systolic_bp=120,
              heart_rate=80, temperature=37.0, consciousness="Alert")


def triage(age=50, gender="male", chief_complaint="fever", **changes):
    return triage_clinical_note(age=age, gender=gender, chief_complaint=chief_complaint,
                                **{**NORMAL, **changes})


# Both sides of every cut-off on the RCP scoring chart.
CHART = {
    "respiratory_rate": [(8, 3), (9, 1), (11, 1), (12, 0), (20, 0), (21, 2), (24, 2), (25, 3)],
    "spo2": [(91, 3), (92, 2), (93, 2), (94, 1), (95, 1), (96, 0), (100, 0)],
    "on_oxygen": [(True, 2), (False, 0)],
    "systolic_bp": [(90, 3), (91, 2), (100, 2), (101, 1), (110, 1), (111, 0), (219, 0), (220, 3)],
    "heart_rate": [(40, 3), (41, 1), (50, 1), (51, 0), (90, 0), (91, 1), (110, 1), (111, 2), (130, 2), (131, 3)],
    "temperature": [(35.0, 3), (35.1, 1), (36.0, 1), (36.1, 0), (38.0, 0), (38.1, 1), (39.0, 1), (39.1, 2)],
    "consciousness": [("Alert", 0), ("Confusion", 3), ("Verbal", 3), ("Pain", 3), ("Unresponsive", 3)],
}


@pytest.mark.parametrize("name,value,points", [(n, v, p) for n, rows in CHART.items() for v, p in rows])
def test_matches_the_chart(name, value, points):
    assert score_vitals(**{name: value}) == {name: points}


@pytest.mark.parametrize("spo2,on_oxygen,points", [
    (83, False, 3), (84, False, 2), (85, False, 2), (86, False, 1), (87, False, 1), (88, False, 0),
    (92, True, 0), (93, False, 0), (99, False, 0), (93, True, 1), (94, True, 1), (95, True, 2),
    (96, True, 2), (97, True, 3)])
def test_scale_2(spo2, on_oxygen, points):
    assert score_vitals(spo2=spo2, on_oxygen=on_oxygen, spo2_scale2=True)["spo2"] == points


def test_risk_bands():
    assert risk_level({"a": 2, "b": 2}) == "LOW"
    assert risk_level({"a": 3}) == "LOW-MEDIUM"
    assert risk_level({"a": 2, "b": 2, "c": 1}) == "MEDIUM"
    assert risk_level({"a": 3, "b": 3}) == "MEDIUM"
    assert risk_level({"a": 3, "b": 2, "c": 2}) == "HIGH"


def test_one_very_abnormal_vital_sign_is_not_low():
    result = triage(heart_rate=140)
    assert result["news2_score"] == 3
    assert result["risk"] == "LOW-MEDIUM"


def test_missing_vital_signs_are_not_assumed_normal():
    result = triage(spo2=None, consciousness=None)
    assert result["status"] == "incomplete"
    assert result["missing"] == ["spo2", "consciousness"]
    assert "risk" not in result
    assert "spo2" not in result["parameter_scores"]
    assert "cannot be called low" in result["response"]


def test_missing_vital_signs_do_not_hide_a_high_score():
    result = triage(temperature=None, respiratory_rate=30, spo2=88, systolic_bp=85)
    assert result["minimum_risk"] == "HIGH"
    assert "Emergency" in result["response"]


@pytest.mark.parametrize("changes", [dict(temperature=100.4), dict(spo2=104), dict(consciousness="ok")])
def test_impossible_values_are_sent_back(changes):
    assert triage(**changes)["status"] == "invalid"


def test_not_for_children_or_pregnancy():
    assert triage(age=15)["status"] == "not_applicable"
    assert triage(age=30, gender="female", pregnant=True)["status"] == "not_applicable"
    assert triage(age=16)["status"] == "scored"


def test_age_and_gender_never_change_the_score():
    results = [triage(age=a, gender=g, heart_rate=115, chief_complaint="chest pain")
               for a in (20, 60, 90) for g in ("male", "female", "other")]
    assert len({(r["news2_score"], r["risk"]) for r in results}) == 1


def test_equity_prompts():
    assert triage(age=80)["equity_prompts"]
    assert triage(gender="female", chief_complaint="Chest tightness")["equity_prompts"]
    assert triage()["equity_prompts"] == []


def test_result_is_logged_without_a_name():
    result = triage(heart_rate=140)
    row = list_triage_log(1)[0]
    assert row["id"] == result["log_id"]
    assert row["result"]["parameter_scores"]["heart_rate"] == 3
    assert "name" not in row["result"]
