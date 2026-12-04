#!/usr/bin/env bash
# Golden questions against a public website-chat project, in parallel (content check only: `rp ask --scenario raw`
# answers as an operator shape, often in English; the real widget is checked in a browser, see chat.md § Verify).
# Usage: bash chat_suite.sh <project> <questions-file> [outdir]
# questions-file: one "id|question" per line, # comments allowed (the wrapper keeps its vertical's list).
set -uo pipefail
project=${1:?project}; questions=${2:?questions file}; out=${3:-/tmp/chat-suite-$project}; mkdir -p "$out"
while IFS= read -r line; do
  [[ -z "$line" || "$line" == \#* ]] && continue
  id=${line%%|*}; text=${line#*|}
  ( rp --project "$project" ask --simulation --scenario raw "$text" > "$out/$id.json" 2>&1 ) &
done < "$questions"
wait
for f in "$out"/*.json; do
  printf '=== %s\n' "$(basename "$f" .json)"
  python3 -c 'import json,sys
try: print(json.load(open(sys.argv[1]))["answer_markdown"])
except Exception: print(open(sys.argv[1]).read()[-800:])' "$f"
  echo
done
