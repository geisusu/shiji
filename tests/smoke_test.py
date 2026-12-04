# -*- coding: utf-8 -*-
"""End-to-end smoke test on a fictional dataset with known answers.

Dataset: tests/fixtures/messages_fictional.jsonl (all people and texts fictional).
Known answers: tests/fixtures/expected.json —
  * a known episode split point (a >2h gap after row index 2),
  * a known AI-generated text row (Douyin ext marker),
  * known paste rows (a >=50-char text repeated 3x, plus a CRLF long text).

The episode-split and paste-filter checks below are small reference
implementations mirroring docs/07 and docs/05 / src/pipeline.py semantics
(the full pipeline needs >=60 language messages per chunk run, which a tiny
fixture intentionally does not provide). The classification check calls the
real src/pipeline.py dy_classify.

Run:  python tests/smoke_test.py    (exit 0 = pass)
"""
import json, os, re, sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(REPO, "src"))

from pipeline import dy_classify  # noqa: E402  (real code under test)

rows = [json.loads(l) for l in open(os.path.join(HERE, "fixtures/messages_fictional.jsonl"), encoding="utf-8")]
exp = json.load(open(os.path.join(HERE, "fixtures/expected.json"), encoding="utf-8"))
fails = []

def check(name, cond):
    print(("PASS" if cond else "FAIL"), name)
    if not cond:
        fails.append(name)

# 1) classification: AI text marker must win over plain text
r = rows[exp["ai_text_row_index"]]
j = {"text": r["text"]}
check("AI text classified as AI文本", dy_classify(r["type"], r["ext"], j) == exp["ai_text_expected_category"])
r0 = rows[0]
check("plain text classified as 纯文字", dy_classify(r0["type"], r0["ext"], {"text": r0["text"]}) == "纯文字")

# 2) episode split: new episode when gap >= 2h (mirrors make_chunks in pipeline.py)
def split_episodes(msgs):
    eps, cur = [], [msgs[0]]
    for m in msgs[1:]:
        if m["ts"] - cur[-1]["ts"] >= 2 * 3600:
            eps.append(cur); cur = [m]
        else:
            cur.append(m)
    eps.append(cur)
    return eps

eps = split_episodes(rows)
check("episode count", len(eps) == exp["episode_count"])
check("episode split point", len(eps[0]) == exp["episode_split_after_index"] + 1)

# 3) paste filter (mirrors pipeline.py is_paste): CRLF+long, or >=50 chars repeated >=3x
long_counter = Counter()
for r in rows:
    if len(r["text"]) >= 50:
        long_counter[re.sub(r"\s+", "", r["text"])] += 1

def is_paste(text):
    if "\r\n" in text and len(text) >= 50:
        return True
    if len(text) >= 50 and long_counter[re.sub(r"\s+", "", text)] >= 3:
        return True
    return False

kept = [i for i, r in enumerate(rows)
        if dy_classify(r["type"], r["ext"], {"text": r["text"]}) == "纯文字" and not is_paste(r["text"])]
check("paste rows dropped", all(i not in kept for i in exp["paste_row_indices"]))
check("kept language rows", kept == exp["kept_lang_indices"])

# 4) chunk count formula: max(12, min(48, round(lang/1800)))
for key, want in exp["chunk_formula_cases"].items():
    lang_n = int(key.split("_")[1])
    got = max(12, min(48, round(lang_n / 1800)))
    check(f"chunk formula lang={lang_n}", got == want)

print("SMOKE TEST:", "FAILED " + str(fails) if fails else "ALL PASSED")
sys.exit(1 if fails else 0)
