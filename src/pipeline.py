# -*- coding: utf-8 -*-
"""Persona distillation pipeline (generalized edition).

Extract (Douyin/QQ/WeChat) -> purify -> statistics -> stratified chunking
-> LLM chunk distillation -> merge -> synthesis with hard constraints.
Usage: pipeline.py --name <unified_name> [--mode full|wx_supp] [--chunks N]
Config: config.json (see config.example.json) + LLM_* env vars.
Resume: existing feature files are skipped.
"""
import argparse, csv, json, math, os, re, sqlite3, subprocess, sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta

CST = timezone(timedelta(hours=8))
BASE = os.path.expanduser(os.environ.get("CPD_DATA_ROOT", "~/workspace"))
CONFIG = {}
_cfg_path = os.environ.get("CPD_CONFIG", "config.json")
if os.path.exists(_cfg_path):
    CONFIG = json.load(open(_cfg_path, encoding="utf-8"))
PIPE = os.path.dirname(os.path.abspath(__file__))
ROOT = CONFIG.get("output_dir", os.path.join(BASE, "personas"))
LI_DY = int(CONFIG["douyin_self_uid"]) if str(CONFIG.get("douyin_self_uid","")).isdigit() else 0
QQ_SELF = CONFIG.get("qq_self_uid", "YOUR_QQ_INTERNAL_UID")
CALLS = Counter()

def dt(ts): return datetime.fromtimestamp(ts, CST)
def log(*a): print(*a, flush=True)

# ================= extract: douyin =================
DY_SHARE_VIDEO = {8, 77, 83, 105, 110, 114, 168}
DY_SHARE_OTHER = {21, 25, 26, 58, 60, 87, 90, 138, 150, 502, 24}
DY_SYSTEM = {1, 1001, 1004, 15}
DY_IMAGE = {27, 91, 111}

def dy_classify(t, ext, j):
    if t == 7:
        if ext and "aweme_im_chat_ai" in ext: return "AI文本"
        txt = (j or {}).get("text", "")
        if txt == "Recall Content Hided": return "撤回"
        return "纯文字"
    if t == 104: return "纯文字"
    if t == 5: return "表情"
    if t == 17: return "语音"
    if t in DY_IMAGE: return "图片"
    if t == 30: return "视频"
    if t in DY_SHARE_VIDEO or t in DY_SHARE_OTHER: return "分享"
    if t == 136: return "合并转发"
    if t in DY_SYSTEM: return "系统"
    if t == 73: return "通话"
    if t == 40001: return "撤回"
    return "其他"

def extract_douyin(cids):
    import sqlcipher3
    db = CONFIG.get("douyin_db", os.path.join(BASE, "data/douyin_im.db"))
    con = sqlcipher3.connect(f"file:{db}?mode=ro", uri=True)
    cur = con.cursor()
    cur.execute("PRAGMA key = 'byte%simwcdb%sdance'" % (LI_DY, LI_DY))
    for p in ["PRAGMA cipher_page_size = 4096", "PRAGMA kdf_iter = 64000",
              "PRAGMA cipher_use_hmac = 1", "PRAGMA cipher_hmac_algorithm = HMAC_SHA1",
              "PRAGMA cipher_kdf_algorithm = PBKDF2_HMAC_SHA1"]:
        cur.execute(p)
    rows = []
    for cid in cids:
        other_uid = None
        parts = cid.split(":")
        if len(parts) == 4:
            other_uid = int(parts[2]) if int(parts[2]) != LI_DY else int(parts[3])
        for ts, sender, t, sub, content, ext in cur.execute(
                "SELECT created_time, sender, type, sub_type, content, ext FROM msg WHERE conversation_id=? ORDER BY created_time", (cid,)):
            j = None
            if content and t in (7, 17, 104):
                try: j = json.loads(content)
                except Exception: j = None
            cat = dy_classify(t, ext, j)
            text = (j or {}).get("text", "") if cat == "纯文字" else ""
            who = "self" if sender == LI_DY else ("other" if sender == other_uid else "third")
            rows.append((ts / 1000.0, "抖音", who, cat, text or ""))
    con.close()
    return rows

# ================= extract: qq =================
def _varint(b, i):
    r = 0; s = 0
    while i < len(b):
        x = b[i]; i += 1; r |= (x & 0x7f) << s; s += 7
        if not x & 0x80: return r, i
    raise IndexError

def _fields(b):
    i = 0; out = []
    while i < len(b):
        try: key, i = _varint(b, i)
        except Exception: break
        f = key >> 3; wt = key & 7
        try:
            if wt == 0: v, i = _varint(b, i); out.append((f, "v", v))
            elif wt == 2:
                ln, i = _varint(b, i); out.append((f, "b", b[i:i + ln])); i += ln
            elif wt == 5: i += 4
            elif wt == 1: i += 8
            else: break
        except Exception: break
    return out

def _dec(b):
    if isinstance(b, str): return b
    for enc in ("utf-8", "gbk"):
        try: return b.decode(enc)
        except Exception: pass
    return b.decode("utf-8", "replace")

def qq_parse_elements(blob):
    """return (cat, text)"""
    if not blob: return "其他", ""
    texts, cats = [], []
    for f, wt, v in _fields(blob):
        if f != 40800 or wt != "b": continue
        sub = {}
        for f2, w2, v2 in _fields(v): sub.setdefault(f2, []).append((w2, v2))
        t = sub.get(45002)
        etype = t[0][1] if t and t[0][0] == "v" else None
        if etype == 1:
            for w2, v2 in sub.get(45101, []):
                if w2 == "b": texts.append(_dec(v2))
            cats.append("纯文字")
        elif etype == 2: cats.append("图片")
        elif etype == 3: cats.append("文件")
        elif etype == 4: cats.append("语音")
        elif etype == 5: cats.append("视频")
        elif etype in (6, 11):
            nm = ""
            for w2, v2 in sub.get(80900, []):
                if w2 == "b": nm = _dec(v2)
            texts.append(nm if nm.startswith("[") else (f"[{nm}]" if nm else ""))
            cats.append("表情")
        elif etype == 7:
            for w2, v2 in sub.get(45101, []):
                if w2 == "b": texts.append(_dec(v2))
            cats.append("纯文字")
        else: cats.append("其他")
    if not cats: return "其他", ""
    for prio in ("语音", "视频", "图片", "文件"):
        if prio in cats: return prio, ""
    if cats == ["表情"] * len(cats): return "表情", "".join(texts)
    return "纯文字", "".join(texts)

def extract_qq(uids):
    db = CONFIG.get("qq_msg_db", os.path.join(BASE, "data/qq_nt_msg_plain.db"))
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True); con.text_factory = bytes
    rows = []
    for uid in uids:
        for sender, ts, blob in con.execute(
                "SELECT [40020],[40050],[40800] FROM c2c_msg_table WHERE [40021]=? AND [40050]>946684800 ORDER BY [40050]", (uid,)):
            sender = _dec(sender)
            who = "self" if sender == QQ_SELF else ("other" if sender == uid else "third")
            cat, text = qq_parse_elements(blob)
            rows.append((float(ts), "QQ", who, cat, text))
    con.close()
    return rows

# ================= extract: wx =================
WX_CAT = {"文本": "纯文字", "表情": "表情", "图片": "图片", "语音": "语音", "视频": "视频",
          "通话": "通话", "系统": "系统", "名片": "其他", "位置": "其他"}

def extract_wx(ids):
    path = CONFIG.get("wechat_messages_csv", os.path.join(BASE, "data/wechat/messages.csv"))
    idset = set(ids)
    rows = []
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["会话ID"] not in idset: continue
            who = "self" if r["方向"] == "我" else "other"
            cat = WX_CAT.get(r["类型"], "分享")
            text = r["内容"] if cat == "纯文字" else ""
            ts = datetime.strptime(r["时间"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=CST).timestamp()
            rows.append((ts, "微信", who, cat, text or ""))
    return rows

# ================= filters & stats =================
PARTICLES = ["哈哈", "笑死", "嘿嘿", "嘻嘻", "嗯嗯", "嗯", "哦", "噢", "啊", "呀", "哎", "唉",
             "吧", "呢", "嘛", "咯", "啦", "嘞", "呗", "哼", "切", "草", "靠", "妈的", "我去",
             "好家伙", "绝了", "无语", "救命", "乐", "6", "？？", "。。", "，，", "好好好",
             "确实", "真的", "好吧", "行吧", "算了", "随便", "不知道", "为什么", "怎么"]
STOP = set("的了是我你在他她它们这那就都也和与把被让给对从到又还只但而或着过吗呢吧啊呀哦嗯一个没有不是什么怎么这个那个自己知道现在时候可以就是如果因为所以但是已经还是觉得看到听到说话东西地方问题一样出来进去上来下去没有办法真的可能应该一定需要希望喜欢讨厌认为发现开始结束今天明天昨天晚上早上中午晚上时间分钟小时天去年今年明年".split())
HUMAN = {"纯文字", "表情", "语音", "图片", "视频", "分享", "合并转发", "通话", "文件"}

def percentile(v, p):
    if not v: return 0
    v = sorted(v); k = (len(v) - 1) * p
    fl = math.floor(k); ce = math.ceil(k)
    return v[int(fl)] if fl == ce else v[int(fl)] * (ce - k) + v[int(ce)] * (k - fl)

def sender_stats(rows):
    cats = Counter(c for _, _, c, _ in rows)
    texts = [(ts, t) for ts, _, c, t in rows if c == "纯文字" and t.strip()]
    chars = [len(t) for _, t in texts]
    total_chars = sum(chars)
    punct = Counter()
    for _, t in texts:
        for ch in "。？！…～、，,.!?~·": punct[ch] += t.count(ch)
    per100 = {k: round(v / max(len(texts), 1) * 100, 1) for k, v in punct.most_common(12)}
    nopunct = sum(1 for _, t in texts if not re.search(r"[。？！…～、，,.!?~]", t))
    joined = "\n".join(t for _, t in texts)
    particles = {k: v for k, v in Counter({p: joined.count(p) for p in PARTICLES}).most_common(18) if v > 0}
    import jieba
    wc = Counter()
    for _, t in texts:
        t2 = re.sub(r"\[[^\]]{1,12}\]", " ", t)
        t2 = re.sub(r"[^一-鿿A-Za-z0-9]", " ", t2)
        for w in jieba.cut(t2):
            w = w.strip()
            if len(w) >= 2 and w not in STOP and not w.isdigit(): wc[w] += 1
    brackets = Counter()
    for _, t in texts:
        for m in re.findall(r"\[[^\]]{1,12}\]", t): brackets[m] += 1
    hours = Counter(dt(ts).hour for ts, _, _, _ in rows)
    late = sum(v for h, v in hours.items() if 0 <= h <= 5)
    return {"total": len(rows), "cats": dict(cats.most_common()),
            "text_n": len(texts), "chars": total_chars,
            "avg_len": round(total_chars / max(len(texts), 1), 2),
            "len_median": percentile(chars, .5), "len_p90": percentile(chars, .9),
            "len_buckets": {"1-3字": sum(1 for c in chars if c <= 3), "4-8字": sum(1 for c in chars if 4 <= c <= 8),
                            "9-20字": sum(1 for c in chars if 9 <= c <= 20), "21-50字": sum(1 for c in chars if 21 <= c <= 50),
                            "50字+": sum(1 for c in chars if c > 50)},
            "punct_per100": per100, "nopunct_ratio": round(nopunct / max(len(texts), 1), 3),
            "particles": particles, "top_words": wc.most_common(40),
            "brackets": brackets.most_common(10),
            "hours": {str(h): hours.get(h, 0) for h in range(24)},
            "late_ratio": round(late / max(len(rows), 1), 3)}

def turn_stats(stream):
    turns = []
    for ts, who in stream:
        if turns and turns[-1][0] == who:
            w, s, e, n = turns[-1]; turns[-1] = (w, s, ts, n + 1)
        else: turns.append((who, ts, ts, 1))
    sizes = {"self": [], "other": []}
    for who, s, e, n in turns: sizes[who].append(n)
    lat = {"self": [], "other": []}
    for i in range(1, len(turns)):
        who, s, e, n = turns[i]; pw, ps, pe, pn = turns[i - 1]
        gap = s - pe
        if gap <= 4 * 3600: lat[who].append(gap)
    init = Counter()
    for i in range(1, len(turns)):
        who, s, e, n = turns[i]; pw, ps, pe, pn = turns[i - 1]
        if s - pe >= 6 * 3600: init[who] += 1
    return {"turns": {w: len(sizes[w]) for w in sizes},
            "turn_size_avg": {w: round(sum(sizes[w]) / max(len(sizes[w]), 1), 2) for w in sizes},
            "turn_size_p50": {w: percentile(sizes[w], .5) for w in sizes},
            "turn_size_p90": {w: percentile(sizes[w], .9) for w in sizes},
            "reply_latency_sec": {w: {"median": round(percentile(v, .5), 1), "p25": round(percentile(v, .25), 1),
                                      "p75": round(percentile(v, .75), 1), "n": len(v)} for w, v in lat.items()},
            "initiations_after_6h": dict(init)}

# ================= chunks =================
EMO = re.compile(r"哭|难过|伤心|生气|烦死|烦|崩溃|对不起|抱歉|吵|焦虑|抑郁|委屈|失望|绝望|想死|心累|emo|破防|红温|急了|气死|无语死|受不了")
DEC = re.compile(r"怎么办|帮我|建议|你说|选哪|要不要|纠结|决定|帮我看|出出主意|该不该|值不值|买哪|去不去|怎么选|拿主意")

def make_chunks(lang_p, plat, n_target):
    if len(lang_p) < 60 or n_target <= 0: return []
    t0, t1 = lang_p[0][0], lang_p[-1][0]
    span = max(t1 - t0, 1)
    def era(ts):
        x = (ts - t0) / span
        return "早期" if x < 1/3 else ("中期" if x < 2/3 else "近期")
    episodes, cur = [], [lang_p[0]]
    for m in lang_p[1:]:
        if m[0] - cur[-1][0] >= 2 * 3600: episodes.append(cur); cur = [m]
        else: cur.append(m)
    episodes.append(cur)
    ep_scene, ep_of = {}, {}
    for ei, ep in enumerate(episodes):
        hours = [dt(m[0]).hour for m in ep]
        night = sum(1 for h in hours if 0 <= h <= 5) / len(hours)
        txt = "\n".join(m[2] for m in ep)
        sc = "情绪冲突" if EMO.search(txt) else ("深夜" if night >= 0.5 else ("决策求助" if DEC.search(txt) else "日常"))
        ep_scene[ei] = sc
        for m in ep: ep_of[id(m)] = ei
    W = 60
    windows = []
    for s in range(0, len(lang_p) - W + 1, W):
        win = lang_p[s:s + W]
        sc = Counter(ep_scene[ep_of[id(m)]] for m in win).most_common(1)[0][0]
        windows.append({"era": era(win[W // 2][0]), "scene": sc, "msgs": win})
    cells = defaultdict(list)
    for w in windows: cells[(w["era"], w["scene"])].append(w)
    total_w = len(windows)
    chosen, used = [], set()
    for cell, pool in cells.items():
        k = max(1, round(n_target * len(pool) / total_w))
        k = min(k, len(pool))
        step = len(pool) / k
        for i in range(k):
            w = pool[int(i * step)]
            if id(w) not in used: chosen.append(w); used.add(id(w))
    if len(chosen) > n_target:
        step = len(chosen) / n_target
        chosen = [chosen[int(i * step)] for i in range(n_target)]
    elif len(chosen) < n_target:
        rest = [w for w in windows if id(w) not in used]
        step = max(1, len(rest) // max(1, n_target - len(chosen)))
        chosen.extend(rest[::step][:n_target - len(chosen)])
    chosen.sort(key=lambda w: w["msgs"][0][0])
    return [{"platform": plat, "era": c["era"], "scene": c["scene"], "msgs": c["msgs"]} for c in chosen]

# ================= LLM =================
_ds_ready = False
def _ds_call(prompt, model, timeout):
    """Call any OpenAI-compatible chat completions endpoint.

    Configured purely by environment variables:
      LLM_BASE_URL (e.g. https://provider.example/v1), LLM_API_KEY, LLM_MODEL.
    `model` argument overrides LLM_MODEL when given a real model name.
    """
    import urllib.request
    base = os.environ.get("LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    key = os.environ.get("LLM_API_KEY", "")
    mdl = model if model and model != "qwen-plus" else os.environ.get("LLM_MODEL", "gpt-4o-mini")
    payload = {"model": mdl, "messages": [{"role": "user", "content": prompt}]}
    req = urllib.request.Request(base + "/chat/completions",
                                 data=json.dumps(payload).encode(), method="POST")
    req.add_header("Content-Type", "application/json")
    if key: req.add_header("Authorization", "Bearer " + key)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        out = json.loads(resp.read().decode("utf-8"))
    choice = (out.get("choices") or [{}])[0]
    return (choice.get("message") or {}).get("content", "")

def llm(prompt, model=None, timeout=900):
    import time
    last = None
    for attempt in range(4):
        CALLS[model] += 1
        try:
            content = _ds_call(prompt, model, timeout)
            if not content: raise ValueError("empty content")
            return content
        except Exception as e:
            last = e
            time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"llm failed after retries: {last}")

FEAT_TPL = """你是聊天记录分析师。下面是 self 与「{name}」在{plat}的一段私信原文（按时间排序，[月-日 时:分] 说话人: 内容）。

要求：
1. 分别提炼【{name}】和【self】在这段对话里体现的特征，每人 3-6 条。
2. 每条特征格式：- [类别] 一句话概括。证据：「逐字原话」（MM-DD HH:MM）
   类别从：说话风格/口头禅语气/情绪表达/话题内容/关系行为/称呼互动 里选。
3. 证据必须逐字复制原文，不许改写、不许编造；概括只许基于本段内容，不许推测身份背景。
4. 最后用一句话写本段的场景氛围。

对话原文：
{dialogue}"""

def distill_chunk(args):
    idx, chunk, name, outd = args
    fn = os.path.join(outd, f"feat_{idx:02d}.md")
    if os.path.exists(fn) and os.path.getsize(fn) > 200: return "skip"
    lines = [f"<!-- {chunk['platform']} | {chunk['era']} | {chunk['scene']} | {dt(chunk['msgs'][0][0]).strftime('%Y-%m-%d')} -->"]
    for ts, who, text in chunk["msgs"]:
        lines.append(f"[{dt(ts).strftime('%m-%d %H:%M')}] {'self' if who == 'self' else name}: {text}")
    prompt = FEAT_TPL.format(name=name, plat=chunk["platform"], dialogue="\n".join(lines[1:]))
    try:
        content = llm(prompt)
    except Exception as e:
        return f"fail:{e}"
    with open(fn, "w", encoding="utf-8") as f:
        f.write(lines[0] + "\n" + content + "\n")
    return "ok"

MERGE_TPL = """你是聊天记录分析师。下面是对 self 与「{name}」多段对话提炼出的特征清单（每段独立提炼，含逐字证据）。请合并去重，按人分组输出：
- 【{name}】的稳定特征 8-14 条：- [类别] 概括。证据：「原话」（日期）——证据只许从清单里原样摘取，不许新编；同一特征多条证据可并列。
- 【self】在此关系中的特征 4-8 条，同格式。
- 【平台/时期注记】：特征清单里若有明显的平台差异或时期变化，单独列 2-5 条，没有就写「无明显」。

特征清单：
{feats}"""

SYNTH_TPL = """你是人格档案撰写者。根据下面的合并特征与统计摘要，为「{name}」（li 的聊天对象）写一份人设档案正文。只输出以下 Markdown 章节，不要多余前后缀：

## 身份与关系
## 说话风格
## 情绪模式
## 话题版图
## 关系中的行为
## 雷区与禁忌
## 平台差异
（同一人在不同平台说话方式/活跃度/话题的差别；单平台就写该平台的场域特点。必须引用统计数字支撑。）
## self 在这段关系里的一面（简版）
（3-5 条即可）

要求：每个章节 3-7 条要点；关键断言后附逐字原话证据，格式：「原话」（MM-DD）；证据只许来自合并特征，不许编造；统计数字只许来自统计摘要。雷区证据不足就明说「样本内未见」。

统计摘要：
{stats_digest}

合并特征：
{merged}"""

# ================= main =================
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    ap.add_argument("--mode", default="full")
    ap.add_argument("--chunks", type=int, default=0)
    args = ap.parse_args()
    specs = {s["name"]: s for s in json.load(open(os.path.join(PIPE, "specs.json"), encoding="utf-8"))}
    spec = specs[args.name]
    name = args.name
    outdir = os.path.join(ROOT, name)
    work = os.path.join(outdir, "work")
    os.makedirs(work, exist_ok=True)
    os.makedirs(os.path.join(work, "features"), exist_ok=True)

    rows = []
    if args.mode == "wx_supp":
        rows = extract_wx(spec["wx"])
    else:
        if spec["douyin"]: rows += extract_douyin(spec["douyin"])
        if spec["qq"]: rows += extract_qq(spec["qq"])
        if spec["wx"]: rows += extract_wx(spec["wx"])
    rows.sort(key=lambda x: x[0])
    third = sum(1 for r in rows if r[2] == "third")
    log(f"[{name}] extracted rows={len(rows)} third={third}")

    # ---- v2 paste filter ----
    long_counter = Counter()
    for ts, plat, who, cat, text in rows:
        if cat == "纯文字" and len(text) >= 50:
            long_counter[re.sub(r"\s+", "", text)] += 1
    def is_paste(text):
        if "\r\n" in text and len(text) >= 50: return True
        if len(text) >= 50 and long_counter[re.sub(r"\s+", "", text)] >= 3: return True
        return False
    lang, paste_n = [], 0
    for ts, plat, who, cat, text in rows:
        if cat == "纯文字" and who in ("self", "other") and text.strip():
            if is_paste(text): paste_n += 1; continue
            lang.append((ts, plat, who, text))
    log(f"[{name}] lang={len(lang)} paste_filtered={paste_n}")
    with open(os.path.join(work, "lang.jsonl"), "w", encoding="utf-8") as f:
        for ts, plat, who, text in lang:
            f.write(json.dumps({"ts": ts, "plat": plat, "who": who, "text": text}, ensure_ascii=False) + "\n")

    # ---- stats ----
    plats = sorted(set(r[1] for r in rows))
    stats = {"conv": {}, "per_platform": {}}
    for plat in plats:
        pr = [r for r in rows if r[1] == plat]
        st = {}
        for who in ("self", "other"):
            st[who] = sender_stats([(ts, who2, cat, text) for ts, _, who2, cat, text in pr if who2 == who])
        stream = [(ts, who) for ts, _, who, cat, _ in pr if who in ("self", "other") and cat in HUMAN]
        st["turns"] = turn_stats(stream)
        st["span"] = [dt(min(ts for ts, *_ in pr)).strftime("%Y-%m-%d"), dt(max(ts for ts, *_ in pr)).strftime("%Y-%m-%d")]
        st["total_rows"] = len(pr)
        stats["per_platform"][plat] = st
    merged_rows = {}
    for who in ("self", "other"):
        merged_rows[who] = sender_stats([(ts, who2, cat, text) for ts, _, who2, cat, text in rows if who2 == who])
    stats["merged"] = merged_rows
    stats["conv"] = {"total_rows": len(rows), "third_rows": third, "lang": len(lang),
                     "paste_filtered": paste_n,
                     "span": [dt(rows[0][0]).strftime("%Y-%m-%d"), dt(rows[-1][0]).strftime("%Y-%m-%d")] if rows else []}
    json.dump(stats, open(os.path.join(work, "stats_raw.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    # ---- chunks ----
    by_plat = defaultdict(list)
    for ts, plat, who, text in lang: by_plat[plat].append((ts, who, text))
    if args.chunks: total_target = args.chunks
    elif args.mode == "wx_supp": total_target = 12
    else: total_target = max(12, min(48, round(len(lang) / 1800)))
    chunks = []
    if len(by_plat) == 1:
        plat = list(by_plat)[0]
        chunks = make_chunks(by_plat[plat], plat, total_target)
    else:
        raw = {p: max(6, round(total_target * len(v) / max(len(lang), 1))) for p, v in by_plat.items() if len(v) >= 300}
        scale = total_target / max(sum(raw.values()), 1)
        for p, v in by_plat.items():
            if len(v) < 300: continue
            n = max(4, round(raw.get(p, 6) * scale))
            chunks += make_chunks(v, p, n)
    chunks.sort(key=lambda c: c["msgs"][0][0])
    json.dump([{k: v for k, v in c.items() if k != "msgs"} | {"n": len(c["msgs"]), "from": dt(c["msgs"][0][0]).strftime("%Y-%m-%d")}
               for c in chunks], open(os.path.join(work, "chunks_manifest.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    log(f"[{name}] chunks={len(chunks)} target={total_target}")

    # ---- distill ----
    featdir = os.path.join(work, "features")
    jobs = [(i + 1, c, name, featdir) for i, c in enumerate(chunks)]
    tally = Counter()
    with ThreadPoolExecutor(max_workers=4) as ex:
        for res in ex.map(distill_chunk, jobs):
            tally["ok" if res == "ok" else ("skip" if res == "skip" else "fail")] += 1
            if res not in ("ok", "skip"): log(f"[{name}] chunk fail: {res}")
    log(f"[{name}] distill tally={dict(tally)}")

    feats = []
    for fn in sorted(os.listdir(featdir)):
        if fn.startswith("feat_"):
            feats.append(open(os.path.join(featdir, fn), encoding="utf-8").read())
    all_feats = "\n\n".join(feats)
    open(os.path.join(work, "all_features.md"), "w", encoding="utf-8").write(all_feats)

    # ---- merge + synth ----
    groups = [feats[i:i + 12] for i in range(0, len(feats), 12)] or [[]]
    merged_parts = []
    for gi, g in enumerate(groups):
        if not g: continue
        mp = os.path.join(work, f"merged_{gi+1}.md")
        if os.path.exists(mp) and os.path.getsize(mp) > 200:
            merged_parts.append(open(mp, encoding="utf-8").read()); continue
        content = llm(MERGE_TPL.format(name=name, feats="\n\n".join(g)))
        open(mp, "w", encoding="utf-8").write(content)
        merged_parts.append(content)
    merged = "\n\n".join(merged_parts)

    mo = stats["merged"]["other"]; ml = stats["merged"]["self"]
    digest_lines = [f"总消息 {stats['conv']['total_rows']} 条，语言样本 {len(lang)} 条（对方 {mo['text_n']} 条/{mo['chars']} 字，self {ml['text_n']} 条/{ml['chars']} 字），跨度 {' ~ '.join(stats['conv']['span'])}。"]
    for plat, st in stats["per_platform"].items():
        o, l = st["other"], st["self"]
        digest_lines.append(f"{plat}：{st['total_rows']} 条（{' ~ '.join(st['span'])}）；对方文字 {o['text_n']} 条、平均 {o['avg_len']} 字、无标点率 {o['nopunct_ratio']}、深夜占比 {o['late_ratio']}；li 文字 {l['text_n']} 条、平均 {l['avg_len']} 字、无标点率 {l['nopunct_ratio']}、深夜占比 {l['late_ratio']}；对方轮均条数 {st['turns']['turn_size_avg']['other']}、回复中位 {st['turns']['reply_latency_sec']['other']['median']} 秒。")
    digest = "\n".join(digest_lines)
    open(os.path.join(work, "stats_digest.txt"), "w", encoding="utf-8").write(digest)

    if args.mode == "wx_supp":
        body = llm(SYNTH_TPL.format(name=name, stats_digest=digest, merged=merged))
        open(os.path.join(outdir, "facet_addendum.md"), "w", encoding="utf-8").write(
            f"# {name} · 微信侧增补\n\n> 数据：微信单聊全量统计 + {len(chunks)} 块分层蒸馏。抖音侧见该人主档案 persona.md。\n\n{body}\n")
        render_stats(stats, name, outdir, fname="stats_wx.md")
    else:
        body = llm(SYNTH_TPL.format(name=name, stats_digest=digest, merged=merged))
        hc = hard_constraints(stats)
        open(os.path.join(outdir, "persona.md"), "w", encoding="utf-8").write(
            f"# {name} · 人设（批量蒸馏）\n\n> 来源：三端映射取数（{'/'.join(plats)}），总消息 {stats['conv']['total_rows']} 条，语言样本 {len(lang)} 条，{len(chunks)} 块分层蒸馏（LLM），粘贴长文过滤 {paste_n} 条。统计口径见 stats.md。\n\n{body}\n\n{hc}\n")
        render_stats(stats, name, outdir)
    log(f"[{name}] DONE calls={dict(CALLS)}")
    print(json.dumps({"name": name, "rows": stats["conv"]["total_rows"], "lang": len(lang),
                      "chunks": len(chunks), "feats": len(feats), "calls": dict(CALLS)}, ensure_ascii=False))

def hard_constraints(stats):
    o = stats["merged"]["other"]
    p90s = [st["turns"]["turn_size_p90"]["other"] for st in stats["per_platform"].values()]
    avgs = [st["turns"]["turn_size_avg"]["other"] for st in stats["per_platform"].values()]
    cap = max(2, round(max(p90s))) if p90s else 3
    lines = ["## 硬约束（生成时必须遵守）", "",
             f"- 每轮发言条数：常态 {round(min(avgs), 1) if avgs else 2} 条左右，上限 {cap} 条（该人真实轮次条数 p90），禁止一口气连发长串。",
             f"- 单条长度：中位 {o['len_median']:.0f} 字、p90 {o['len_p90']:.0f} 字；长句只在少数场合出现，不许把每条都写成完整长句。",
             f"- 无标点率 {o['nopunct_ratio']:.0%}：按此比例省略句末标点，标点习惯照 stats 分平台对照。",
             "- 禁止元评论：不跳出场景点评、不总结自己的人设、不说「作为…」式自我说明；入戏直接回。",
             "- 证据之外的口头禅不许自创；语气词谱系以统计层为准。"]
    return "\n".join(lines)

def render_stats(stats, name, outdir, fname="stats.md"):
    mo, ml = stats["merged"]["other"], stats["merged"]["self"]
    L = [f"# {name} · 统计层（全量实算）", "",
         f"- 会话总行数 {stats['conv']['total_rows']}，语言样本 {stats['conv']['lang']} 条，粘贴长文过滤 {stats['conv']['paste_filtered']} 条，第三方行 {stats['conv']['third_rows']} 条（已排除）",
         f"- 跨度：{' ~ '.join(stats['conv']['span'])}", "",
         "## 分平台对照", "",
         "| 平台 | 总条数 | 对方文字条/字 | 对方均长 | 对方无标点率 | 对方深夜占比 | self 文字条/字 | self 均长 | self 无标点率 |",
         "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for plat, st in stats["per_platform"].items():
        o, l = st["other"], st["self"]
        L.append(f"| {plat} | {st['total_rows']} | {o['text_n']} / {o['chars']} | {o['avg_len']} | {o['nopunct_ratio']} | {o['late_ratio']} | {l['text_n']} / {l['chars']} | {l['avg_len']} | {l['nopunct_ratio']} |")
    L += ["", "## 轮次与响应（分平台）", ""]
    for plat, st in stats["per_platform"].items():
        t = st["turns"]
        L.append(f"- {plat}：轮均条数 对方 {t['turn_size_avg']['other']} / self {t['turn_size_avg']['self']}；轮条数 p90 对方 {t['turn_size_p90']['other']}；回复间隔中位 对方 {t['reply_latency_sec']['other']['median']}s / self {t['reply_latency_sec']['self']['median']}s；6h 沉默后发起 对方 {t['initiations_after_6h'].get('other', 0)} / self {t['initiations_after_6h'].get('self', 0)}")
    L += ["", "## 对方（合并）", "",
          f"- 文字 {mo['text_n']} 条 / {mo['chars']} 字，均长 {mo['avg_len']}，中位 {mo['len_median']:.0f}，p90 {mo['len_p90']:.0f}",
          f"- 长度分布：{mo['len_buckets']}",
          f"- 标点/百条：{mo['punct_per100']}",
          f"- 语气词 Top：{mo['particles']}",
          f"- 高频词 Top20：{[w for w, _ in mo['top_words'][:20]]}",
          f"- 表情括号 Top：{mo['brackets']}",
          f"- 类别分布：{mo['cats']}",
          "", "## li（合并）", "",
          f"- 文字 {ml['text_n']} 条 / {ml['chars']} 字，均长 {ml['avg_len']}，中位 {ml['len_median']:.0f}，p90 {ml['len_p90']:.0f}",
          f"- 语气词 Top：{ml['particles']}",
          f"- 类别分布：{ml['cats']}"]
    open(os.path.join(outdir, fname), "w", encoding="utf-8").write("\n".join(L) + "\n")

if __name__ == "__main__":
    main()
