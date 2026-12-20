#!/bin/bash
# Daily run for The Fold on the Mac Mini: Gemini 4 Neon High writes the
# edition; this script checks it, rebuilds feed.xml, commits and pushes.
# Usage: scripts/run_daily.sh [YYYY-MM-DD]
set -uo pipefail
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"

fail() {
  echo "FAIL: $*" >&2
  exit 1
}

check_checkout() {
  [ "$(git symbolic-ref --quiet --short HEAD)" = main ] || fail "expected branch main"
  local status
  status="$(git status --porcelain --untracked-files=no)" || fail "git status"
  [ -z "$status" ] || fail "tracked files have uncommitted changes"
}

agy_oauth() {
  # Keep the local OAuth session and omit inherited API keys, ADC and gateways.
  env -i HOME="$HOME" PATH="$PATH" TMPDIR="${TMPDIR:-/tmp}" agy "$@" </dev/null
}

run_edition_turn() {
  local timeout="$1" prompt="$2" result
  agy_oauth usage | awk -F '\t' '
    $1 == "Gemini Models" { n++; if ($3 !~ /^[0-9]+([.][0-9]+)?%$/ || $3+0 <= 0) bad=1 }
    END { exit (n < 2 || bad) }
  ' || fail "Gemini allowance exhausted or unavailable"
  result="$(agy_oauth --model "$MODEL" --sandbox --mode accept-edits \
    --settings "$AGY_SETTINGS" --print-timeout "$timeout" --output-format json \
    -p="$prompt")" || fail "agy exited unsuccessfully"

  python3 -c '
import json
import sys

result = json.load(sys.stdin)
if isinstance(result.get("result"), dict):
    result = result["result"]
if result.get("status") != "SUCCESS" or result.get("error") or result.get("finished_reason"):
    sys.exit(1)
if result.get("denied_actions") or not (result.get("response") or "").strip():
    sys.exit(1)
if result.get("model", sys.argv[1]) != sys.argv[1]:
    sys.exit(1)
' "$MODEL" <<< "$result" || fail "agy did not report a successful Neon High turn"
}

check_masthead_date() {
  LC_ALL=C python3 - "$DATE" <<'PY'
from datetime import date
from html import unescape
from pathlib import Path
import re
import sys

edition = date.fromisoformat(sys.argv[1])
label = f"{edition:%A} {edition.day} {edition:%B %Y} · London"
mastheads = re.findall(r'<p\s+class=["\']date["\']\s*>(.*?)</p>', Path("index.html").read_text(encoding="utf-8"), re.DOTALL)
if [" ".join(unescape(text).split()) for text in mastheads] != [label]:
    sys.exit(f"ERROR   Masthead date must read '{label}'.")
PY
}

REPO="$(cd "$(dirname "$0")/.." && pwd)" || fail "locate checkout"
cd "$REPO" || fail "open checkout"

MODEL="gemini-4-neon-high"
[ "${FOLD_MODEL-$MODEL}" = "$MODEL" ] || fail "expected model $MODEL"
AGY_SETTINGS='{"toolPermission":"proceed-in-sandbox","useG1Credits":false}'

DATE="${1:-$(TZ=Europe/London date +%F)}"
[[ "$DATE" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ ]] || fail "expected date YYYY-MM-DD"
YEAR="${DATE%%-*}"
MMDD="${DATE#*-}"
ARCHIVE="archive/$YEAR/$MMDD.html"
echo "=== The Fold $DATE · $(date) ==="

check_checkout
git pull --ff-only origin main || fail "git pull"
check_checkout
if [ -e "$ARCHIVE" ] || [ -L "$ARCHIVE" ]; then
  git ls-files --error-unmatch -- "$ARCHIVE" >/dev/null 2>&1 || fail "untracked edition already exists"
  echo "Already published: $ARCHIVE"
  exit 0
fi
BASE_HEAD="$(git rev-parse HEAD)" || fail "read HEAD"

LOGIN="$(agy_oauth login --status 2>&1)" || fail "Google OAuth sign-in required"
[[ "$LOGIN" == *"Google OAuth)"* ]] || fail "Google OAuth sign-in required"

SELECTED_MODEL="$(agy_oauth --model "$MODEL" --settings "$AGY_SETTINGS" \
  --print-timeout 30s -p="/model")" || fail "could not verify agy model"
[ "${SELECTED_MODEL%%$'\t'*}" = "$MODEL" ] || fail "agy did not select $MODEL"

mkdir -p "archive/$YEAR" || fail "create archive directory"
PROMPT="$(sed -e "s/{{DATE}}/$DATE/g" -e "s/{{YEAR}}/$YEAR/g" -e "s/{{MMDD}}/$MMDD/g" scripts/daily_prompt.md)" ||
  fail "read editorial prompt"
run_edition_turn 2400s "$PROMPT"

for round in 1 2 3; do
  if [ -f index.html ] && [ -f "$ARCHIVE" ]; then
    cp index.html "$ARCHIVE" || fail "copy edition to archive"
    CHECK="$(python3 scripts/check_edition.py index.html 2>&1)"
    CHECK_STATUS=$?
    if [[ "$CHECK" != "index.html: $DATE · "* ]]; then
      CHECK="$CHECK
ERROR   Edition HTML must use the requested date $DATE."
      CHECK_STATUS=1
    fi
    if ! MASTHEAD_CHECK="$(check_masthead_date 2>&1)"; then
      CHECK="$CHECK
$MASTHEAD_CHECK"
      CHECK_STATUS=1
    fi
    echo "$CHECK"
    [ "$CHECK_STATUS" -ne 0 ] || break
  else
    CHECK="ERROR   Both index.html and $ARCHIVE must exist."
    echo "$CHECK"
  fi

  [ "$round" != 3 ] || fail "edition still has errors after two repairs"
  run_edition_turn 1200s "Repair The Fold edition for $DATE (Europe/London) in this checkout.
Inspect the existing index.html and $ARCHIVE, and recreate a missing copy if needed.
Follow scripts/daily_prompt.md, EDITORIAL_STYLE.md, AUTOMATION.md and TEMPLATE.html.
Fix the errors below. Write identical HTML to index.html and $ARCHIVE, then run
python3 scripts/check_edition.py index.html. Edit only those two edition files and
do not run git. Finish with the checker's final summary line.

$CHECK"
done

[ "$(git symbolic-ref --quiet --short HEAD)" = main ] &&
  [ "$(git rev-parse HEAD)" = "$BASE_HEAD" ] || fail "checkout changed during generation"
git diff --cached --quiet || fail "unexpected staged changes"
git diff --quiet -- . ':(exclude)index.html' ":(exclude)$ARCHIVE" || fail "unexpected tracked edits"
python3 scripts/build_feed.py || fail "build_feed"
xmllint --noout feed.xml || fail "feed.xml is not well-formed"

git add -- index.html "$ARCHIVE" feed.xml || fail "stage edition"
git commit -m "Publish The Fold $DATE" || fail "commit"
git push origin main || { sleep 30; git pull --rebase origin main && git push origin main; } || fail "push"
echo "OK: $(git rev-parse --short HEAD) · https://leonardoresston.github.io/thefold/$ARCHIVE · feed https://leonardoresston.github.io/thefold/feed.xml"
