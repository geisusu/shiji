# -*- coding: utf-8 -*-
"""Incremental distillation: distill only the chunks of newly added conversations.

Statistics are always recomputed on the full corpus; new feature chunks continue
the existing numbering; only merge groups touched by new features are regenerated;
the persona is then re-synthesized from all features + new statistics.
Filtering / statistics / templates / hard constraints are shared with pipeline.py.

Usage: incr.py --name <unified_name> [--supp-douyin CID] [--supp-qq UID] [--supp-wx ID]
"""
import argparse, json, os, re, sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pipeline as P

def extract_by(part):
    rows = []
    if part.get("douyin"): rows += P.extract_douyin(part["douyin"])
    if part.get("qq"): rows += P.extract_qq(part["qq"])
    if part.get("wx"): rows += P.extract_wx(part["wx"])
    return rows

def filter_lang(rows, long_counter):
    def is_paste(text):
        if "\r\n" in text and len(text) >= 50: return True
        if len(text) >= 50 and long_counter[re.sub(r"\s+", "", text)] >= 3: return True
        return False
    lang, paste_n = [], 0
    for ts, plat, who, cat, text in rows:
        if cat == "纯文字" and who in ("self", "other") and text.strip():
            if is_paste(text): paste_n += 1; continue
            lang.append((ts, plat, who, text))
    return lang, paste_n

def compute_stats(rows, lang, paste_n):
    stats = {"conv": {}, "per_platform": {}}
    for plat in sorted(set(r[1] for r in rows)):
        pr = [r for r in rows if r[1] == plat]; st = {}
        for who in ("self", "other"):
            st[who] = P.sender_stats([(ts, w2, cat, text) for ts, _, w2, cat, text in pr if w2 == who])
        stream = [(ts, who) for ts, _, who, cat, _ in pr if who in ("self", "other") and cat in P.HUMAN]
        st["turns"] = P.turn_stats(stream)
        st["span"] = [P.dt(min(ts for ts, *_ in pr)).strftime("%Y-%m-%d"), P.dt(max(ts for ts, *_ in pr)).strftime("%Y-%m-%d")]
        st["total_rows"] = len(pr); stats["per_platform"][plat] = st
    stats["merged"] = {who: P.sender_stats([(ts, w2, cat, text) for ts, _, w2, cat, text in rows if w2 == who])
                       for who in ("self", "other")}
    third = sum(1 for r in rows if r[2] == "third")
    stats["conv"] = {"total_rows": len(rows), "third_rows": third, "lang": len(lang), "paste_filtered": paste_n,
                     "span": [P.dt(rows[0][0]).strftime("%Y-%m-%d"), P.dt(rows[-1][0]).strftime("%Y-%m-%d")] if rows else []}
    return stats

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    ap.add_argument("--supp-douyin", action="append", default=[])
    ap.add_argument("--supp-qq", action="append", default=[])
    ap.add_argument("--supp-wx", action="append", default=[])
    args = ap.parse_args(); name = args.name
    specs = {s["name"]: s for s in json.load(open(os.path.join(P.PIPE, "specs.json"), encoding="utf-8"))}
    spec = specs[name]
    supp = {"douyin": args.supp_douyin, "qq": args.supp_qq, "wx": args.supp_wx}
    outdir = os.path.join(P.ROOT, name); work = os.path.join(outdir, "work"); featdir = os.path.join(work, "features")
    rows = extract_by(spec); rows.sort(key=lambda x: x[0])
    srows = extract_by(supp)
    long_counter = Counter()
    for ts, plat, who, cat, text in rows:
        if cat == "纯文字" and len(text) >= 50: long_counter[re.sub(r"\s+", "", text)] += 1
    lang, paste_n = filter_lang(rows, long_counter)
    lang_supp, _ = filter_lang(sorted(srows, key=lambda x: x[0]), long_counter)
    with open(os.path.join(work, "lang.jsonl"), "w", encoding="utf-8") as f:
        for ts, plat, who, text in lang:
            f.write(json.dumps({"ts": ts, "plat": plat, "who": who, "text": text}, ensure_ascii=False) + "\n")
    stats = compute_stats(rows, lang, paste_n)
    json.dump(stats, open(os.path.join(work, "stats_raw.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    existing = sorted(fn for fn in os.listdir(featdir) if fn.startswith("feat_")); n_existing = len(existing)
    by_plat = defaultdict(list)
    for ts, plat, who, text in lang_supp: by_plat[plat].append((ts, who, text))
    total_target = max(12, min(48, round(len(lang) / 1800)))
    new_chunks = []
    for plat, v in by_plat.items():
        n = max(2, round(total_target * len(v) / max(len(lang), 1)))
        new_chunks += P.make_chunks(v, plat, n)
    new_chunks.sort(key=lambda c: c["msgs"][0][0])
    jobs = [(n_existing + i + 1, c, name, featdir) for i, c in enumerate(new_chunks)]
    with ThreadPoolExecutor(max_workers=4) as ex:
        for res in ex.map(P.distill_chunk, jobs):
            if res not in ("ok", "skip"): P.log(f"[{name}] chunk fail: {res}")
    feats = [open(os.path.join(featdir, fn), encoding="utf-8").read()
             for fn in sorted(os.listdir(featdir)) if fn.startswith("feat_")]
    open(os.path.join(work, "all_features.md"), "w", encoding="utf-8").write("\n\n".join(feats))
    groups = [feats[i:i + 12] for i in range(0, len(feats), 12)] or [[]]
    merged_parts = []
    for gi, g in enumerate(groups):
        if not g: continue
        mp = os.path.join(work, f"merged_{gi+1}.md"); touched = (gi * 12 + len(g)) > n_existing
        if not touched and os.path.exists(mp) and os.path.getsize(mp) > 200:
            merged_parts.append(open(mp, encoding="utf-8").read()); continue
        content = P.llm(P.MERGE_TPL.format(name=name, feats="\n\n".join(g)))
        open(mp, "w", encoding="utf-8").write(content); merged_parts.append(content)
    merged = "\n\n".join(merged_parts)
    mo, ml = stats["merged"]["other"], stats["merged"]["self"]
    digest = f"总消息 {stats['conv']['total_rows']} 条，语言样本 {len(lang)} 条（对方 {mo['text_n']} 条/{mo['chars']} 字，self {ml['text_n']} 条/{ml['chars']} 字）。"
    body = P.llm(P.SYNTH_TPL.format(name=name, stats_digest=digest, merged=merged))
    hc = P.hard_constraints(stats)
    open(os.path.join(outdir, "persona.md"), "w", encoding="utf-8").write(
        f"# {name} · 人设（增量更新）\n\n{body}\n\n{hc}\n")
    P.render_stats(stats, name, outdir)
    print(json.dumps({"name": name, "rows": stats["conv"]["total_rows"], "new_chunks": len(new_chunks)}, ensure_ascii=False))

if __name__ == "__main__":
    main()
