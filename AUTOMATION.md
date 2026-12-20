# The Fold Automation Notes

## Edition output

- Follow `EDITORIAL_STYLE.md`, including the approximately 3,000-word target, looser conversational flow, and Matter-compatible semantic HTML.
- Do not fetch or publish the former BTC-GBP, BRL-GBP, or VWRP market snapshot.
- Publish the same final HTML to both `index.html` and the permanent dated archive path.

## Template and checks

- Build every edition from `TEMPLATE.html`. This replaces any instruction to use `index.html` or older archives as the visual template: those pages are previous outputs, and archives before 17 October 2026 use the retired design.
- Copy the template's `<head>` font links and `<style>` block exactly, keep `<meta name="fold-template" content="2026-10">`, and replace every `{{PLACEHOLDER}}`.
- Keep the `<title>` and `og:title` exactly `The Fold — YYYY-MM-DD`; RSS readers and the checker rely on it.
- After writing both files and before committing, run `python3 scripts/check_edition.py index.html`.
  - Any `ERROR` blocks publication: fix the edition and run the check again.
  - Review each `WARNING` (word count, contrast formulas, meta-comments, attribution scaffolding) and rewrite the flagged sentence unless it is a false positive.
- Include the checker's final summary line in the run report.

## Feed (RSS)

Editions reach Leo's Feed app through Feedbin, by RSS. There is no Matter step any more.

- After the check passes, run `python3 scripts/build_feed.py`. It rebuilds `feed.xml` from the 30 newest archive editions, newest first, with the full edition HTML in `content:encoded`.
- Each item's `guid` is the permanent archive URL. Never change it for a published edition. Feedbin de-duplicates on it, so rebuilding is safe.
- Commit `feed.xml` in the same commit as the edition, then push.
- After pushing, check `xmllint --noout feed.xml`. Report the feed URL `https://leonardoresston.github.io/thefold/feed.xml` and the edition's guid in the run report.

## Daily run

Codex runs the daily task on the Mac Mini at **04:00 Europe/London**. Use the named timezone so the run stays at 04:00 through daylight saving changes. The scheduled task runs `scripts/run_daily.sh` from the production checkout on `main` and reports its output and exit status in the Codex run. Disable the former launchd job when activating the Codex schedule to avoid duplicate runs.

The script requires a clean tracked checkout and a signed-in Google OAuth session in `agy`. It pins Gemini 4 Neon High (`gemini-4-neon-high`), excludes inherited API and cloud billing credentials, and disables credit spending for the turn. A model mismatch, authentication failure, or failed turn, including exhausted included usage, stops the run before publication.

Gemini writes the edition from `scripts/daily_prompt.md` in sandboxed accept-edits mode with a 2,400-second timeout. The script validates the HTML and scheduled edition date. Each of the two allowed repair attempts starts a fresh session with the date, edition paths and errors, using a 1,200-second timeout. A failed run may leave draft files in the checkout for review. Once validation passes, the script rebuilds and validates the feed, commits the three publication files together and pushes to `origin/main`.
