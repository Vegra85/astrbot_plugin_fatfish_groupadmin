#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""「规则拿不准时问一次模型」的花费（统一做法一.3，不用装 AstrBot）：python tests/test_judge_cost.py [插件目录 默认上一层]

  A 开关 use_llm 关着（默认）→ 什么模型都不调
  B judge_provider_id 留空、有决策模型（choose 回 quiet、0.9）→ 走决策模型、不调 llm_generate；账本只记次数（没有 token）
  C 决策模型抛 DecisionError（…not configured）→ 退到对话模型；决策那次不占名额；10 分钟内不再试决策模型
  D 决策模型出错 / 超时 → 不扣名额、失败照记，退到对话模型；连续 5 次 → 这一路先停，直接问对话模型
  E judge_daily_max 用满 → 当天不再问，日志一天只说一行；第二天清零；重启以后计数还在；并发也不超
  F 超时、抛错、回的是报错都不扣名额；连续失败 5 次停 10 分钟，熔断落盘、重启后还在；成功一次就清零
  G 走对话模型、上限还是默认值时按 30 次算；judge_daily_max 改过就按改的；judge_timeout_sec 夹在 3～20、真的传下去了
  H judge_provider_id 填了 → 直接问它（不问决策模型），上限按 judge_daily_max
  I 纯函数：决策模型的选项和概率 → 跟 parse_judge 一样的结果
号码都是编的（5 位以内），名字也是编的。
"""

import asyncio
import json
import re
import shutil
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fake_astrbot as fa  # noqa: E402

RES = []
TMP = Path(tempfile.mkdtemp(prefix="ga_judge_"))
DATA = [TMP / "a"]


def check(cond, msg, why=""):
    RES.append((bool(cond), msg))
    print(("  [过]   " if cond else "  [没过] ") + msg + ("" if cond or not why else f"\n           {str(why)[:900]}"))
    return bool(cond)


M, LOG, comp = fa.install(lambda: DATA[0])
fk = M.fk
judge = sys.modules[M.__package__ + ".core.judge"]
GID, SELF, OWNER = "7001", "10000", "10001"
GK = "napcat:" + GID
QUIET = {"target": "me", "action": "quiet", "minutes": None, "confidence": 95}
NONE = {"target": "none", "action": "none", "minutes": None, "confidence": 95}
NOT_CONFIGURED = "Decision provider is not configured"

# 时间：固定在北京时间某天中午（跨天不会碰巧发生），单测里拨 time.time 走时间（跟 test_words 的 H 段一样）
BASE = datetime(2026, 11, 20, 12, 0, tzinfo=timezone(timedelta(hours=8))).timestamp()
SHIFT = [0.0]
REAL_TIME = M.time.time
M.time.time = lambda: BASE + SHIFT[0]


def now():
    return M.time.time()


def fresh(name, cfg, ctx):
    """换一个数据目录、清掉 fishkit 记着的「决策模型没配」，新建一个插件实例"""
    DATA[0] = TMP / name
    fk._DECISION_OFF.clear()
    LOG.clear()
    return M.FatfishGroupAdmin(ctx, cfg)


async def say(p, text, role="owner", uid=OWNER, name="阿木"):
    e = fa.Ev(comp, uid, text, role=role, name=name, group=GID, self_id=SELF)
    await p._on_message(e)
    return e


def quiet(p, hours=24):
    p.store.put_mode(GK, "quiet", now() + hours * 3600, 2, OWNER, "阿木", "群主", "安静", now())


def mode(p):
    m = p.store.mode(GK, now())
    return m["mode"] if m else None


def by(p):
    return (p.ledger.stats(now=now()).get("by") or {}).get("judge") or {}


def lines(word, levels=("info", "warning", "error")):
    return [s for s in LOG.said(levels) if word in s]


async def section_a():
    print("[A 开关关着（默认）：什么都不调]")
    dec = fa.Decision(("quiet", 0.9))
    ctx = fa.Ctx(decision=dec)
    p = fresh("a", {}, ctx)
    quiet(p)
    await say(p, "可以说话了吗")
    await say(p, "你怎么还不安静")
    check(dec.calls == 0 and ctx.llm_calls == 0 and p.ledger.used("judge", now=now()) == 0,
          "use_llm 关着：决策模型、对话模型都没调，账本是空的", (dec.calls, ctx.llm_calls))
    check(mode(p) == "quiet" and lines("关着"), "拿不准的不改，日志写着「关着」", LOG.said()[-2:])
    await p.terminate()


async def section_b():
    print("\n[B 留空 + 有决策模型：走决策模型，不调 llm_generate，账本只记次数]")
    dec = fa.Decision(("quiet", 0.9))
    ctx = fa.Ctx(decision=dec)
    p = fresh("b", {"use_llm": True}, ctx)
    e = await say(p, "你怎么还不安静")
    m = p.store.mode(GK, now())
    check(dec.calls == 1 and ctx.llm_calls == 0, "问了决策模型一次，没调 llm_generate", (dec.calls, ctx.llm_calls))
    check(m and m["mode"] == "quiet" and round((m["until"] - now()) / 60) == 30 and (e.get_extra(M.EXTRA_ACK) or {}).get("kind") == "quiet",
          "决策模型说 quiet（概率 0.9 → 把握 90）→ 安静；时长没说 → 按默认 30 分钟（parse_span 认的）", m)
    b, st = by(p), p.ledger.stats(now=now())
    check(b.get("calls") == 1 and b.get("in") == b.get("hit") == b.get("out") == 0 and b.get("est") == 0,
          "账本：judge 记了 1 次，token 全是 0、也没按字数估（决策模型拿不到 token 数）", b)
    check(((st.get("models") or {}).get("decision") or {}).get("calls") == 1, "按模型记在「decision」名下", st.get("models"))
    q = dec.asked[0]
    check(set(q["criteria"]) == set(judge.ACTIONS) and "你怎么还不安静" in q["state"] and "阿木（群主）" in q["state"]
          and q["provider_id"] is None and q["question"], "问的：问题 + 六个选项（quiet / mute / restore / self_off / self_on / none）"
          "，state 里是原话和谁说的，用默认的决策模型", q)
    check(lines("问了模型（决策模型）") and lines("安静，把握 90"), "日志：问了模型（决策模型）：安静，把握 90", LOG.said()[-2:])
    dec.answer = ("mute", 0.5)
    await say(p, "为什么要我闭嘴")
    check(mode(p) == "quiet" and by(p).get("calls") == 2, "没把握（0.5 → 50）：不改，但这次照样算一次", (mode(p), by(p)))
    dec.answer = ("restore", 0.95)
    await say(p, "可以说话了吗")
    check(mode(p) is None and dec.calls == 3 and ctx.llm_calls == 0, "群主「可以说话了吗」，决策模型说 restore → 恢复", mode(p))
    v = p.snapshot()["judge"]
    check(v["today"] == 3 and v["max"] == 100 and v["tokens"] == {"in": 0, "hit": 0, "out": 0} and v["usd"] == 0
          and v["decision_calls"] == 3 and v["on"], "面板的花费：今天 3 / 100 次，token 和钱都是 0（只记次数）", v)
    await p.terminate()


async def section_c():
    print("\n[C 决策模型没配（DecisionError …not configured）→ 退到对话模型，决策那次不占名额]")
    dec = fa.Decision(exc=fa.DecisionError(NOT_CONFIGURED))
    ctx = fa.Ctx(decision=dec, llm=[QUIET])
    p = fresh("c", {"use_llm": True}, ctx)
    await say(p, "你怎么还不安静")
    check(dec.calls == 1 and ctx.llm_calls == 1 and mode(p) == "quiet", "先问决策模型（没配）→ 再问这个群的对话模型 → 安静",
          (dec.calls, ctx.llm_calls, mode(p)))
    check(p.ledger.used("judge", now=now()) == 1 and by(p).get("fail") == 0, "账本只记了对话模型那 1 次（决策那次没占名额、也不算失败）", by(p))
    kw = ctx.llm_kw[0]
    check(kw.get("chat_provider_id") == "p" and kw.get("system_prompt") == judge.JUDGE_SYSTEM and "说话的人：阿木（群主）" in kw.get("prompt", ""),
          "对话模型用的是 get_current_chat_provider_id 给的那个，问法跟以前一样", kw)
    check(by(p).get("in") == 120 and by(p).get("out") == 20, "对话模型那一路记了 token（120 进 / 20 出）", by(p))
    p.store.clear_mode(GK)
    await say(p, "谁让你安静了")
    check(dec.calls == 1 and ctx.llm_calls == 2, "10 分钟内不再试没配的决策模型，直接问对话模型", (dec.calls, ctx.llm_calls))
    check(len(lines("改问这个群的对话模型")) == 1, "「改问对话模型」日志一天只说一次", lines("改问这个群的对话模型"))
    await p.terminate()


async def section_d():
    print("\n[D 决策模型出错 / 超时：不扣名额、失败照记，退到对话模型；连续 5 次这一路先停]")
    dec = fa.Decision(exc=fa.DecisionError("System One endpoint returned HTTP 500"))
    ctx = fa.Ctx(decision=dec, llm=[NONE])
    p = fresh("d", {"use_llm": True}, ctx)
    quiet(p)
    await say(p, "第0遍：可以说话了吗")
    check(dec.calls == 1 and ctx.llm_calls == 1, "决策模型出错 → 退到对话模型", (dec.calls, ctx.llm_calls))
    check(p.ledger.used("judge", now=now()) == 1 and by(p).get("fail") == 1, "名额只扣了对话模型那 1 次；决策那次记成失败", by(p))
    dec.exc = asyncio.TimeoutError()
    await say(p, "第1遍：可以说话了吗")
    check(dec.calls == 2 and ctx.llm_calls == 2 and p.ledger.used("judge", now=now()) == 2 and by(p).get("fail") == 2,
          "决策模型超时 → 也不扣名额，退到对话模型", (dec.calls, ctx.llm_calls, by(p)))
    for i in range(2, 5):
        await say(p, f"第{i}遍：可以说话了吗")
    check(dec.calls == 5 and p._brk.open_until("decision", now()) > now(), "决策模型连续 5 次没答上来 → 这一路先停 10 分钟", dec.calls)
    await say(p, "第5遍：可以说话了吗")
    check(dec.calls == 5 and ctx.llm_calls == 6, "停着的时候：不问决策模型，直接问对话模型", (dec.calls, ctx.llm_calls))
    check(len(lines("决策模型连续 5 次没问成", ("warning",))) == 1, "停下来那一下记一行 warning", LOG.said(("warning",)))
    check(p.ledger.used("judge", now=now()) == 6, "名额只算对话模型那 6 次", by(p))
    await p.terminate()


async def section_e():
    print("\n[E 每天的上限：用满了当天不再问，日志一天只说一行；第二天清零；重启后还在；并发也不超]")
    ctx = fa.Ctx(llm=[NONE])
    p = fresh("e", {"use_llm": True, "judge_daily_max": 3}, ctx)
    quiet(p, 48)
    for i in range(6):
        await say(p, f"第{i}遍：可以说话了吗")
    check(ctx.llm_calls == 3 and p.ledger.used("judge", now=now()) == 3, "上限 3 次：问了 3 次，后面 3 句都没问", ctx.llm_calls)
    cap = lines("用完了")
    check(len(cap) == 1, "「今天的次数用完了」日志只说了一行", cap)
    check(any("没问成（今天的次数用完了）" in s for s in LOG.said(("debug",))), "后面那几条只记 debug", LOG.said(("debug",))[-2:])
    await p.terminate()
    p2 = M.FatfishGroupAdmin(ctx, {"use_llm": True, "judge_daily_max": 3})
    await say(p2, "重启以后：可以说话了吗")
    check(ctx.llm_calls == 3 and p2.ledger.used("judge", now=now()) == 3, "重启以后计数还在（落盘了）：今天还是不问", ctx.llm_calls)
    SHIFT[0] += 86400
    await say(p2, "隔天第1遍：可以说话了吗")
    check(ctx.llm_calls == 4 and p2.ledger.used("judge", now=now()) == 1, "第二天（按 AstrBot 的时区）清零，又问了", ctx.llm_calls)
    await p2.terminate()

    ctx = fa.Ctx(llm=[NONE], delay=0.05)
    p = fresh("e2", {"use_llm": True, "judge_daily_max": 3}, ctx)
    quiet(p, 48)
    f = {"at_me": True}
    await asyncio.gather(*[
        p._judge(fa.Ev(comp, OWNER, "x", role="owner", group=GID, self_id=SELF), GK, OWNER, "阿木", "群主",
                 dict(f, text=f"并发第{i}遍：可以说话了吗"))
        for i in range(6)
    ])
    check(ctx.llm_calls == 3 and p.ledger.used("judge", now=now()) == 3, "6 句同时来、上限 3：只调了 3 次（先占名额再调）", ctx.llm_calls)
    await p.terminate()


async def section_f():
    print("\n[F 失败不扣名额；连续 5 次熔断 10 分钟（落盘，重启后还在）；成功一次清零]")
    ctx = fa.Ctx(llm=["timeout", "error", "err", "timeout", "timeout", NONE])
    p = fresh("f", {"use_llm": True}, ctx)
    quiet(p, 48)
    for i in range(5):
        await say(p, f"第{i}遍：可以说话了吗")
    check(ctx.llm_calls == 5 and p.ledger.used("judge", now=now()) == 0, "超时、抛错、回的是报错（role=err）：5 次都没扣名额", by(p))
    check(by(p).get("fail") == 5, "失败次数照记：5 次", by(p))
    t_open = p._brk.open_until("llm", now())
    check(t_open > now() and abs(t_open - now() - 600) < 5, "连续 5 次没问成 → 停 10 分钟", t_open - now())
    await say(p, "第5遍：可以说话了吗")
    check(ctx.llm_calls == 5, "停着的时候不调", ctx.llm_calls)
    check(len(lines("问模型连续 5 次没问成", ("warning",))) == 1, "停下来那一下记一行 warning（一天一行）", LOG.said(("warning",)))
    await p.terminate()
    d = json.loads((DATA[0] / M.PLUGIN_NAME / "state.json").read_text(encoding="utf-8"))
    brk = d.get("brk") or {}
    check(isinstance(brk.get("llm:open"), dict) and brk.get("llm:n") is not None, "熔断状态落盘了（state.json 的 brk）", brk)
    p2 = M.FatfishGroupAdmin(ctx, {"use_llm": True})
    await say(p2, "第6遍：可以说话了吗")
    check(ctx.llm_calls == 5, "重启以后还停着", ctx.llm_calls)
    SHIFT[0] += 601
    await say(p2, "第7遍：可以说话了吗")
    check(ctx.llm_calls == 6 and p2.ledger.used("judge", now=now()) == 1, "10 分钟过了：又问了，这次问成了（扣 1 次）", ctx.llm_calls)
    check(not p2._brk.e.d and lines("又问成了"), "成功一次：连续失败清零（熔断记录都清了）", p2._brk.e.d)
    ctx.llm, ctx.llm_calls = ["timeout"] * 4 + [NONE], 0
    for i in range(5):
        await say(p2, f"再来第{i}遍：可以说话了吗")
    check(ctx.llm_calls == 5 and p2._brk.fails_of("llm") == 0,
          "清零以后：又失败 4 次不会停（第 5 次照问，问成了又清零）", (ctx.llm_calls, p2._brk.e.d))
    check(p2.ledger.used("judge", now=now()) == 2, "到这儿一共扣了 2 次（问成的那两次；失败的都退了）", by(p2))
    ctx.llm, ctx.llm_calls = ["garbage"], 0
    await say(p2, "再来第9遍：可以说话了吗")
    check(ctx.llm_calls == 1 and p2._brk.fails_of("llm") == 1 and p2.ledger.used("judge", now=now()) == 3,
          "回的看不懂：名额照扣（真花了 token），算一次失败", (p2._brk.e.d, by(p2)))
    await p2.terminate()


async def section_g():
    print("\n[G 对话模型那一路按 30 次；改过就按改的；最多等几秒夹在 3～20、真的传下去了]")
    ctx = fa.Ctx(llm=[NONE])
    p = fresh("g", {"use_llm": True}, ctx)
    quiet(p, 48)
    for i in range(31):
        if i and i % 9 == 0:
            SHIFT[0] += 3601  # 每个群每小时最多问 10 次（防刷）：拨过一小时
        await say(p, f"第{i}遍：可以说话了吗")
    check(ctx.llm_calls == 30 and p.ledger.used("judge", now=now()) == 30, "judge_daily_max 没改（100）、走对话模型：每天最多 30 次", ctx.llm_calls)
    check(p._judge_cap() == 100 and p._judge_cap(chat=True) == 30, "上限：决策模型 / 指定的模型 100，对话模型 30")
    check(len(lines("今天问对话模型的 30 次用完了")) == 1, "对话模型那一路用完了：日志一行", lines("用完了"))
    await p.terminate()
    q = fresh("g2", {"use_llm": True, "judge_daily_max": 50}, fa.Ctx())
    check(q._judge_cap() == 50 and q._judge_cap(chat=True) == 50, "judge_daily_max 改成 50：对话模型那一路也按 50")
    q = fresh("g3", {"use_llm": True, "judge_daily_max": -5}, fa.Ctx())
    check(q._judge_cap() == 0, "写成负数：当 0（不问）")
    for v, want in [(None, 8), (1, 3), (99, 20), ("abc", 8), (12, 12), (2.6, 3), (19.6, 20)]:
        cfg = {"use_llm": True} if v is None else {"use_llm": True, "judge_timeout_sec": v}
        q = fresh("g4", cfg, fa.Ctx())
        check(q._judge_timeout() == want, f"judge_timeout_sec={v!r} → 最多等 {want} 秒", q._judge_timeout())
    seen = {}
    real_ac, real_gl = fk.ask_choice, fk.guarded_llm

    async def ac(*a, **k):
        seen["decision"] = k.get("timeout")
        return await real_ac(*a, **k)

    async def gl(*a, **k):
        seen["llm"] = k.get("timeout")
        return await real_gl(*a, **k)

    fk.ask_choice, fk.guarded_llm = ac, gl
    try:
        q = fresh("g5", {"use_llm": True, "judge_timeout_sec": 99}, fa.Ctx(decision=fa.Decision(exc=fa.DecisionError(NOT_CONFIGURED))))
        await say(q, "你怎么还不安静")
    finally:
        fk.ask_choice, fk.guarded_llm = real_ac, real_gl
    check(seen.get("decision") == 20 and 18 <= (seen.get("llm") or 0) <= 20,
          "填 99：决策模型最多等 20 秒，退到对话模型时用剩下的时间（整次不超过 20 秒）", seen)
    await q.terminate()


async def section_h():
    print("\n[H judge_provider_id 填了：直接问它]")
    dec = fa.Decision(("quiet", 0.9))
    ctx = fa.Ctx(decision=dec, llm=[QUIET])
    p = fresh("h", {"use_llm": True, "judge_provider_id": "cheap_one"}, ctx)
    await say(p, "你怎么还不安静")
    check(dec.calls == 0 and ctx.llm_calls == 1 and ctx.llm_kw[0].get("chat_provider_id") == "cheap_one" and mode(p) == "quiet",
          "不问决策模型，直接问配的那个模型 → 安静", (dec.calls, ctx.llm_kw[:1]))
    check(lines("问了模型（指定的模型）"), "日志写着「指定的模型」", LOG.said()[-2:])
    v = p.snapshot()["judge"]
    check(v["route"] == "指定的模型" and v["provider"] == "cheap_one" and v["today"] == 1 and v["max"] == 100
          and v["tokens"]["in"] == 120 and v["usd"] > 0 and not any(re.search(r"\d{5,}", str(x)) for x in v.values() if isinstance(x, str)),
          "面板的花费：用的哪个、今天 1 / 100 次、token、按价格折的钱", v)
    await p.terminate()


def section_i():
    print("\n[I 纯函数：决策模型的回答 → 跟 parse_judge 一样的结果]")
    r = judge.decision_result("quiet", 0.9)
    check(r == {"target": "me", "action": "quiet", "minutes": None, "confidence": 90}, "quiet、0.9 → me / quiet / 时长留空 / 90", r)
    check(judge.judge_kind(r, admin=True) == "quiet" and judge.judge_kind(r, admin=False) == "not_admin", "接着照旧按身份卡（judge_kind）")
    check(judge.decision_result("none", 0.99)["target"] == "none", "none → target 也写 none")
    check(judge.decision_result("weird", 0.9) is None and judge.decision_result(None, 0.9) is None, "认不出的选项 → None（当没问成）")
    check(judge.decision_result("mute", None, 0.8)["confidence"] == 80, "没给概率：用它的 confidence")
    for p, want in [("abc", 0), (float("nan"), 0), (float("inf"), 0), (1.7, 100), (-0.2, 0), (0.705, 70)]:
        got = judge.decision_result("quiet", p)["confidence"]
        check(got == want, f"概率 {p!r} → 把握 {want}", got)
    q, crit, state = judge.decision_question("小王10003", "群主", "你怎么还不安静", {"at_me": True, "at_other": ["小李20004"]})
    check(set(crit) == set(judge.ACTIONS) and q and "你怎么还不安静" in state and not re.search(r"\d{5,}", state + q + "".join(crit.values())),
          "问决策模型的：六个选项；state 里有原话；名字里的号码换成「[号]」", state)
    check(judge.judge_text(r) == "安静，把握 90" and judge.judge_text(None) == "没问成"
          and judge.judge_text({"action": "mute", "target": "me", "minutes": 60.0, "confidence": 85}) == "静音，把握 85，60 分钟",
          "日志里的写法：安静，把握 90 / 静音，把握 85，60 分钟")


async def main():
    await section_a()
    await section_b()
    await section_c()
    await section_d()
    await section_e()
    await section_f()
    await section_g()
    await section_h()
    section_i()


try:
    asyncio.run(main())
finally:
    M.time.time = REAL_TIME
    shutil.rmtree(TMP, ignore_errors=True)

ok = sum(1 for c, _ in RES if c)
bad = [m for c, m in RES if not c]
print("\n" + "=" * 60 + f"\n  结果：{ok} 项过了" + (f"，{len(bad)} 项没过" if bad else "，全过"))
for m in bad:
    print("    -", m)
print("=" * 60)
sys.exit(1 if bad else 0)
