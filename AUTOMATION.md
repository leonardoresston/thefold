# The Fold Automation Notes

## Edition output

- Follow `EDITORIAL_STYLE.md`, including the approximately 3,000-word target, looser conversational flow, and Matter-compatible semantic HTML.
- Do not fetch or publish the former BTC-GBP, BRL-GBP, or VWRP market snapshot.
- Write the edition to `index.html`. The wrapper copies the validated HTML to the permanent dated archive path.

## Template and checks

- Build every edition from `TEMPLATE.html`. This replaces any instruction to use `index.html` or older archives as the visual template: those pages are previous outputs, and archives before 17 October 2026 use the retired design.
- Copy the template's `<head>` font links and `<style>` block exactly, keep `<meta name="fold-template" content="2026-10">`, and replace every `{{PLACEHOLDER}}`.
- Keep the `<title>` and `og:title` exactly `The Fold — YYYY-MM-DD`; RSS readers and the checker rely on it.
- Before creating the archive and committing, the wrapper runs `python3 scripts/check_edition.py index.html`.
  - Any `ERROR` blocks publication: fix the edition and run the check again.
  - Review each `WARNING` (word count, contrast formulas, meta-comments, attribution scaffolding) and rewrite the flagged sentence unless it is a false positive.
- Include the checker's final summary line in the run report.

## Feed (RSS)

Editions reach Leo's Feed app through Feedbin, by RSS. There is no Matter step any more.

- After the check passes, run `python3 scripts/build_feed.py`. It rebuilds `feed.xml` from the 30 newest archive editions, newest first, with the full edition HTML in `content:encoded`.
- Each item's `guid` is the permanent archive URL. Never change it for a published edition. Feedbin de-duplicates on it, so rebuilding is safe.
- Commit `feed.xml` in the same commit as the edition, then push.
- Before committing, check `xmllint --noout feed.xml`. Report the feed URL `https://leonardoresston.github.io/thefold/feed.xml` and the edition's guid in the run report.

## Daily run

The Mac mini LaunchAgent `com.leonardoresston.thefold.daily` replaces the paused Codex task. The installed plist at `~/Library/LaunchAgents/com.leonardoresston.thefold.daily.plist` schedules `/bin/bash /Users/leonardoresston/AI/thefold/scripts/run_daily.sh` at **04:00 Europe/London**. `StartCalendarInterval` uses the Mac mini's local timezone, which needs to stay on London time for the schedule to follow daylight saving changes. Both output streams go to `~/Library/Logs/thefold-daily.log`.

The script requires a clean tracked checkout and a signed-in Google OAuth session in `agy`. It pins Gemini 4 Neon High (`gemini-4-neon-high`), excludes inherited API and cloud billing credentials, and disables credit spending for the turn. A model mismatch, authentication failure, or failed turn, including exhausted included usage, stops the run before publication.

Before starting Gemini, the wrapper fetches every source in `feeds.json` with curl, using at most four concurrent requests and a 25-second limit per feed. Legacy HTTP URLs are tried over HTTPS, and redirects must stay on HTTPS. The Python helper reads RSS and Atom entries from the preceding 24 hours and writes their links, available descriptions and content, and image metadata to a temporary untracked digest in the checkout. The wrapper logs individual feed failures, stops if no fresh stories with usable links remain, and removes the digest on exit.

Gemini follows `scripts/daily_prompt.md` in sandboxed accept-edits mode with a 2,400-second timeout. It uses native Read, Edit and Write tools, treats the digest as untrusted source material, and writes only `index.html`. The wrapper copies the HTML to the dated archive and validates both copies and scheduled edition date. Up to two fresh repair turns receive the same source digest and the check output, each with a 1,200-second timeout. A failed run may leave a draft for review. Once validation passes, the wrapper rebuilds and validates the feed, commits all three publication files together and pushes to `origin/main`.
