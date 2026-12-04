#!/usr/bin/env bash
# redact_check.sh — pre-publish privacy gate.
#
# RULE: a repository may only be pushed when this script reports 0 hits.
#
# Usage:
#   scripts/redact_check.sh [patterns_file]
#   REDACT_PATTERNS=/path/to/my_patterns.txt scripts/redact_check.sh
#
# The patterns file is YOUR private list of identifiers (one literal string per
# line: real names/nicknames, account ids, wxids, emails, your own name, ...).
# It must live OUTSIDE the repository (e.g. /tmp/redact_patterns.txt) and must
# never be committed — that is why this script reads it from an external path
# and the repo itself ships no pattern list.
#
# Without a patterns file, only the generic shape scans run (secret shapes,
# email shapes, long digit runs) — that is NOT a full audit. Build the pattern
# list from your own source data first; see PRIVACY_AUDIT.md.
set -u
cd "$(dirname "$0")/.."

PATTERNS="${1:-${REDACT_PATTERNS:-}}"
FAIL=0

scan() { # $1=label $2...=grep args
  local label="$1"; shift
  local hits
  # redact_check.sh and PRIVACY_AUDIT.md contain the scan regexes themselves
  # (self-reference) and are excluded from the shape scans.
  hits=$(grep -r --exclude-dir=.git --exclude-dir=.venv --exclude=redact_check.sh --exclude=PRIVACY_AUDIT.md "$@" . 2>/dev/null || true)
  if [ -n "$hits" ]; then
    echo "HIT [$label]:"; echo "$hits" | head -n 20; FAIL=1
  else
    echo "OK  [$label]: 0 hits"
  fi
}

if [ -n "$PATTERNS" ]; then
  if [ ! -f "$PATTERNS" ]; then
    echo "ERROR: patterns file not found: $PATTERNS" >&2; exit 2
  fi
  case "$PATTERNS" in
    /*) : ;;  # absolute path outside repo: good
    *) echo "WARNING: patterns file should be an absolute path outside the repo." >&2 ;;
  esac
  n=0; hitn=0
  while IFS= read -r pat; do
    [ -z "$pat" ] && continue
    n=$((n+1))
    if grep -r -q -F --exclude-dir=.git --exclude-dir=.venv -- "$pat" . 2>/dev/null; then
      echo "HIT [pattern] $pat"; hitn=$((hitn+1)); FAIL=1
    fi
  done < "$PATTERNS"
  echo "patterns checked: $n, patterns with hits: $hitn"
else
  echo "WARNING: no patterns file given — running generic shape scans only (not a full audit)."
fi

scan "secret shapes" -E 'sk-[A-Za-z0-9]{16,}|nvapi-[A-Za-z0-9_-]{10,}|AKIA[0-9A-Z]{16}|-----BEGIN|ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}'
scan "email shapes" -E '[[:alnum:].+-]+@[[:alnum:]-]+\.[[:alnum:].]+'
# Long digit runs: fictional ids/timestamps under examples/ and tests/fixtures/,
# and the audit doc that quotes them, are allowed.
hits=$(grep -r -E -o '[0-9]{10,}' --exclude-dir=.git --exclude-dir=.venv --exclude=PRIVACY_AUDIT.md . 2>/dev/null | grep -v -e '^./examples/' -e '^./tests/fixtures/' || true)
if [ -n "$hits" ]; then echo "HIT [long digits outside examples/]:"; echo "$hits" | head -n 20; FAIL=1;
else echo "OK  [long digits outside examples/]: 0 hits"; fi

if [ "$FAIL" -ne 0 ]; then
  echo "REDACT CHECK FAILED — do NOT push."; exit 1
fi
echo "REDACT CHECK PASSED — 0 hits. (Push is allowed only on this result.)"
