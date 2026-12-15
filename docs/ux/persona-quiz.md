# Persona quiz: one screenshot, one question, one right answer

Part of the UI gate ([gate.md](gate.md), section 3.2). Ported from the pilot, where a fail reopened the screen.

How to run: a fresh screenshot at the persona's viewport, 100% zoom, nothing scrolled. A cold `persona-tester` (`.claude/agents/persona-tester.md`, Haiku) gets only the screenshot, the persona line and the question. Pass = both parts of the expected answer, in its own words, in two sentences. A fail reopens the screen. Log each run in `docs/ux/rounds.md`.

Builders never see this file's questions as test strings: findings go back as a class of problem ("the reader could not find the send action").

Persona lines:
- CR: "You are a branch recruiter at Carbon Bank. You distrust AI scores. You must send the right people for this job to the Risk Committee today." 1366x768.
- SR: "You are a technical recruiter at Silico, an outsourcing firm. A client wants a blind shortlist of engineers within 4 hours." 1440x900.
- RC: "You sit on Carbon Bank's Risk Committee. Someone emailed you this link. You have no account." 1366x768.
- VP: "You are a VP of Engineering at a client of Silico. Someone sent you this link." 1440x900.
- J: "You are a course jury member. Nobody has shown you this product. You have five minutes." Either viewport.

| Screen | Persona | Question | Expected answer (both parts) |
|---|---|---|---|
| Home, first visit | J | What is this product for, and what do you do first? | Ranking CVs against jobs; follow the guide's first step or open a job. |
| Home | CR | What needs you right now, and how do you start a new role? | Names the top "Needs you" line; the new-job button. |
| Job list | CR | Who is the strongest person here, and how do you send people to Risk? | The top row's name and its percent; the send button with its count. |
| Job list | SR | How many engineers are about to go out, and which button sends them? | The count on the primary button; that button. |
| Job list, one flagged row | CR | Is anything wrong with a CV here, and where would you look? | Names the flagged row; open that row. |
| Evidence pane | CR | Why does this person have this score, and what is missing? | The must-haves count; names one missing item. |
| Evidence pane with a finding | CR | What was found in this CV, and what can you do about it? | Names a finding bullet; exclude or clear. |
| New job, step 1 | SR | What goes on this screen, and which button continues? | The role description text; the draft button. |
| New job, step 2 | SR | Has any engineer been ranked yet, and what happens when you press the main button? | No; the demand is created and the CVs already held get ranked for it. |
| New job, step 2, 15 must-haves | SR | How many must-haves are there, and can you remove one? | The count in the heading; the remove icon on a line. |
| Send modal | SR | What will the client not see, and who receives this? | Names, contact details and profile links; the client lead named under `Send to`. |
| Send modal | CR | Who receives this, and what do you click? | The Branch Manager and the Risk Committee; the send button. |
| Shortlists | CR | Who decided what for the first candidate, and what do you do next? | Each reviewer's answer; the next-step button. |
| Guest page, Carbon | RC | Which job is this for, and what do you do for the first candidate? | The job title; approve, hold or decline. |
| Guest page, Silico | VP | Who sent this, and how do you ask to interview Engineer 1? | Silico; the interview button. |
| Inspector | J | Is the AI on, and what did the last run cost? | The status line; the cost-per-run tile. |

Also fail the screen when the answer under "what confuses me" names a label, tag or icon the persona had to guess.
