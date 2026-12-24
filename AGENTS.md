# The Fold: project rules

Global rules are in `~/.agents/RULES.md`. This file holds only what is specific to this project.

- Follow [AUTOMATION.md](AUTOMATION.md) for each edition and keep the publication schedule.
- GitHub Pages serves `main`, so merging publishes. Stage live site changes together before merging.
- Check script syntax locally, and the changed edition and feed separately. Never publish to test a change.
- Run `~/.agents/qa plan`, then `~/.agents/qa run --task ID`. On the final candidate run `~/.agents/qa merge --task ID`.
