# -*- coding: utf-8 -*-
"""Build distillation specs from contacts_master.csv.

Spec = unified name -> per-platform conversation identifiers.
Only single chats, total >= threshold, status not suspected are queued.
Matching is by (name, count) first, with a unique-name fallback that is
reported as a problem for human review (see docs/04-identity-alignment.md).

Inputs (paths from config.json / CLI):
  --master contacts_master.csv   columns: type, unified name, per-platform name+count, total, status
                                   (see docs/04 for the exact header used in the original project;
                                    adapt the COLUMN map below to your header language)
  --douyin-roster roster.csv     conversation id + display name + count
  --wechat-conversations conversations.csv (docs/03 contract)
  QQ identifiers are resolved from the decrypted profile/message DBs.
"""
import argparse, csv, json, os, sqlite3, sys

COLUMN = {
    "type": "类型", "name": "统一名", "total": "三端合计", "status": "状态",
    "douyin_name": "抖音名", "douyin_count": "抖音条数",
    "qq_name": "QQ名", "qq_count": "QQ条数",
    "wechat_name": "微信名", "wechat_count": "微信条数",
}

def num(s):
    s = (s or "").strip().replace(",", "")
    return int(s) if s.lstrip("-").isdigit() else None

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--master", required=True)
    ap.add_argument("--douyin-roster")
    ap.add_argument("--wechat-conversations")
    ap.add_argument("--qq-msg-db"); ap.add_argument("--qq-profile-db")
    ap.add_argument("--min-total", type=int, default=5000)
    ap.add_argument("--out", default="specs.json")
    args = ap.parse_args()
    master = []
    with open(args.master, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if r[COLUMN["type"]] != "单聊": continue
            if (num(r[COLUMN["total"]]) or 0) < args.min_total: continue
            if r[COLUMN["status"]].startswith("疑似"): continue
            master.append(r)
    print("queue size:", len(master))
    dy = {}
    if args.douyin_roster:
        with open(args.douyin_roster, encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                if r.get("类型") == "单聊":
                    dy.setdefault(r["昵称/群名"], []).append(r["会话ID"])
    wx_map, wx_by_name = {}, {}
    if args.wechat_conversations:
        with open(args.wechat_conversations, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                wx_map[(r["会话"], int(r["条数"]))] = r["会话ID"]
                wx_by_name.setdefault(r["会话"], []).append((int(r["条数"]), r["会话ID"]))
    qq_map, qq_by_name = {}, {}
    if args.qq_msg_db and args.qq_profile_db:
        def dec(b):
            if b is None: return ""
            if isinstance(b, str): return b
            for enc in ("utf-8", "gbk"):
                try: return b.decode(enc)
                except Exception: pass
            return b.decode("utf-8", "replace")
        msg = sqlite3.connect(f"file:{args.qq_msg_db}?mode=ro", uri=True); msg.text_factory = bytes
        prof = sqlite3.connect(f"file:{args.qq_profile_db}?mode=ro", uri=True); prof.text_factory = bytes
        prof_map = {dec(u): (dec(rk).strip(), dec(nk).strip())
                    for u, rk, nk in prof.execute("SELECT [1000],[20009],[20002] FROM profile_info_v6")}
        recent = {dec(k): dec(v).strip() for k, v in msg.execute("SELECT [40021],[40094] FROM recent_contact_v3_table") if v}
        for peer, cnt in msg.execute("SELECT [40021], count(*) FROM c2c_msg_table WHERE [40050] > 946684800 GROUP BY [40021]"):
            peer = dec(peer); remark, nick = prof_map.get(peer, ("", ""))
            name = remark or nick or recent.get(peer) or peer
            qq_map[(name, cnt)] = peer; qq_by_name.setdefault(name, []).append((cnt, peer))
    specs, problems = [], []
    for r in master:
        spec = {"name": r[COLUMN["name"]], "total": num(r[COLUMN["total"]]),
                "status": r[COLUMN["status"]], "douyin": [], "qq": [], "wx": []}
        dn, dc = r[COLUMN["douyin_name"]].strip(), num(r[COLUMN["douyin_count"]])
        if dc:
            if dn in dy: spec["douyin"] = list(dy[dn])
            else: problems.append(f"{spec['name']}: douyin name not found: {dn}")
        qn, qc = r[COLUMN["qq_name"]].strip(), num(r[COLUMN["qq_count"]])
        if qc:
            uid = qq_map.get((qn, qc))
            if uid: spec["qq"] = [uid]
            elif qn in qq_by_name and len(qq_by_name[qn]) == 1:
                spec["qq"] = [qq_by_name[qn][0][1]]
                problems.append(f"{spec['name']}: QQ matched by unique name fallback (count differs)")
            else: problems.append(f"{spec['name']}: QQ not found ({qn},{qc})")
        wn, wc = r[COLUMN["wechat_name"]].strip(), num(r[COLUMN["wechat_count"]])
        if wc:
            cid = wx_map.get((wn, wc))
            if cid: spec["wx"] = [cid]
            elif wn in wx_by_name and len(wx_by_name[wn]) == 1:
                spec["wx"] = [wx_by_name[wn][0][1]]
                problems.append(f"{spec['name']}: WeChat matched by unique name fallback (count differs)")
            else: problems.append(f"{spec['name']}: WeChat not found ({wn},{wc})")
        specs.append(spec)
    json.dump(specs, open(args.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for p in problems: print(" -", p)
    print(f"wrote {len(specs)} specs -> {args.out}")

if __name__ == "__main__":
    main()
