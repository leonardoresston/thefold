# Project instructions

## Release cadence

Validate and merge small changes without a separate release. Ship the combined changes on request, at feature or milestone completion, at explicit session wrap-up, or immediately for urgent fixes. Keep scheduled editions on the existing publication schedule. Follow AUTOMATION.md for each edition. GitHub Pages serves main, so stage live site changes together before merging.

## Automated QA

Use the shared risk levels in `~/.agents/RULES.md`. From here run `~/.agents/qa plan`,
then `~/.agents/qa run --task ID` and `~/.agents/qa merge --task ID` for the candidate.
Check script syntax locally. Validate the changed edition and feed separately where applicable. Keep live publication and the schedule separate from QA.
Automated output covers only the named checks. Record missing workflow checks and review in the handoff. Keep delivery separate.
