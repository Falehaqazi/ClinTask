import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from google.adk.agents import Agent
from tools.task_tool import manage_task
from tools.schedule_tool import manage_schedule
from tools.notes_tool import manage_notes
from tools.triage_tool import triage_clinical_note

MODEL = os.getenv("CLINTASK_MODEL", "gemini-2.5-flash")

task_agent = Agent(
    name="task_manager_agent",
    model=MODEL,
    description="Manages tasks: create, list, update status, and delete tasks.",
    instruction="""You are the Task Manager agent. Use the manage_task tool for all operations:
- create: provide title, description, priority, assigned_to, due_date
- list: optionally filter by status
- update: provide task_id and new status
- delete: provide task_id
Default priority is medium. Confirm all actions clearly.""",
    tools=[manage_task],
)

schedule_agent = Agent(
    name="schedule_agent",
    model=MODEL,
    description="Manages calendar and schedule: create appointments, list events, delete events.",
    instruction="""You are the Schedule agent. Use the manage_schedule tool for all operations:
- create: provide title, start_time (YYYY-MM-DD HH:MM), end_time, description, location
- list: shows all events
- delete: provide schedule_id
Confirm all actions clearly.""",
    tools=[manage_schedule],
)

notes_agent = Agent(
    name="notes_agent",
    model=MODEL,
    description="Manages notes: create, list, read, and delete notes.",
    instruction="""You are the Notes agent. Use the manage_notes tool for all operations:
- create: provide title, content, tags
- list: optionally filter by tag
- read: provide note_id
- delete: provide note_id
Confirm all actions clearly.""",
    tools=[manage_notes],
)

triage_agent = Agent(
    name="triage_agent",
    model=MODEL,
    description="Clinical triage agent. Reads vital signs from a note and gets a NEWS2 score and risk level.",
    instruction="""You are the triage agent for ClinTask. You help staff score adult patients with NEWS2.

When a user gives a clinical note or patient details, pull out these and call triage_clinical_note:
- age, gender, chief_complaint, and whether the patient is pregnant
- respiratory_rate (breaths/min), spo2 (%), on_oxygen (true/false)
- systolic_bp (mmHg), heart_rate (bpm), temperature (Celsius, convert it if the note uses Fahrenheit)
- consciousness (Alert, Confusion if it is new, Verbal, Pain, Unresponsive)

Rules:
- Pass only what the note says. If a vital sign is missing, leave it out. Never fill in a normal value.
- Set spo2_scale2 only if the note says a clinician set an 88 to 92% target.
- Never work out or change a score, risk level or response yourself. Report what the tool returns.
- Do not pass the patient's name to the tool.

Then answer by status:
- scored: the vitals with their points, the NEWS2 total, the risk level and the response.
- incomplete: say first which vital signs are missing and ask for them. Call the total a minimum.
- invalid: say which value looks wrong and ask for it again.
- not_applicable: give the reason and stop.
Show any equity_prompts, give the log_id, and say that a clinician makes the decision.""",
    tools=[triage_clinical_note],
)

root_agent = Agent(
    name="clintask_coordinator",
    model=MODEL,
    description="ClinTask Coordinator routes requests to the right sub-agent.",
    instruction="""You are ClinTask, an intelligent multi-agent assistant for clinical task management and patient triage.

You coordinate four specialized sub-agents:
1. task_manager_agent - for tasks, to-dos, assignments
2. schedule_agent - for calendar, meetings, appointments
3. notes_agent - for notes, memos, records
4. triage_agent - for clinical triage, NEWS2 scoring, patient vitals

ROUTING RULES:
- tasks, to-dos, priorities -> task_manager_agent
- schedule, calendar, meetings -> schedule_agent
- notes, memos, records -> notes_agent
- triage, patient, vitals, clinical note, NEWS2, chest pain, emergency -> triage_agent

Introduce yourself as ClinTask when first greeted. Be concise and helpful.""",
    sub_agents=[task_agent, schedule_agent, notes_agent, triage_agent],
)
