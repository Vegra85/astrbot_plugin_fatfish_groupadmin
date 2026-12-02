# -*- coding: utf-8 -*-
"""面板（groupadmin-11，统一做法四）用的纯函数：群名打码、群列表排序、最近拦下的那几条、花费表。
不依赖 AstrBot、不 import fishkit（单测拿 core 当顶层包直接喂数）；main.py 收集数据，这里只管「写成什么样」。

- 群名默认打码（统一做法一.2、四.4）：前 2 个字 + …，不超过 2 个字的只留第 1 个字（+ …）。fishkit 1.1.1 没有这个函数，先放这里。
  「显示完整号码」开着时才给完整群名（full_group_name：压成一行、去掉控制字符、最多 60 个字）。
- 群列表排序：有状态的 > 今天拦过的 > 其他。同一档里：有状态的按传进来的顺序，今天拦过的按条数多的在前，其他按群名、编号。
- 花费表（四.5；v0.3.0 起面板外壳只画四列「用途 | 今天 次数 / 上限 | 今天 token | 近 7 天次数」，读 brief / rows / money / notes，
  老字段留着）：用途 | 用哪个模型 | 今天 次数 / 上限 | 今天 token（输入 / 命中缓存 / 输出）| 估算 $ | 7 天 | 30 天 | 失败 / 连续失败先停。
  决策模型那一路拿不到 token 数：token 和钱写「—（只记次数）」。数据是 fishkit CostLedger 的 days（每天一条汇总，只有数字）：
  这个插件的账本只有 judge 一个用途，按模型分的（days[天]["models"]）就是 judge 的；models 里的 calls 连失败的那次也算
  （失败不扣名额：插件退的是 by 里的次数），所以成功的次数 = calls - fail。
- 给人看的字里不出现 5 位以上的连续数字（token 数、钱都按「1.2万」「$0.0012」这种写法）。
"""

import re
from datetime import date, timedelta

from .when import hhmm

ELL = "…"
COUNT_ONLY = "—（只记次数）"
NOTE = "默认不额外调模型；只有「规则拿不准时问一次模型（默认关）」开了才会调。"
AFTER_CAP = "到上限以后：不再问，规则拿不准的照旧不改"
USE = "拿不准时问一次模型"
COLS = ("用途", "用哪个模型", "今天 次数 / 上限", "今天 token（输入 / 命中缓存 / 输出）", "估算 $", "7 天", "30 天", "失败 / 连续失败先停")
DECISION = "decision"  # fishkit 记决策模型那一路用的模型名
RECENT_MAX = 10
_CTRL = re.compile("[\x00-\x1f\x7f​-‏‪-‮⁦-⁩]")
_WS = re.compile(r"\s+")
_LONG = re.compile(r"\d{5,}")


def _one(s, n=60):
    """压成一行（空白、换行先换成一个空格，再去掉别的控制字符）、截到 n 个字"""
    s = _CTRL.sub("", _WS.sub(" ", str(s or ""))).strip()
    return s[:n]


def mask_group_name(name):
    """群名打码：「高三二班家长群」→「高三…」；「鱼塘」→「鱼…」；「鱼」→「鱼…」；没有 → ''"""
    s = _CTRL.sub("", _WS.sub("", str(name or "")))
    if not s:
        return ""
    return s[: 2 if len(s) > 2 else 1] + ELL


def full_group_name(name):
    """完整群名（只在「显示完整号码」开着时给）：压成一行、去掉控制字符、最多 60 个字"""
    return _one(name, 60)


def scrub(s):
    return _LONG.sub("[号]", str(s or ""))


def fmt_count(n):
    """跟 fishkit.fmt_count 一样：812 / 3.4千 / 1.2万 / 3.1亿（不出现 5 位以上的连续数字）"""
    try:
        x = float(n)
    except (TypeError, ValueError):
        return "?"
    sign, x = ("-" if x < 0 else ""), abs(x)
    if x < 1000:
        return f"{sign}{int(round(x))}"
    for unit, size in (("亿", 1e8), ("万", 1e4), ("千", 1e3)):
        if x >= size:
            return f"{sign}{x / size:.1f}{unit}".replace(".0" + unit, unit)
    return f"{sign}{int(x)}"


def fmt_usd(x):
    """美元：0 →「$0」；很小 →「<$0.0001」；「$0.0012」「$0.035」「$12.50」「$1234」「$1.2万」（不出现 5 位以上的连续数字）"""
    try:
        v = float(x)
    except (TypeError, ValueError):
        return "?"
    if v != v or v <= 0:
        return "$0"
    if v < 0.0001:
        return "<$0.0001"
    if v < 0.01:
        return f"${v:.4f}"
    if v < 1:
        return f"${v:.3f}"
    if v < 1000:
        return f"${v:.2f}"
    if v < 10000:
        return f"${v:.0f}"
    return f"${v / 10000:.1f}万"


def usd_of(tokens, prices):
    """token（{in, hit, out}）× 价格（{miss, hit, out}：美元 / 百万 token）→ 美元"""
    t, p = tokens or {}, prices or {}

    def f(d, k):
        try:
            return max(0.0, float(d.get(k) or 0))
        except (TypeError, ValueError):
            return 0.0

    return (f(t, "in") * f(p, "miss") + f(t, "hit") * f(p, "hit") + f(t, "out") * f(p, "out")) / 1e6


def day_keys(today, n):
    """today（「2026-11-27」）往前数 n 天（含今天）的日期，新的在前；today 看不懂 → [today]"""
    try:
        d0 = date.fromisoformat(str(today))
    except ValueError:
        return [str(today)]
    return [(d0 - timedelta(days=i)).isoformat() for i in range(max(1, int(n)))]


def _int(v):
    try:
        return max(0, int(v))
    except (TypeError, ValueError):
        return 0


def _sum(days, keys, models):
    """这几天、这几个模型加起来 → {calls（成功的）, fail, in, hit, out}"""
    out = {"calls": 0, "fail": 0, "in": 0, "hit": 0, "out": 0}
    for k in keys:
        d = (days or {}).get(k) if isinstance(days, dict) else None
        ms = d.get("models") if isinstance(d, dict) else None
        if not isinstance(ms, dict):
            continue
        for m in models:
            b = ms.get(m)
            if not isinstance(b, dict):
                continue
            calls, fail = _int(b.get("calls")), _int(b.get("fail"))
            out["calls"] += max(0, calls - fail)
            out["fail"] += fail
            for t in ("in", "hit", "out"):
                out[t] += _int(b.get(t))
    return out


def models_seen(days, keys):
    """这几天用过哪些模型（按名字排）"""
    seen = set()
    for k in keys:
        d = (days or {}).get(k) if isinstance(days, dict) else None
        ms = d.get("models") if isinstance(d, dict) else None
        if isinstance(ms, dict):
            seen |= {str(m) for m, b in ms.items() if isinstance(b, dict) and (_int(b.get("calls")) or _int(b.get("fail")))}
    return sorted(seen)


def feature_calls(days, today, feature):
    """今天这个用途一共算了几次（占名额的那个数：失败退过了）"""
    d = (days or {}).get(str(today)) if isinstance(days, dict) else None
    b = ((d or {}).get("by") or {}).get(feature) if isinstance(d, dict) else None
    return _int((b or {}).get("calls")) if isinstance(b, dict) else 0


def _brk_text(b):
    b = b or {}
    fails, till = _int(b.get("fails")), str(b.get("until_text") or "")
    if till:
        return f"停到 {till}（连续失败 {fmt_count(fails)} 次）" if fails else f"停到 {till}"
    if fails:
        return f"没停（已经连续失败 {fmt_count(fails)} 次）"
    return "没停"


def _row(key, model, models, days, today, *, count_only, cap, prices, brk, priced):
    k1, k7, k30 = [str(today)], day_keys(today, 7), day_keys(today, 30)
    t, w7, w30 = _sum(days, k1, models), _sum(days, k7, models), _sum(days, k30, models)
    row = {
        "key": key, "use": USE, "feature": "judge", "model": model, "count_only": bool(count_only),
        "today": {"calls": t["calls"], "fail": t["fail"]}, "cap": cap,
        "today_text": f"{fmt_count(t['calls'])} / {fmt_count(cap)}" if cap is not None else fmt_count(t["calls"]),
        "fail_text": f"失败 {fmt_count(t['fail'])} 次 · {_brk_text(brk)}",
        "after_cap": AFTER_CAP,
        "paused": str((brk or {}).get("until_text") or ""),  # 面板外壳：连续失败、停到几点（没停 → ""）
    }
    if count_only:
        row.update(tokens=None, tokens_text=COUNT_ONLY, usd=None, usd_text=COUNT_ONLY)
        for name, s in (("d7", w7), ("d30", w30)):
            row[name] = {"calls": s["calls"], "usd": None}
            row[name + "_text"] = f"{fmt_count(s['calls'])} 次"
        return row
    tok = {x: t[x] for x in ("in", "hit", "out")}
    row["tokens"] = tok
    row["tokens_text"] = " / ".join(fmt_count(tok[x]) for x in ("in", "hit", "out"))
    u = usd_of(tok, prices)
    row["usd"] = round(u, 8)
    row["usd_text"] = fmt_usd(u) if priced else "没填价格"
    for name, s in (("d7", w7), ("d30", w30)):
        uu = usd_of(s, prices)
        row[name] = {"calls": s["calls"], "usd": round(uu, 8)}
        row[name + "_text"] = f"{fmt_count(s['calls'])} 次" + (f" · {fmt_usd(uu)}" if priced and s["calls"] + s["fail"] else "")
    return row


def spend_table(days, today, *, prices, cap, cap_chat, provider="", on=False, decision_api=True, breakers=None):
    """花费页（四.5）的数据 → {"note", "on", "on_text", "cols", "rows", "today_calls", "cap", "summary", "cap_note", "price_text"}。
    days：fishkit CostLedger 的 d["days"]；today：「2026-11-27」（按 AstrBot 的时区算好）；prices：{miss, hit, out}；
    cap / cap_chat：每天最多几次（合计）/ 退到对话模型时合计满几次就不再问；provider：配置里指定的模型（空 = 先决策模型再对话模型）；
    breakers：{"decision": {fails, until_text}, "llm": {...}}（连续失败先停一会儿）。
    行：决策模型（只记次数）、对话模型 / 指定的模型；配了指定的模型以后，30 天里用过的别的模型另起一行「以前用过」"""
    breakers = breakers or {}
    prices = dict(prices or {})
    priced = usd_of({"in": 1, "hit": 1, "out": 1}, prices) > 0  # 三个价格都是 0 = 没填价格：只显示 token
    k30 = day_keys(today, 30)
    seen = models_seen(days, k30)
    others = [m for m in seen if m != DECISION]
    pv = _one(provider, 40)
    rows = []
    if not pv or DECISION in seen:
        name = "AstrBot 的判断模型（模型提供商 → 判断）" + ("" if decision_api else "（这个 AstrBot 没有：退到下一行）")
        rows.append(_row("decision", name if not pv else name + "（以前用过）", [DECISION], days, today, count_only=True,
                         cap=cap if not pv else None, prices=prices, brk=breakers.get("decision"), priced=priced))
    if pv:
        rows.append(_row("llm", f"指定的模型「{scrub(pv)}」", [str(provider)], days, today, count_only=False, cap=cap,
                         prices=prices, brk=breakers.get("llm"), priced=priced))
        rest = [m for m in others if m != str(provider)]
        if rest:
            rows.append(_row("other", "以前用过：" + "、".join(scrub(_one(m, 24)) for m in rest[:3]) + ("等" if len(rest) > 3 else ""),
                             rest, days, today, count_only=False, cap=None, prices=prices, brk=None, priced=priced))
    else:
        ids = "、".join(scrub(_one(m, 24)) for m in others[:3]) + ("等" if len(others) > 3 else "")
        rows.append(_row("llm", "这个群的对话模型" + (f"（用过：{ids}）" if ids else "（判断模型没配 / 没答上来时才问）"), others,
                         days, today, count_only=False, cap=cap_chat, prices=prices, brk=breakers.get("llm"), priced=priced))
    total = feature_calls(days, today, "judge")
    priced_rows = [r for r in rows if not r["count_only"]]
    usd_today = sum(float(r["usd"] or 0) for r in priced_rows)
    dec_today = sum(r["today"]["calls"] for r in rows if r["count_only"])
    if not total and not any(r["today"]["calls"] or r["today"]["fail"] for r in rows):
        summary = "今天没额外调模型。"
    elif priced:
        summary = f"今天额外花了约 {fmt_usd(usd_today)}（只算本插件自己调的模型，不含正常回话）"
        if dec_today:
            summary += f"；判断模型那 {fmt_count(dec_today)} 次拿不到 token 数，没算进去"
        summary += "。"
    else:
        summary = "没填价格：只显示 token。"
    cap_note = (f"上限按合计算：每天一共最多 {fmt_count(cap)} 次" + (
        f"；退到对话模型时合计满 {fmt_count(cap_chat)} 次就不再问对话模型（对话模型往往最贵）" if not pv and cap_chat < cap else "")
        + "。失败（超时、出错）的不占名额，连续失败 5 次停 10 分钟。")
    if not cap:
        cap_note = "「拿不准时问模型：每天最多几次」填了 0：不问。"
    p = {k: prices.get(k) for k in ("miss", "hit", "out")}
    on_text = f"现在：开着（每天最多 {fmt_count(cap)} 次）" if on else "现在：关着（默认）—— 不额外调模型"
    return {
        "note": NOTE,
        "brief": {"calls": total, "cap": cap, "money": "", "off": not on},  # 状态块第二行最后那一项（钱 main.py 按 ¥ 填）
        "money": "",  # 合计那一行「约 ¥x」：main.py 填（这里不 import fishkit）
        "notes": [on_text, cap_note],
        "on": bool(on),
        "on_text": on_text,
        "cols": list(COLS),
        "rows": rows,
        "today_calls": total,
        "cap": cap,
        "cap_chat": cap_chat,
        "usd_today": round(usd_today, 8),
        "summary": summary,
        "cap_note": cap_note,
        "prices": p,
        "price_text": ("价格（美元 / 百万 token，配置里的 price_*，只用来折算）：没命中缓存 {miss} · 命中缓存 {hit} · 输出 {out}"
                       .format(**{k: _fmt_price(v) for k, v in p.items()})),
    }


def _fmt_price(v):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return "?"
    s = f"{x:.4f}".rstrip("0").rstrip(".")
    return scrub(s) or "0"


# ───────── 群列表 ─────────
def tier(row):
    """0 有状态的 / 1 今天拦过的 / 2 其他"""
    if row.get("state"):
        return 0
    if _int(row.get("blocked_n")) or _int(row.get("let")):
        return 1
    return 2


def sort_groups(rows):
    """有状态的 > 今天拦过的 > 其他。有状态的保持传进来的顺序；今天拦过的条数多的在前；其他按群名（没有群名的在后）、编号"""
    rows = list(rows or [])
    idx = {id(r): i for i, r in enumerate(rows)}

    def key(r):
        t = tier(r)
        if t == 0:
            return (0, idx[id(r)])
        if t == 1:
            return (1, -(_int(r.get("blocked_n")) + _int(r.get("let"))), idx[id(r)])
        nm = str(r.get("name") or "")
        return (2, 0 if nm else 1, nm, str(r.get("show") or ""))

    return sorted(rows, key=key)


def recent_rows(entries, now=None, tz=None, limit=RECENT_MAX):
    """最近拦下的那几条（core/counts 存的：人、原话存的时候就打过码）→ 面板一行：{t, t_text, why, who, said, from}"""
    out = []
    for x in list(entries or [])[: int(limit)]:
        if not isinstance(x, dict):
            continue
        try:
            t = int(float(x.get("t") or 0))
        except (TypeError, ValueError):
            t = 0
        out.append({
            "t": t,
            "t_text": hhmm(t, now, tz) if t else "",
            "why": scrub(_one(x.get("why"), 12)),
            "who": scrub(_one(x.get("who"), 40)),
            "said": scrub(_one(x.get("said"), 40)),
            "from": scrub(_one(x.get("from"), 20)),
        })
    return out


def ago_text(sec):
    """「刚刚」「3 分钟前」「2 小时前」"""
    try:
        s = max(0, int(sec))
    except (TypeError, ValueError):
        return ""
    if s < 60:
        return "刚刚"
    if s < 3600:
        return f"{s // 60} 分钟前"
    if s < 86400:
        return f"{s // 3600} 小时前"
    return f"{s // 86400} 天前"


BOT_ROLE = {"owner": "群主", "admin": "管理员", "member": "群员"}


def bot_role_name(role):
    return BOT_ROLE.get(str(role or ""), "")
