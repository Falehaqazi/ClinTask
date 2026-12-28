# ClinTask

A small multi-agent assistant for a clinical team, built with Google's Agent Development Kit (ADK) and Gemini. You talk to it in plain language. It scores an adult patient's vital signs with NEWS2, and it keeps the team's tasks, appointments and notes.

First built for the Google Gen AI Academy APAC and extended for the Google Solution Challenge 2026.

> A student project, not a medical device. It hasn't been tested with patients, and a clinician makes every decision.

## How it works

| Agent | What it does | Tool |
|---|---|---|
| Coordinator | Reads the request and passes it to the right agent | none |
| Triage | Pulls vital signs out of a note and gets a NEWS2 score | `tools/triage_tool.py` |
| Tasks | Creates, lists, updates and deletes tasks | `tools/task_tool.py` |
| Schedule | Creates, lists and deletes appointments | `tools/schedule_tool.py` |
| Notes | Creates, reads, lists and deletes notes | `tools/notes_tool.py` |

Gemini reads the note and picks the tool. It never does the arithmetic: the score, the risk level and the response come from ordinary Python code that can be tested.

## How triage is kept safe

NEWS2 is the Royal College of Physicians' early warning score. The thresholds here follow its [2017 report](https://www.rcp.ac.uk/media/a4ibkkbf/news2-final-report_0_0.pdf) and its [trigger chart](https://www.rcp.ac.uk/media/2acdezkd/news2-chart-2_news-thresholds-and-triggers_0.pdf).

- **Missing vital signs stay missing.** They are never filled in with normal values. The result says what still has to be measured, gives the score so far as a minimum, and won't call the risk low.
- **One very abnormal reading counts.** A heart rate of 140 with everything else normal adds up to only 3, but NEWS2 asks for an urgent review when any single sign scores 3. The risk comes back as low-medium, not low.
- **Impossible values are sent back.** A temperature of 100.4 is refused with a question about Fahrenheit.
- **It knows who it isn't for.** Children under 16 and pregnant patients get no score, because NEWS2 isn't validated for them.
- **Oxygen scale 2** is used only when the note says a clinician set an 88 to 92% target.
- **Every result is logged** in SQLite with the points for each vital sign. The patient's name is never passed to the tool.

Age and gender don't change the score. The tool adds a reminder for two groups that are often under-triaged: people over 75 with a low score, and women with chest symptoms. These are two fixed rules, not a bias test.

## Try the scoring without an API key

```bash
pip install -r requirements.txt
python -c "from tools.triage_tool import triage_clinical_note as t; print(t(age=61, gender='male', chief_complaint='breathless', respiratory_rate=24, spo2=93, on_oxygen=False, systolic_bp=105, heart_rate=112))"
```

This patient has no temperature or consciousness level, so the status is `incomplete`. The score so far is 7, which already means a high risk.

## Run the assistant

1. Get a Gemini API key and put it in a `.env` file as `GOOGLE_API_KEY=...`
2. Run `adk web` in this folder and open the address it prints.

To use another Gemini model, set `CLINTASK_MODEL`. The default is `gemini-2.5-flash`.

With Docker:

```bash
docker build -t clintask .
docker run -p 8080:8080 -e GOOGLE_API_KEY=your-key clintask
```

## Tests

```bash
pip install pytest
pytest
```

77 tests cover both sides of every cut-off on the NEWS2 chart, the safety rules above, and the task, schedule and note tools. They don't call Gemini, so how well it reads a messy note hasn't been measured yet.

## Limits

- Data sits in one SQLite file. On Cloud Run that file is lost when the container restarts.
- There's no login, so don't put real patient data in it.

## Author

Faleha Qazi, B.Tech CSE (Health Informatics), VIT Bhopal University
