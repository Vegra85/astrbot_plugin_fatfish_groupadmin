#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""入口闸门 + 发送时复查 + 工具直发 + 唤醒事件 + 会话开关 + 4.30 等上一轮 + 拦截计数（不用装 AstrBot）：
python tests/test_gate_flow.py [插件目录 默认上一层]

  A core/gate.decide_from：按来源判（纯函数；不给来源 = 跟 decide 一样）
  B core/counts：按天、按群、按原因记数，最近 10 条，跨天清零，群数有上限
  C 入口闸门：不放的只 should_call_llm(True)、不 stop_event；@ 它的、群管改状态的那句、普通指令不挡；静音 / 禁言挡
  D 收尾 handler：被我们挡过的那一轮替天使之心收口；没挡过的不动
  E 发送时复查：叫模型之后才静音 → 模型结果清空；指令 / 别的插件的回复不动；群管那句照放；报错文案按当时的状态判
  F 工具直发 send_message_to_user：本群静音 → 清空；别的工具不动；裸群号发别的群按目标群判；禁言一律清
  G 唤醒事件（4.30 AgentWakeupEvent / 4.29 CronMessageEvent）和伪造的主动消息；唤醒事件的字不拿去认话
  H 静音时打断正在生成的回复（默认关）
  I 会话开关：4.29.4 WebUI 按会话关了本插件 → 各个钩子直接 return
  J 4.30：改状态的那句，这个会话还有一轮在跑 → 最多等 3 秒
  K 计数接进插件：只记本来会叫模型的那几条（没找它的闲聊不算）、同一个事件只记一次、/说了算 里有「今天拦下」、落盘、跨天清零；
    攒在内存里，最多每分钟并进存档一次（不是每拦一条就标脏、重写 state.json）
  L 发完：报错那条不算「它刚回了谁」；M 流式那一轮记一行；N 别的插件已经挡了 → 不替它叫醒；O 日志里没有号码和名字
  P 入口在 maxsize - 1（排在自带主动回复前面）；4.30 上入口挡下的真人 / 伪造消息另设 agent_stop_requested（不被并进正在跑的那一轮，
    唤醒事件不设；指令判了不放只设这个）；4.30 run_turn 造的唤醒事件在会话覆盖里关了本插件的群，等待钩子不管
号码都是编的（5 位以内），名字也是编的。
"""

import asyncio
import importlib
import itertools
import json
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fake_astrbot as fa  # noqa: E402

RES = []
TMP = Path(tempfile.mkdtemp(prefix="ga_flow_"))
DATA = [TMP / "a"]


def check(cond, msg, why=""):
    RES.append((bool(cond), msg))
    print(("  [过]   " if cond else "  [没过] ") + msg + ("" if cond or not why else f"\n           {str(why)[:900]}"))
    return bool(cond)


M, LOG, comp = fa.install(lambda: DATA[0])
fk = M.fk
ALL = []  # 整个文件跑下来的每一行日志（O 段查隐私；中途 clear 之前先攒到这里）


def clear_log():
    ALL.extend(LOG.lines)
    LOG.clear()


def strings(x):
    """一个结构里所有的字符串值（键、时间戳这些数字不算）"""
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for v in x.values():
            yield from strings(v)
    elif isinstance(x, (list, tuple)):
        for v in x:
            yield from strings(v)
PKG = M.__name__.rsplit(".", 1)[0]
gate = importlib.import_module(PKG + ".core.gate")
counts = importlib.import_module(PKG + ".core.counts")
API = sys.modules["astrbot.api"]

GID, GID2, SELF = "7001", "7002", "10000"
OWNER, ADMIN, ORANGE, WANG = "10001", "10002", "20002", "30003"
NAMES = {OWNER: "阿木", ADMIN: "阿珍", ORANGE: "小橙", WANG: "老王"}
ROLES = {OWNER: "owner", ADMIN: "admin"}
GK, GK2 = "napcat:" + GID, "napcat:" + GID2
UMO = "napcat:GroupMessage:" + GID
SEND = fa.Tool("send_message_to_user")


def ev(uid, text="", at_me=True, group=GID, cmd=False, **kw):
    return fa.FullEv(comp, uid, text, at_me=at_me, group=group, role=ROLES.get(uid, "member"), name=NAMES.get(uid, "某人"),
                     self_id=SELF, cmd=cmd, **kw)


def plugin(cfg=None, ctx=None, d="x"):
    DATA[0] = TMP / d
    return M.FatfishGroupAdmin(ctx or fa.FlowCtx(), dict({"names": ["小鱼"]}, **(cfg or {})))


def args(text="喝水啦", session=None):
    a = {"messages": [{"type": "plain", "text": text}]}
    if session is not None:
        a["session"] = session
    return a


def mode(p, gk=GK):
    m = p.store.mode(gk, M.time.time())
    return m["mode"] if m else None


def section_a():
    print("[A core/gate.decide_from：按来源判（纯函数）]")
    grid = list(itertools.product([False, True], [None, "quiet", "mute"], [False, True], [False, True], [False, True],
                                  [None, "quiet", "mute", "restore", "denied", "self_off", "self_on"]))
    bad = [g for g in grid if gate.decide_from("person", *g)[:2] != gate.decide(*g) or gate.decide_from("person", *g)[2]]
    check(not bad, f"真人（person）：{len(grid)} 种组合跟 decide 一模一样", bad[:3])
    bad = [g for g in grid if gate.decide_from("replay", *g)[:2] != gate.decide(*g)]
    check(not bad, "掉线补回重放的真人消息（replay）：也跟 decide 一样", bad[:3])
    check(gate.decide_from() == (True, "", ""), "什么都不给：放行（新参数的默认值等于老行为）")
    check(gate.decide(mode="mute", admin=False, direct=True, ack_kind="self_off") == (False, "静音"), "decide 本身没动（J 段照旧）")
    for o in gate.TASK_ORIGINS:
        check(gate.decide_from(o, banned=True) == (False, "被禁言", ""), f"{o}：被禁言 → 拦（发不出去，叫模型白花钱）")
        check(gate.decide_from(o, mode="quiet") == (True, "", "") and gate.decide_from(o, hushed=True) == (True, "", ""),
              f"{o}：安静、别接他 → 放行（是有人明确要过的）")
        check(gate.decide_from(o, mode="mute") == (True, "", gate.TASK_LET), f"{o}：静音 → 默认放行，只记一笔")
        check(gate.decide_from(o, mode="mute", mute_blocks_tasks=True) == (False, "静音", gate.TASK_BLOCK),
              f"{o}：静音 + 开了「静音时也拦定时 / 后台任务」→ 拦")
    for o in gate.LIKE_MSG_ORIGINS:
        check(gate.decide_from(o, mode="quiet", admin=True, direct=True, ack_kind="quiet") == (False, "安静", ""),
              f"{o}：安静 → 拦（当没人找它；身份、@、ack 都不看）")
        check(gate.decide_from(o, mode="mute", admin=True, direct=True) == (False, "静音", ""), f"{o}：静音 → 拦")
        check(gate.decide_from(o, hushed=True) == (False, "别接他", "") and gate.decide_from(o) == (True, "", ""),
              f"{o}：说过别接他的人照样不接；没状态放行")
    check(gate.decide_from("ours", mode="mute", hushed=True) == (True, "", "") and gate.decide_from("ours", banned=True)[0] is False,
          "兄弟插件自己发起的（ours）：只在禁言时拦")
    check(gate.decide_from("person", mode="quiet", admin=True, direct=True, ack_kind="quiet", other_group=True) == (False, "安静", ""),
          "发到别的群：安静 → 拦（那个群里没人找它）")
    check(gate.decide_from(mode="mute", other_group=True)[1] == "静音" and gate.decide_from(hushed=True, other_group=True)[0]
          and gate.decide_from(banned=True, other_group=True)[1] == "被禁言", "发到别的群：静音、禁言拦，「别接他」不适用")
    check(gate.decide_from("cron", mode="mute", other_group=True)[0] is False, "定时任务发到别的群：静音也拦（那个群里没人要过）")


def section_b():
    print("\n[B core/counts：按天、按群、按原因]")
    rf = counts.reason_of
    check(rf("被禁言") == rf("被禁言（发送前）") == "禁言" and rf("静音（发送前）") == "静音" and rf("安静") == "安静"
          and rf("别接他") == "别接他" and rf("静音", "task") == "定时任务" and rf("别的") == "", "原因归成五类", [rf("被禁言"), rf("静音", "task")])
    d1, d2 = "2026-11-26", "2026-11-27"
    c = counts.BlockCounts()
    for i in range(12):
        c.add("g:aaaa", "安静", d1, 100 + i, "群#k3fa", "「小*」(人#abcd)", "今天吃什么")
    for i in range(3):
        c.add("g:aaaa", "别接他", d1, 200 + i, "群#k3fa", "「老*」(人#efgh)", "随便聊聊")
    c.add_let("g:aaaa", d1, 300, "群#k3fa", "定时任务", "提醒喝水")
    c.add_let("g:aaaa", d1, 301, "群#k3fa", "定时任务", "提醒喝水")
    check(c.line("g:aaaa", d1) == "今天拦下：安静 12 条、别接他 3 条；静音中放行了 2 个定时 / 后台任务（只记一笔，没拦）",
          "一行：「今天拦下：安静 12 条、别接他 3 条」（放行的另说）", c.line("g:aaaa", d1))
    check(not c.add("g:aaaa", "不认识", d1, 400) and not c.add("", "安静", d1, 400), "原因认不出、没给群：不记")
    check(len(c.recent) == 10 and c.recent_of()[0]["why"] == counts.LET and c.recent_of()[0]["t"] == 301,
          "最近的只留 10 条（新的在前）", [x["why"] for x in c.recent_of()])
    check(c.line("g:bbbb", d1) == "" and c.today("g:aaaa", d2) == {}, "别的群 / 别的天：没有")
    c2 = counts.BlockCounts(json.loads(json.dumps(c.dump(), ensure_ascii=False)))
    check(c2.line("g:aaaa", d1) == c.line("g:aaaa", d1) and len(c2.recent) == 10, "存成 JSON 再读回来：一样")
    c2.add("g:aaaa", "静音", d2, 500, "群#k3fa")
    check(c2.today("g:aaaa", d1) == {} and c2.line("g:aaaa", d2) == "今天拦下：静音 1 条" and len(c2.recent) == 10,
          "跨天：清零（最近 10 条照留）", (c2.today("g:aaaa", d2), c2.day))
    c3 = counts.BlockCounts(cap=3)
    for i in range(5):
        c3.add(f"g:{'abcde'[i] * 4}", "安静", d1, 1000 + i, "群#?")
    check(len(c3.by) == 3 and "g:eeee" in c3.by and "g:aaaa" not in c3.by, "群数有上限：超了删最久没动的", list(c3.by))
    check(c.total(d1) == {"安静": 12, "别接他": 3, counts.LET: 2} and c.total(d2) == {}, "今天所有群加起来", c.total(d1))
    check(counts.BlockCounts({"day": d1, "by": {"g:x": {"n": {"安静": "x", "静音": 2}, "let": None}, "g:y": "坏"}, "recent": "坏"})
          .today("g:x", d1) == {"静音": 2}, "存档里写坏了的那几项：跳过，不报错")


async def section_c():
    print("\n[C 入口闸门：只 should_call_llm(True)，不 stop_event]")
    p = plugin(d="c")
    await p.on_message(ev(OWNER, "安静点"))
    check(mode(p) == "quiet", "（准备）群主 @ 它「安静点」→ 安静")
    e = ev(ORANGE, "今天吃什么", at_me=False)
    await p.on_message(e)
    check(e.llm_calls == [True] and e.call_llm is True and not e.stopped,
          "安静中群友没 @ 的：入口 should_call_llm(True)（禁止默认的叫模型），没有 stop_event（别的插件照样看得到）", (e.llm_calls, e.stopped))
    br = fk.block_reasons(e)
    check(e.get_extra(M.EXTRA_BLOCKED) == "安静" and br and br[0]["plugin"] == M.PLUGIN_NAME and br[0]["why"] == "安静",
          "事件上记着是谁挡的、为什么（fishkit_block + 本插件的标记）", br)
    e = ev(ORANGE, "你好")
    await p.on_message(e)
    check(not e.llm_calls and not e.get_extra(M.EXTRA_BLOCKED), "安静中 @ 它的：不挡")
    e = ev(ADMIN, "小鱼恢复", at_me=False)
    e.is_at_or_wake_command = False
    await p.on_message(e)
    check(not e.llm_calls and e.is_at_or_wake_command and (e.get_extra(M.EXTRA_ACK) or {}).get("kind") == "denied" and mode(p) == "quiet",
          "群管理员叫名字「小鱼恢复」（群主设的撤不掉）：改状态的那句不挡、替它叫醒（模型知道撤不掉）", (e.llm_calls, e.get_extra(M.EXTRA_ACK)))
    e = ev(WANG, "/说了算", at_me=False, cmd=True)
    await p.on_message(e)
    check(not e.llm_calls, "普通指令（/说了算 之类）：不挡")
    await p.on_message(ev(OWNER, "闭嘴"))
    check(mode(p) == "mute", "（准备）群主「闭嘴」→ 静音")
    e1, e2, e3 = ev(WANG, "在吗"), ev(ORANGE, "别理我"), ev(OWNER, "你好")
    for x in (e1, e2, e3):
        await p.on_message(x)
    check(e1.llm_calls == [True] and e2.llm_calls == [True] and not e1.stopped and not e2.stopped,
          "静音中群友 @ 它（包括「别理我」）：入口就挡（4.30 不会被并进群管那一轮）", (e1.llm_calls, e2.llm_calls))
    check(not e3.llm_calls, "静音中群主 @ 它：不挡")
    now = M.time.time()
    p.store.set_ban(GK, False, now + 600, "", now)
    e4, e5 = ev(OWNER, "在吗"), ev(OWNER, "可以说话了")
    for x in (e4, e5):
        await p.on_message(x)
    check(e4.llm_calls == [True] and e5.llm_calls == [True] and e4.get_extra(M.EXTRA_BLOCKED) == "被禁言",
          "被禁言：全挡（群主的话、改状态的那句也挡）", (e4.llm_calls, e5.llm_calls))
    pm = ev(WANG, "在吗", group="")
    await p.on_message(pm)
    check(not pm.llm_calls, "私聊：不归这个插件管")
    p2 = plugin({"enabled": False}, d="c2")
    p2.store.put_mode(GK, "quiet", now + 600, 2, OWNER, "阿木", "群主", "安静", now)
    e = ev(ORANGE, "随便说说", at_me=False)
    await p2.on_message(e)
    check(not e.llm_calls, "总开关关着：什么都不挡")
    thin = fa.Ev(comp, ORANGE, "今天天气", at_me=False, self_id=SELF)  # 没有 should_call_llm（test_words 那种薄桩）
    p.store.lift_ban(GK, None, now)
    p.store.put_mode(GK, "quiet", now + 600, 2, OWNER, "阿木", "群主", "安静", now)  # 上面群主「可以说话了」撤掉了静音
    await p.on_message(thin)
    check(getattr(thin, "call_llm", None) is True and not thin.stopped, "事件没有 should_call_llm：退回直接设 call_llm，不报错")
    await p.terminate()
    await p2.terminate()


async def section_d():
    print("\n[D 收尾 handler：替天使之心收口]")
    led = fa.AngelLedger()
    p = plugin(ctx=fa.FlowCtx(stars={"astrbot_plugin_angel_heart": fa.angel_star(led)}), d="d")
    now = M.time.time()
    p.store.put_mode(GK, "quiet", now + 3600, 2, OWNER, "阿木", "群主", "安静", now)
    e = ev(ORANGE, "随便聊聊", at_me=False)
    await p.on_message(e)
    e.set_extra("angelheart_work_id", "w1")  # 天使之心在 -10 登记了「处理中」
    await p.on_message_last(e)
    check(len(led.done) == 1 and led.done[0][:3] == (UMO, "w1", "failed") and e.get_extra("angelheart_work_id") == "",
          "被入口闸门挡过、事件上有天使之心的 work_id → 替它记成结束（同一轮只记一次）", led.done)
    await p.on_message_last(e)
    check(len(led.done) == 1, "再跑一次收尾：不重复记")
    e2 = ev(ORANGE, "你好")
    await p.on_message(e2)
    e2.set_extra("angelheart_work_id", "w2")
    await p.on_message_last(e2)
    check(len(led.done) == 1 and e2.get_extra("angelheart_work_id") == "w2", "没挡过的那一轮：不动（等它自己发完）")
    await p.terminate()


async def section_e():
    print("\n[E 发送时复查：按发出这一刻的状态]")
    p = plugin(d="e")
    e = ev(WANG, "讲个笑话")
    await p.on_message(e)
    check(not e.llm_calls, "（准备）群里正常：@ 它的放行，去叫模型")
    await p.on_message(ev(OWNER, "闭嘴"))  # 模型还在生成，群主说了「闭嘴」
    e.set_result(fa.Result(comp, "从前有座山"))
    clear_log()
    await p.on_decorate(e)
    check(not e.get_result().chain and e.stopped, "发送前群主改成了静音 → 模型结果清空、走了 _block（这一轮停下）", e.get_result().chain)
    check(any("在静音（到 " in s and "模型刚生成的这条不发" in s for s in LOG.said()), "日志写清楚：在静音、模型刚生成的这条不发", LOG.said())
    cmd = ev(WANG, "/说了算", cmd=True)
    cmd.set_result(fa.Result(comp, "鱼力max · 群管说了算 · 本群", kind="GENERAL_RESULT"))
    kw = ev(WANG, "早", at_me=False)
    kw.set_result(fa.Result(comp, "别的插件的关键词回复", kind="GENERAL_RESULT"))
    for x in (cmd, kw):
        await p.on_decorate(x)
    check(cmd.get_result().chain and kw.get_result().chain and not cmd.stopped and not kw.stopped,
          "同一时刻（静音中）：指令回复、别的插件的回复不动（安静只管模型）")
    own = ev(OWNER, "闭嘴十分钟")
    await p.on_message(own)
    own.set_result(fa.Result(comp, "好的"))
    await p.on_decorate(own)
    check(own.get_result().chain and not own.stopped, "群管改状态的那一句：照放（ack 取本事件的）")
    p.store.clear_mode(GK, 99, M.time.time())
    e10 = ev(WANG, "问个问题")
    await p.on_message(e10)
    e10.set_result(fa.Result(comp, "LLM 响应错误: 超时了", kind="GENERAL_RESULT"))
    await p.on_decorate(e10)
    check(e10.get_result().chain, "群里正常：报错文案照发（这条该不该发跟以前一样）")
    e11 = ev(WANG, "再问一个")
    await p.on_message(e11)
    await p.on_message(ev(OWNER, "闭嘴"))
    e11.set_result(fa.Result(comp, "LLM 响应错误: 超时了", kind="GENERAL_RESULT"))
    await p.on_decorate(e11)
    check(not e11.get_result().chain, "报错文案也按当时的状态判：叫模型之后群主说了「闭嘴」→ 不发（4.29.4 报错是 GENERAL_RESULT）")
    fin = ev(WANG, "流式")
    fin.set_result(fa.Result(comp, "早就发出去的字", kind="STREAMING_FINISH"))
    await p.on_decorate(fin)
    check(fin.get_result().chain, "流式那一轮收尾（STREAMING_FINISH）：字早就发出去了，不复查")
    now = M.time.time()
    p.store.set_ban(GK, False, now + 600, "", now)
    cmd2 = ev(OWNER, "/说了算", cmd=True)
    cmd2.set_result(fa.Result(comp, "鱼力max · 群管说了算", kind="GENERAL_RESULT"))
    await p.on_decorate(cmd2)
    check(not cmd2.get_result().chain, "被禁言：指令回复也清（KS5：禁言期间什么都不发）")
    await p.terminate()


async def section_f():
    print("\n[F 工具直发 send_message_to_user]")
    p = plugin(d="f")
    now = M.time.time()
    p.store.put_mode(GK, "mute", now + 3600, 2, OWNER, "阿木", "群主", "闭嘴", now)
    e = ev(WANG, "等会儿提醒我喝水")
    a = args()
    clear_log()
    await p.on_tool(e, SEND, a)
    check(a["messages"] == [], "发本会话、群在静音 → messages 清成 []（工具回模型「是空的」，什么都不发）", a)
    check(any("send_message_to_user 要发的那条清掉了" in s for s in LOG.said()), "日志记一行", LOG.said())
    other = {"query": "天气", "messages": [{"type": "plain", "text": "x"}]}
    await p.on_tool(e, fa.Tool("web_search"), other)
    check(other["messages"], "别的工具：不动")
    o = ev(OWNER, "发个通知")
    a = args()
    await p.on_tool(o, SEND, a)
    check(a["messages"], "静音中群主 @ 它的这一轮：照发")
    a = args(session=GID2)
    await p.on_tool(e, SEND, a)
    check(a["messages"], "只给裸群号、发别的群：那个群正常 → 照发（按目标群判）")
    p.store.put_mode(GK2, "quiet", now + 600, 2, OWNER, "阿木", "群主", "安静", now)
    a = args(session=GID2)
    await p.on_tool(o, SEND, a)
    check(a["messages"] == [], "发别的群、那个群在安静 → 清掉（那个群里没人找它，群主的这一轮也一样）")
    p.store.clear_mode(GK2, 99, now)
    p.store.set_hush(GK2, WANG, now + 600, "老王", "别理我", now)
    a = args(session=GID2)
    await p.on_tool(e, SEND, a)
    check(a["messages"], "发别的群：「别接他」不适用")
    a = args(session="napcat:FriendMessage:" + ORANGE)
    await p.on_tool(e, SEND, a)
    check(a["messages"], "发私聊：不归这个插件管")
    p.store.set_ban(GK, False, now + 600, "", now)
    a = args()
    await p.on_tool(o, SEND, a)
    check(a["messages"] == [], "被禁言：一律清（群主的这一轮也清）")
    p.store.set_ban(GK2, True, 0, "", now)
    a = args(session=GID2)
    p.store.lift_ban(GK, None, now)
    p.store.clear_mode(GK, 99, now)
    await p.on_tool(ev(WANG, "你好"), SEND, a)
    check(a["messages"] == [], "目标群被禁言（全员禁言）：一律清")
    await p.terminate()


async def section_g():
    print("\n[G 唤醒事件和伪造的主动消息]")
    p = plugin(d="g")
    now = M.time.time()
    key, day = p._log_key(GK), p._clock.day(now)
    p.store.set_ban(GK, False, now + 600, "", now)
    w = fa.WakeEv(comp, "cron", "提醒大家喝水")
    await p.on_message(w)
    check(w.get_group_id() == "" and w.llm_calls == [True], "4.30 定时唤醒（没有 group_id，群号在 umo 里）+ 被禁言 → 入口就挡（不白叫模型）")
    p.store.lift_ban(GK, None, now)
    p.store.put_mode(GK, "quiet", now + 3600, 2, OWNER, "阿木", "群主", "安静", now)
    p.store.set_hush(GK, ORANGE, now + 3600, "小橙", "别理我", now)
    w2 = fa.WakeEv(comp, "cron", "提醒大家喝水")
    w3 = fa.WakeEv(comp, "background_task", "后台任务做完了，把结果告诉他", sender=ORANGE, copy_group=True, name="小橙")
    for x in (w2, w3):
        await p.on_message(x)
        p._gate(x)
    check(not w2.llm_calls and not w3.llm_calls and not w2.stopped and not w3.stopped,
          "安静、别接他：定时唤醒、后台任务唤醒放行（有人明确要过的；以前被当成没 @ 它吞掉）")
    p.store.put_mode(GK, "mute", now + 3600, 2, OWNER, "阿木", "群主", "闭嘴", now)
    clear_log()
    w4 = fa.WakeEv(comp, "cron", "提醒大家喝水")
    await p.on_message(w4)
    p._gate(w4)
    a = args()
    await p.on_tool(w4, SEND, a)
    check(not w4.llm_calls and not w4.stopped and a["messages"], "静音：定时任务默认放行（拦下就永久丢了：默认只记不做）")
    check(p._counts.let_today(key, day) == 1, "放行的记一笔（同一个事件入口、要叫模型之前、工具三处只记一次）", p._counts.dump())
    check(any("照常跑（只记一笔" in s for s in LOG.said()), "日志说一声（每群每天一次）", LOG.said())
    cfg = {"mute_blocks_tasks": True}
    q = plugin(cfg, d="g2")
    q.store.put_mode(GK, "mute", now + 3600, 2, OWNER, "阿木", "群主", "闭嘴", now)
    w5 = fa.WakeEv(comp, "background_task", "结果回来了", sender=WANG, copy_group=True)
    await q.on_message(w5)
    check(w5.llm_calls == [True] and q._counts.today(q._log_key(GK), day) == {"定时任务": 1},
          "开了「静音时也拦定时 / 后台任务」→ 拦，记成「定时任务」", q._counts.dump())
    print("  —— 4.29.4 的定时任务（平台名 cron）：只走 agent 钩子，工具这一道是唯一能拦的地方")
    r = plugin(d="g3")
    c1 = fa.CronMessageEvent(comp, "提醒大家喝水")
    check(fk.event_origin(c1) == "cron" and r._group_key(c1) == GK, "认得出是定时任务、哪个群（从 umo 解析）")
    r.store.set_ban(GK, False, now + 600, "", now)
    a = args()
    await r.on_tool(c1, SEND, a)
    check(a["messages"] == [], "被禁言 → 清掉")
    r.store.lift_ban(GK, None, now)
    r.store.put_mode(GK, "quiet", now + 3600, 2, OWNER, "阿木", "群主", "安静", now)
    a = args()
    await r.on_tool(fa.CronMessageEvent(comp, "提醒大家喝水"), SEND, a)
    check(a["messages"], "安静 → 照发")
    r.store.put_mode(GK, "mute", now + 3600, 2, OWNER, "阿木", "群主", "闭嘴", now)
    a = args()
    c2 = fa.CronMessageEvent(comp, "提醒大家喝水", background=True)
    await r.on_tool(c2, SEND, a)
    check(fk.event_origin(c2) == "background_task" and a["messages"] and r._counts.let_today(r._log_key(GK), day) == 1,
          "静音 → 默认照发、记一笔「放行」")
    r2 = plugin({"mute_blocks_tasks": True}, d="g4")
    r2.store.put_mode(GK, "mute", now + 3600, 2, OWNER, "阿木", "群主", "闭嘴", now)
    a = args()
    await r2.on_tool(fa.CronMessageEvent(comp, "提醒大家喝水"), SEND, a)
    check(a["messages"] == [], "静音 + 开了开关 → 清掉")
    print("  —— 别的插件伪造的主动消息")
    pe = fa.ProactiveMessageEvent(comp, WANG, "来聊天呀", at_me=False, group=GID, self_id=SELF)
    p.store.put_mode(GK, "quiet", now + 3600, 2, OWNER, "阿木", "群主", "安静", now)
    await p.on_message(pe)
    check(fk.event_origin(pe) == "proactive" and pe.llm_calls == [True], "伪造的主动消息在安静中被拦（当没人找它）")
    pe2 = fa.ProactiveMessageEvent(comp, WANG, "来聊天呀", at_me=True, group=GID, self_id=SELF)
    await p.on_message(pe2)
    check(pe2.llm_calls == [True], "伪造的里面带着 @ 它：照样拦（不看它自己写的 @）")
    print("  —— 唤醒事件的字不拿去认话")
    s = plugin(d="g5")
    wb = fa.WakeEv(comp, "background_task", "小鱼安静点", sender=OWNER, copy_group=True, admin=True, name="阿木")
    await s.on_message(wb)
    check(mode(s) is None and not wb.get_extra(M.EXTRA_ACK), "后台任务唤醒复制了群主（还是 AstrBot 管理员）的发送人、字里叫了名字让它安静：不改状态")
    await s.on_message(fa.CronMessageEvent(comp, "小鱼闭嘴"))
    check(mode(s) is None, "4.29 的定时任务事件：也不认")
    ctrl = ev(OWNER, "小鱼安静点", at_me=False)
    await s.on_message(ctrl)
    check(mode(s) == "quiet", "（对照）群主本人叫名字说同一句 → 安静")
    for x in (p, q, r, r2, s):
        await x.terminate()


async def section_h():
    print("\n[H 静音时打断正在生成的回复（默认关）]")
    calls, real = [], fk.request_stop_turns
    fk.request_stop_turns = lambda umo, exclude=None: calls.append((umo, exclude)) or 2
    try:
        p = plugin(d="h")
        await p.on_message(ev(OWNER, "闭嘴"))
        check(mode(p) == "mute" and not calls, "关着（默认）：静音了也不调 request_stop_turns")
        q = plugin({"stop_inflight_on_mute": True}, d="h2")
        await q.on_message(ev(OWNER, "安静点"))
        check(not calls, "开着、群主让它「安静」：不打断（@ 它的那条在途回复本来就该发）")
        e = ev(OWNER, "闭嘴")
        await q.on_message(e)
        check(len(calls) == 1 and calls[0][0] == UMO and calls[0][1] is e, "开着：设静音成功后调一次，exclude 是本事件", calls)
        await q.on_message(ev(ADMIN, "闭嘴五分钟"))
        check(len(calls) == 1 and (mode(q) == "mute"), "群管理员再说「闭嘴五分钟」（群主设的静音管得更久，没改）：不再调", calls)
        z = plugin({"stop_inflight_on_mute": True}, d="h3")
        await z.on_message(ev(OWNER, "安静两小时"))
        await z.on_message(ev(ADMIN, "闭嘴"))
        check(len(calls) == 2 and mode(z) == "mute", "群管理员在群主的安静上往严了加「闭嘴」（加在上面）：也调", calls)
        fk.request_stop_turns = lambda umo, exclude=None: -1
        clear_log()
        y = plugin({"stop_inflight_on_mute": True}, d="h4")
        await y.on_message(ev(OWNER, "闭嘴"))
        check(mode(y) == "mute" and any("没有这个接口" in s for s in LOG.said()), "接口拿不到（返回 -1）：不报错，只靠发送前、工具直发两道", LOG.said())
        for x in (p, q, z, y):
            await x.terminate()
    finally:
        fk.request_stop_turns = real


async def section_i():
    print("\n[I 会话开关：4.29.4 WebUI 按会话关了本插件]")
    API.sp = fa.Sp(off={UMO: [M.PLUGIN_NAME]})
    fk._HOOK_CACHE.clear()
    try:
        p = plugin(d="i")
        now = M.time.time()
        p.store.put_mode(GK, "quiet", now + 3600, 2, OWNER, "阿木", "群主", "安静", now)
        e = ev(WANG, "随便说说", at_me=False)
        await p.gate(e)
        check(not e.stopped, "要叫模型之前：直接 return（不拦）")
        req = fa.Req()
        await p.on_llm_req(ev(WANG, "你好"), req)
        check(not req.extra_user_content_parts, "回话请求：不加给模型的那段")
        p.store.set_ban(GK, False, now + 600, "", now)
        e2 = ev(WANG, "x")
        e2.set_result(fa.Result(comp, "要发的", kind="GENERAL_RESULT"))
        await p.on_decorate(e2)
        check(e2.get_result().chain, "发送前：直接 return（不清）")
        a = args()
        await p.on_tool(e2, SEND, a)
        check(a["messages"], "调工具之前：直接 return（不清）")
        await p.after_sent(ev(WANG, "x"))
        check(not p._recent, "发完：不记「刚回了谁」")
        e3 = ev(WANG, "y", at_me=False, group=GID2)
        p.store.put_mode(GK2, "quiet", now + 3600, 2, OWNER, "阿木", "群主", "安静", now)
        await p.gate(e3)
        check(e3.stopped, "（对照）另一个群没关：照拦")
        check(API.sp.reads >= 2, "读的是 sp 里的 session_plugin_config", API.sp.reads)
        await p.terminate()
    finally:
        del API.sp
        fk._HOOK_CACHE.clear()


async def timed(p, e):
    t0 = time.monotonic()
    await p.on_message(e)
    return time.monotonic() - t0


async def section_j():
    print("\n[J 4.30：改状态的那句，这个会话还有一轮在跑 → 等上一轮收尾]")
    rt = fa.Runtime(busy_for=1.0)
    p = plugin(ctx=fa.FlowCtx(agent=fa.Agent({"astrbot": rt})), d="j")
    dt = await timed(p, ev(OWNER, "安静点"))
    check(0.8 <= dt <= 2.0 and rt.calls >= 2, f"上一轮 1 秒后收尾：带 ack 的那句等了 {dt:.1f} 秒才往下走", (dt, rt.calls))
    rt2 = fa.Runtime(busy_for=999)
    q = plugin(ctx=fa.FlowCtx(agent=fa.Agent({"main": rt2})), d="j2")
    clear_log()
    dt = await timed(q, ev(OWNER, "闭嘴"))
    check(2.8 <= dt <= 4.0, f"一直不收尾：最多等 {M.TURN_WAIT_SEC:g} 秒（等了 {dt:.1f} 秒）", dt)
    check(any("还没收尾" in s for s in LOG.said(("warning",))), "等不到：日志报一句", LOG.said(("warning",)))
    e = ev(WANG, "你好呀", group=GID2)
    dt = await timed(q, e)
    check(dt < 0.5 and not e.llm_calls, f"不带 ack 的消息（放行的）：不等（{dt:.2f} 秒）", dt)
    dt = await timed(q, ev(ORANGE, "别理我"))
    check(dt < 0.5, f"带 ack 但在入口被挡了（静音中群友「别理我」）：不等（{dt:.2f} 秒）", dt)
    r = plugin(d="j3")  # 4.29：没有 context.agent
    dt = await timed(r, ev(OWNER, "安静点"))
    check(dt < 0.5 and fk.steering_mode(r.context) != "any_sender", f"4.29（没有 context.agent）：不等（{dt:.2f} 秒）", dt)
    s = plugin(ctx=fa.FlowCtx(agent=fa.Agent(None)), d="j4")
    dt = await timed(s, ev(OWNER, "安静点"))
    check(dt < 0.5, "有 context.agent 但拿不到 _runtimes：当没有、不等", dt)
    for x in (p, q, r, s):
        await x.terminate()


async def section_k():
    print("\n[K 拦截计数接进插件]")
    real, shift = M.time.time, [0.0]
    M.time.time = lambda: real() + shift[0]
    try:
        p = plugin(d="k")
        now = M.time.time()
        p.store.put_mode(GK, "quiet", now + 3 * 86400, 2, OWNER, "阿木", "群主", "安静", now)
        key, d1 = p._log_key(GK), p._clock.day(now)
        e = ev(ORANGE, "今天吃什么", at_me=False)
        await p.on_message(e)
        check(e.llm_calls == [True] and e.get_extra(M.EXTRA_BLOCKED) == "安静" and p._counts.today(key, d1) == {},
              "安静中没找它的闲聊：入口照样挡默认链路，但不记「今天拦下」（AstrBot 本来就不叫模型，不算被拦）", p._counts.today(key, d1))
        p._gate(e)  # AstrBot 自带的主动回复 / 别的插件替这条 request_llm：要叫模型之前那一道拦下
        check(e.stopped and p._counts.today(key, d1) == {"安静": 1}, "真有别的路去叫模型、要叫模型之前那一道拦下 → 这才记一条",
              p._counts.today(key, d1))
        p._gate(e)
        check(p._counts.today(key, d1) == {"安静": 1}, "同一个事件再拦一次：只记一次", p._counts.today(key, d1))
        p.store.set_hush(GK2, WANG, now + 3600, "老王", "别理我", now)
        e2 = ev(WANG, "随便聊聊", at_me=False, group=GID2)
        await p.on_message(e2)
        p._gate(e2)
        check(p._counts.today(p._log_key(GK2), d1) == {"别接他": 1}, "按群分开记：另一个群的「别接他」（主动回复想接他的话，被拦下）")
        reply = p._cmd(ev(WANG, "/说了算", at_me=False), "")
        check("今天拦下：安静 1 条" in reply, "/说了算 本群那部分有一行「今天拦下：…」", reply)
        rec = p._counts.recent_of(key)[0]
        check(rec["who"] == f"「小*」({p.masker.uid(ORANGE)})" and rec["said"] == "今天吃什么" and rec["show"] == p.masker.gid(GID),
              "最近的那条：时间、原因、打码的人、打码的原话", rec)
        p._save(force=True)
        disk = json.loads((TMP / "k" / M.PLUGIN_NAME / "state.json").read_text(encoding="utf-8"))
        dc = list(strings(disk.get("counts"))) + list((disk.get("counts") or {}).get("by") or {})
        check(disk.get("counts", {}).get("by", {}).get(key, {}).get("n") == {"安静": 1} and disk["counts"]["day"] == d1,
              "落盘：state.json 的 counts 一节（强制写那一次一定带上）", disk.get("counts"))
        check(not [s for s in dc if re.search(r"\d{5,}", s) or GID in s or any(n in s for n in NAMES.values())],
              "存档里的计数（字和键）没有号码、名字、群号（群是 12 个字母的编号）", dc[:12])
        shift[0] = 86400
        d2 = p._clock.day(M.time.time())
        reply = p._cmd(ev(WANG, "/说了算", at_me=False), "")
        check(d2 != d1 and "今天拦下" not in reply, "第二天：清零（/说了算 里没有那一行了）", reply)
        e3 = ev(ORANGE, "明天吃什么", at_me=False)
        await p.on_message(e3)
        p._gate(e3)
        check(p._counts.today(key, d2) == {"安静": 1} and p._counts.today(key, d1) == {}, "第二天重新数", p._counts.dump()["by"])
        p._save(force=True)
        await p.terminate()
        p2 = plugin(d="k")
        check(p2._counts.today(key, d2) == {"安静": 1}, "重启以后还在（落盘）")
        snap = p2.snapshot()
        b = snap.get("blocked") or {}
        check(b.get("total") == {"安静": 1} and b.get("groups") and b["groups"][0]["show"] == p2.masker.gid(GID)
              and b.get("recent") and "g" not in b["recent"][0], "面板 state 带着今天的数（只给显示编号；画在 B8）", b)
        await p2.terminate()
    finally:
        M.time.time = real


async def section_k2():
    print("\n[K2 静音中群友 @ 它（本来会叫模型）：入口就记；计数攒在内存里，不是每拦一条就标脏存档]")
    q = plugin(d="k2")
    now = M.time.time()
    q.store.put_mode(GK, "mute", now + 3600, 2, OWNER, "阿木", "群主", "闭嘴", now)
    kq, day = q._log_key(GK), q._clock.day(now)
    q._save(force=True)
    check(not q._js.dirty, "（准备）存档刚写过：干净的")
    for i in range(5):
        x = ev(WANG, f"在吗{i}")
        await q.on_message(x)
    check(q._counts.today(kq, day) == {"静音": 5} and not q._js.dirty and q._counts.dirty,
          "静音中群友 @ 它 5 次：入口记 5 条（本来会叫模型），存档没被标脏（以前每拦一条就标脏：活跃的群每 3 秒重写一次 state.json）",
          (q._counts.today(kq, day), q._js.dirty))
    check(q._sync_counts() and q._js.dirty and q._js.data["counts"]["by"][kq]["n"] == {"静音": 5} and not q._counts.dirty,
          "到了 _tick_loop（20 秒）那一下：并进存档、标脏（跟着下一次写盘写）", q._js.data.get("counts", {}).get("by"))
    q._save(force=True)
    await q.on_message(ev(WANG, "在吗在吗"))
    check(not q._sync_counts() and not q._js.dirty and q._counts.dirty,
          f"{M.COUNTS_GAP:g} 秒之内又拦了一条：先攒着（不并、不标脏）", (q._js.dirty, q._counts.dirty))
    await q.on_message(ev(OWNER, "可以说话了"))  # 改了状态：本来就要写盘
    q._sync()
    check(q._js.data["counts"]["by"][kq]["n"] == {"静音": 6} and not q._counts.dirty,
          "别的东西要写盘时顺带并进去（不另外多写一次）", q._js.data["counts"]["by"].get(kq))
    await q.on_message(ev(WANG, "最后一条", at_me=False))
    await q.on_message(ev(ORANGE, "在吗"))
    check(q._counts.today(kq, day) == {"静音": 6}, "恢复以后：没找它的、@ 它的都不拦，不记", q._counts.today(kq, day))
    await q.terminate()
    q2 = plugin(d="k2")
    check(q2._counts.today(kq, day) == {"静音": 6}, "terminate 一定写：重启以后都在", q2._counts.today(kq, day))
    await q2.terminate()


async def section_l():
    print("\n[L 发完：报错那条不算「它刚回了谁」]")
    p = plugin(d="l")
    e = ev(WANG, "在吗")
    e.set_result(fa.Result(comp, "LLM 响应错误: 超时了", kind="GENERAL_RESULT"))
    await p.after_sent(e)
    check(not p._recent, "AstrBot 的报错发出去了：不记")
    e2 = ev(WANG, "在吗")
    e2.set_result(fa.Result(comp, "在的"))
    await p.after_sent(e2)
    check((GK, WANG) in p._recent, "正常的回复：记下它刚回了他")
    w = fa.WakeEv(comp, "background_task", "结果回来了", sender=ORANGE, copy_group=True)
    w.set_result(fa.Result(comp, "做完了"))
    await p.after_sent(w)
    check((GK, ORANGE) not in p._recent, "后台任务唤醒那一轮：不算回了他")
    await p.terminate()


async def section_m():
    print("\n[M 流式那一轮：日志记一行（每群每天一次，给体检用）]")
    p = plugin(ctx=fa.FlowCtx(provider_settings={"streaming_response": True}), d="m")
    clear_log()
    await p.on_llm_req(ev(WANG, "在吗"), fa.Req())
    check(sum("这一轮是流式输出" in s for s in LOG.said()) == 1, "开着流式：记一行", LOG.said())
    await p.on_llm_req(ev(WANG, "再来"), fa.Req())
    check(sum("这一轮是流式输出" in s for s in LOG.said()) == 1, "同一个群同一天：不再记")
    e = ev(WANG, "这一轮不流式")
    e.set_extra("enable_streaming", False)
    q = plugin(ctx=fa.FlowCtx(provider_settings={"streaming_response": True}), d="m2")
    await q.on_llm_req(e, fa.Req())
    r = plugin(d="m3")
    await r.on_llm_req(ev(WANG, "在吗"), fa.Req())
    check(sum("这一轮是流式输出" in s for s in LOG.said()) == 1, "这一轮被改成不流式、没开流式：不记")
    for x in (p, q, r):
        await x.terminate()


async def section_n():
    print("\n[N 别的插件已经挡了这条：状态照改、不替它叫醒]")
    p = plugin(d="n")
    e = ev(OWNER, "小鱼闭嘴十分钟", at_me=False)
    e.is_at_or_wake_command, e.call_llm = False, True  # 认 AI 之类在更高的优先级挡了
    await p.on_message(e)
    check(mode(p) == "mute" and e.is_at_or_wake_command is False, "群主叫名字「小鱼闭嘴十分钟」：静音照设，但不替它叫醒", e.is_at_or_wake_command)
    e2 = ev(OWNER, "小鱼恢复", at_me=False)
    e2.is_at_or_wake_command = False
    await p.on_message(e2)
    check(mode(p) is None and e2.is_at_or_wake_command is True, "（对照）没人挡：照旧叫醒它回这一句")
    await p.terminate()


async def section_p():
    print("\n[P 复查 11、12、14：入口优先级；4.30 上被挡的这条不被并进正在跑的那一轮；run_turn 唤醒事件的会话开关]")
    src = Path(M.__file__).read_text(encoding="utf-8")
    check(M.MSG_PRIORITY == sys.maxsize - 1
          and "@filter.event_message_type(filter.EventMessageType.ALL, priority=MSG_PRIORITY)\n    async def on_message(" in src,
          "消息入口在 sys.maxsize - 1：排在 AstrBot 自带「主动回复」（maxsize - 2）前面 —— 只重载本插件（WebUI 保存配置）以后也一样")
    rt = fa.Runtime(busy_for=999)
    p = plugin(ctx=fa.FlowCtx(agent=fa.Agent({"astrbot": rt})), d="p")
    now = M.time.time()
    p.store.put_mode(GK, "quiet", now + 3600, 2, OWNER, "阿木", "群主", "安静", now)
    e = ev(ORANGE, "今天吃什么", at_me=False)
    e.set_extra("provider_request", object())  # AstrBot 自带的主动回复替这条 yield 了 request_llm（走 provider_request 那条路）
    await p.on_message(e)
    check(e.get_extra(M.STOP_KEY) is True and e.llm_calls == [True] and not e.stopped,
          "4.30：安静中没 @ 的那条、主动回复要接 → 入口除了 should_call_llm(True)，再设 agent_stop_requested（不 stop_event）",
          (e.get_extra(M.STOP_KEY), e.llm_calls))
    captured = rt.active_turn(UMO) is not None and not e.get_extra(M.STOP_KEY)  # 4.30 follow_up.py:164 的判断
    check(not captured, "（照 4.30 follow_up.py:164）正在跑的那一轮还在（active_turn 不是 None），这条也不会被截走、并进去")
    p._gate(e)
    check(e.stopped, "这条照常走到等待钩子 → _gate 拦下（以前被并进那一轮，_gate 根本看不到）")
    ok = ev(ORANGE, "你好")
    await p.on_message(ok)
    check(not ok.get_extra(M.STOP_KEY), "放行的（@ 它）：不设")
    w = fa.WakeEv(comp, "cron", "提醒大家喝水")
    p.store.set_ban(GK, False, now + 600, "", now)
    await p.on_message(w)
    check(w.llm_calls == [True] and not w.get_extra(M.STOP_KEY),
          "定时任务唤醒（被禁言拦下）：不设（4.30 internal.py 对唤醒事件会因为 stop signal 直接 CancelledError；唤醒事件本来也不截）")
    p.store.lift_ban(GK, None, now)
    pe = fa.ProactiveMessageEvent(comp, WANG, "来聊天呀", at_me=False, group=GID, self_id=SELF)
    await p.on_message(pe)
    check(pe.get_extra(M.STOP_KEY) is True, "别的插件伪造的消息（不是唤醒事件，会被截）：也设")
    p.store.put_mode(GK, "mute", now + 3600, 2, OWNER, "阿木", "群主", "闭嘴", now)
    c = ev(WANG, "/某插件 问点事", at_me=False, cmd=True)
    await p.on_message(c)
    check(c.get_extra(M.STOP_KEY) is True and not c.llm_calls and not c.stopped,
          "静音中普通群友的指令：不设 call_llm（指令自己回的话不受影响），只设 agent_stop_requested（那个指令 yield request_llm 也照样到等待钩子再判）",
          (c.get_extra(M.STOP_KEY), c.llm_calls))
    c2 = ev(OWNER, "/某插件 问点事", at_me=False, cmd=True)
    await p.on_message(c2)
    check(not c2.get_extra(M.STOP_KEY) and not c2.llm_calls, "群主的指令（放行）：都不设")
    await p.terminate()
    q = plugin(d="p2")  # 4.29（没有 context.agent）
    q.store.put_mode(GK, "quiet", now + 3600, 2, OWNER, "阿木", "群主", "安静", now)
    e = ev(ORANGE, "今天吃什么", at_me=False)
    await q.on_message(e)
    check(e.llm_calls == [True] and not e.get_extra(M.STOP_KEY), "4.29.4：不设（它只看正在跑的那个事件上的这个键）")
    await q.terminate()

    print("  —— 4.30：别的插件 run_turn 造的唤醒事件，会话覆盖里关了本插件 → 等待钩子这一道不管")

    class OffCtx(fa.FlowCtx):
        def get_config(self, **k):
            d = super().get_config(**k)
            if k.get("umo") == UMO:
                d["disabled_plugins"] = [M.PLUGIN_NAME]
            return d

    r = plugin(ctx=OffCtx(agent=fa.Agent({"astrbot": fa.Runtime()})), d="p3")
    r.store.put_mode(GK, "quiet", now + 3600, 2, OWNER, "阿木", "群主", "安静", now)
    r.store.put_mode(GK2, "quiet", now + 3600, 2, OWNER, "阿木", "群主", "安静", now)
    pw = fa.WakeEv(comp, "plugin", "别的插件要它说一句", copy_group=True)
    await r.gate(pw)
    check(fk.event_origin(pw) == "plugin_wakeup" and not pw.stopped,
          "plugin_wakeup + 这个群在会话覆盖里关了本插件（disabled_plugins）→ 不拦（AstrBot 过了等待钩子才按会话过滤）")
    pw2 = fa.WakeEv(comp, "plugin", "别的插件要它说一句", group=GID2, copy_group=True)
    await r.gate(pw2)
    check(pw2.stopped, "（对照）别的群没关：照拦")
    e = ev(ORANGE, "今天吃什么", at_me=False)
    await r.gate(e)
    check(e.stopped, "（对照）流水线里的普通消息不看这一项（AstrBot 唤醒阶段已经按会话过滤过了）")
    await r.terminate()


def section_o():
    print("\n[O 这个文件跑下来的日志：没有号码和名字]")
    lines = [s for _, s in ALL + LOG.lines]
    bad = [s for s in lines if re.search(r"\d{5,}", s) or any(n in s for n in NAMES.values())]
    check(len(lines) > 30 and not bad, f"插件交出去的 {len(lines)} 行：没有 5 位以上的数字、没有群友名字", bad[:3])


async def main():
    section_a()
    section_b()
    await section_c()
    await section_d()
    await section_e()
    await section_f()
    await section_g()
    await section_h()
    await section_i()
    await section_j()
    await section_k()
    await section_k2()
    await section_l()
    await section_m()
    await section_n()
    await section_p()


try:
    asyncio.run(main())
finally:
    shutil.rmtree(TMP, ignore_errors=True)
section_o()

ok = sum(1 for c, _ in RES if c)
bad = [m for c, m in RES if not c]
print("\n" + "=" * 60 + f"\n  结果：{ok} 项过了" + (f"，{len(bad)} 项没过" if bad else "，全过"))
for m in bad:
    print("    -", m)
print("=" * 60)
sys.exit(1 if bad else 0)
