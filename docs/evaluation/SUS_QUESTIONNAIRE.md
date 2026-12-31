# System Usability Scale (SUS) questionnaire

Give each participant a short task script first (choose a profile, set rain on/off, get a route to a
destination, read the explanation, report a blocked path). Then ask them to rate each statement from
**1 (strongly disagree)** to **5 (strongly agree)**.

1. I think that I would like to use this system frequently.
2. I found the system unnecessarily complex.
3. I thought the system was easy to use.
4. I think that I would need the support of a technical person to be able to use this system.
5. I found the various functions in this system were well integrated.
6. I thought there was too much inconsistency in this system.
7. I would imagine that most people would learn to use this system very quickly.
8. I found the system very cumbersome to use.
9. I felt very confident using the system.
10. I needed to learn a lot of things before I could get going with this system.

Scoring (done by `scripts/score_sus.py`): odd items contribute `answer - 1`, even items `5 - answer`;
sum x 2.5 gives 0-100. Target for this project: mean >= 68.

Record answers under an anonymous id (P01, P02, ...) and an optional group (e.g. wheelchair, crutch,
stroller, pedestrian) in `evaluation/usability/sus_responses.csv`. Do not collect names. Keep the raw file out
of Git if it could identify anyone; publish only the aggregated `sus_summary.json`.
Obtain consent before the session and tell participants they can stop at any time.
