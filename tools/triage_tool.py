"""
Triage tool: NEWS2 early warning score with a logged result.

Thresholds follow the Royal College of Physicians NEWS2 charts (2017):
https://www.rcp.ac.uk/media/a4ibkkbf/news2-final-report_0_0.pdf

The score is plain arithmetic. The language model only pulls the vitals out of
the note; it never works out the score or the risk level itself.
"""

import os
import sys
from typing import Optional

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from db.database import log_triage

# Values outside these limits are almost always a typo or the wrong unit
# (for example a temperature typed in Fahrenheit), so they are sent back.
PLAUSIBLE = {
    "respiratory_rate": (1, 80),
    "spo2": (40, 100),
    "systolic_bp": (30, 300),
    "heart_rate": (15, 300),
    "temperature": (24.0, 45.0),
}

CONSCIOUSNESS = {"alert", "confusion", "confused", "verbal", "voice", "pain", "unresponsive"}

RESPONSE = {
    "LOW": "Ward-level review by a registered nurse, who decides how often to monitor.",
    "LOW-MEDIUM": "One vital sign scores 3 on its own. Urgent review by a ward clinician to find the cause.",
    "MEDIUM": "Urgent review by a clinician or team skilled in assessing acutely ill patients.",
    "HIGH": "Emergency assessment by a team that includes critical care skills.",
}


def _band(value, steps, above):
    """Return the score of the first (upper limit, score) step the value fits."""
    for limit, score in steps:
        if value <= limit:
            return score
    return above


def score_vitals(respiratory_rate=None, spo2=None, on_oxygen=None, systolic_bp=None,
                 heart_rate=None, temperature=None, consciousness=None, spo2_scale2=False):
    """Score each vital sign that was given. Missing ones are left out, not guessed."""
    scores = {}
    if respiratory_rate is not None:
        scores["respiratory_rate"] = _band(respiratory_rate, [(8, 3), (11, 1), (20, 0), (24, 2)], 3)
    if spo2 is not None:
        if not spo2_scale2:
            scores["spo2"] = _band(spo2, [(91, 3), (93, 2), (95, 1)], 0)
        elif spo2 <= 92:
            scores["spo2"] = _band(spo2, [(83, 3), (85, 2), (87, 1)], 0)
        elif on_oxygen:
            # Scale 2: too much oxygen is also a risk, so high readings score.
            scores["spo2"] = _band(spo2, [(94, 1), (96, 2)], 3)
        else:
            scores["spo2"] = 0
    if on_oxygen is not None:
        scores["on_oxygen"] = 2 if on_oxygen else 0
    if systolic_bp is not None:
        scores["systolic_bp"] = _band(systolic_bp, [(90, 3), (100, 2), (110, 1), (219, 0)], 3)
    if heart_rate is not None:
        scores["heart_rate"] = _band(heart_rate, [(40, 3), (50, 1), (90, 0), (110, 1), (130, 2)], 3)
    if temperature is not None:
        scores["temperature"] = _band(round(temperature, 1), [(35.0, 3), (36.0, 1), (38.0, 0), (39.0, 1)], 2)
    if consciousness is not None:
        scores["consciousness"] = 0 if consciousness.strip().lower() == "alert" else 3
    return scores


def risk_level(scores):
    """NEWS2 risk band. Any single vital sign scoring 3 lifts a low total."""
    total = sum(scores.values())
    if total >= 7:
        return "HIGH"
    if total >= 5:
        return "MEDIUM"
    if 3 in scores.values():
        return "LOW-MEDIUM"
    return "LOW"


def _problems(vitals):
    found = []
    for name, (low, high) in PLAUSIBLE.items():
        value = vitals[name]
        if value is not None and not low <= value <= high:
            hint = " Is it in Fahrenheit?" if name == "temperature" and value > high else ""
            found.append(f"{name}={value} is outside {low} to {high}.{hint}")
    level = vitals["consciousness"]
    if level is not None and level.strip().lower() not in CONSCIOUSNESS:
        found.append(f"consciousness={level!r} should be Alert, Confusion, Verbal, Pain or Unresponsive.")
    return found


def _equity_prompts(age, gender, chief_complaint, risk):
    """Two reminders for groups that are known to be under-triaged. Not a bias test."""
    prompts = []
    if age > 75 and risk == "LOW":
        prompts.append("Over 75 with a low score: check that symptoms are not under-reported.")
    if gender.strip().lower() in {"female", "f", "woman"} and "chest" in chief_complaint.lower():
        prompts.append("Woman with chest symptoms: cardiac causes are often under-triaged, so review by hand.")
    return prompts


def triage_clinical_note(
    age: int,
    gender: str,
    chief_complaint: str,
    respiratory_rate: Optional[int] = None,
    spo2: Optional[int] = None,
    on_oxygen: Optional[bool] = None,
    systolic_bp: Optional[int] = None,
    heart_rate: Optional[int] = None,
    temperature: Optional[float] = None,
    consciousness: Optional[str] = None,
    spo2_scale2: bool = False,
    pregnant: bool = False,
) -> dict:
    """Work out a NEWS2 score and risk level from a patient's vital signs.

    Leave out any vital sign the note does not give. Never fill in a normal value.

    Args:
        age: Age in years.
        gender: Gender as written in the note.
        chief_complaint: Main problem, in a few words.
        respiratory_rate: Breaths per minute.
        spo2: Oxygen saturation in percent.
        on_oxygen: True if on supplemental oxygen, False if on room air.
        systolic_bp: Systolic blood pressure in mmHg.
        heart_rate: Beats per minute.
        temperature: Body temperature in Celsius.
        consciousness: Alert, Confusion (new), Verbal, Pain or Unresponsive.
        spo2_scale2: True only if a clinician has set an 88 to 92% target range.
        pregnant: True if the patient is pregnant.

    Returns:
        dict: status is "scored", "incomplete", "invalid" or "not_applicable".
    """
    if age < 16 or pregnant:
        return {
            "status": "not_applicable",
            "reason": "NEWS2 is not validated for children under 16 or in pregnancy. "
                      "Use a paediatric or maternity early warning score.",
        }

    vitals = {
        "respiratory_rate": respiratory_rate, "spo2": spo2, "on_oxygen": on_oxygen,
        "systolic_bp": systolic_bp, "heart_rate": heart_rate, "temperature": temperature,
        "consciousness": consciousness,
    }
    problems = _problems(vitals)
    if problems:
        return {"status": "invalid", "problems": problems}

    scores = score_vitals(**vitals, spo2_scale2=spo2_scale2)
    missing = [name for name, value in vitals.items() if value is None]
    risk = risk_level(scores)
    result = {
        "status": "incomplete" if missing else "scored",
        "age": age,
        "gender": gender,
        "chief_complaint": chief_complaint,
        "vitals": vitals,
        "spo2_scale": 2 if spo2_scale2 else 1,
        "parameter_scores": scores,
        "news2_score": sum(scores.values()),
        "equity_prompts": _equity_prompts(age, gender, chief_complaint, risk),
    }
    if missing:
        # A partial total can only go up, so it is a floor and never reassuring.
        result["missing"] = missing
        result["minimum_risk"] = risk
        result["response"] = "Measure the missing vital signs before relying on this. " + (
            RESPONSE[risk] if risk != "LOW" else "The risk cannot be called low yet.")
    else:
        result["risk"] = risk
        result["response"] = RESPONSE[risk]
    result["log_id"] = log_triage(result)
    return result
