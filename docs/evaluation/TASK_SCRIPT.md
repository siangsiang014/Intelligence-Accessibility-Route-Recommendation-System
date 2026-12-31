# Usability session script

For the facilitator. One participant at a time, about 20 minutes. At least 8 participants (design report); include
1-2 people with real mobility limitations if they volunteer.

## Before
1. Open the app and run each task yourself once with today's data. Replace a place if it has no route.
2. Give the information sheet and collect the signed consent form.
3. Give the next code (P01, P02, ...) and a profile role: rotate wheelchair, crutch, stroller, pedestrian.
4. Say: "We are testing the app, not you. Please say what you are thinking. I can only help if you are stuck."

## Tasks
Read the task aloud. Record `yes` if completed without help, `no` if not completed or if you had to help, and leave the
cell blank if the task was not attempted.

| Column | Task to read aloud | Completed when |
|---|---|---|
| task1 | "Find a route from N28A to N28 for your profile in dry weather, and tell me why the app chose it." | Route shown and the participant gives the reason from the explanation |
| task2 | "It starts raining. Get the route again and tell me what changed, if anything." | Rain is on, route requested again, change (or no change) described correctly |
| task3 | "Open the N28A floor plan and find Makmal Pengajaran 2." | The room is opened or pointed at on the plan |
| task4 | "Use your current location as the start, then stop sharing it. Next, choose a start by hand." | Tracking started and stopped, or permission denied, and a start chosen by hand |
| task5 | "You found a blocked path. Report it." | The report is accepted; the facilitator rejects the test report afterwards |

## After
1. Ask the participant to fill in the [SUS questionnaire](SUS_QUESTIONNAIRE.md) before any discussion.
2. Ask: "What was the hardest part?" and "What would you change first?" Write short notes without names.
3. Enter the row in `evaluation/usability/sus_responses.csv` (columns in `sus_responses_template.csv`).

State in the report which data the app used (example or surveyed) and that most participants are not the real target
users. Fix problems between rounds, not between participants of the same round.
