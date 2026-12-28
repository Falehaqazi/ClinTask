import json
import os
import sys
import tempfile

os.environ.setdefault("CLINTASK_DB", os.path.join(tempfile.mkdtemp(), "test.db"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from clintask_agents.agent import root_agent
from tools.notes_tool import manage_notes
from tools.schedule_tool import manage_schedule
from tools.task_tool import manage_task


def call(tool, **kwargs):
    return json.loads(tool(**kwargs))


def test_task_life_cycle():
    task = call(manage_task, action="create", title="Repeat lactate", priority="high")
    call(manage_task, action="update", task_id=str(task["id"]), status="completed")
    assert task["id"] in [t["id"] for t in call(manage_task, action="list", status="completed")]
    assert call(manage_task, action="delete", task_id=str(task["id"])) == {"deleted": True}
    assert "error" in call(manage_task, action="delete", task_id=str(task["id"]))


def test_schedule_and_notes():
    event = call(manage_schedule, action="create", title="Clinic", start_time="2026-12-30 09:00")
    assert event["id"] in [e["id"] for e in call(manage_schedule, action="list")]
    note = call(manage_notes, action="create", title="Bed 4", content="Awaiting ECG", tags="cardiac")
    assert call(manage_notes, action="read", note_id=str(note["id"]))["content"] == "Awaiting ECG"
    assert note["id"] in [n["id"] for n in call(manage_notes, action="list", tag="cardiac")]


def test_unknown_action_and_bad_id_return_errors():
    assert "error" in call(manage_task, action="archive")
    assert "error" in call(manage_notes, action="read", note_id="abc")


def test_agents_are_wired_up():
    tools = {a.name: a.tools[0].__name__ for a in root_agent.sub_agents}
    assert tools == {
        "task_manager_agent": "manage_task",
        "schedule_agent": "manage_schedule",
        "notes_agent": "manage_notes",
        "triage_agent": "triage_clinical_note",
    }
