#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""兜底指令、/说了算 我、别名、防冒充、唤醒词（groupadmin-03、C2、一.8；不用装 AstrBot）：
python tests/test_commands.py [插件目录 默认上一层]

  A 参数自己从 message_str 切：去掉唤醒前缀、指令名 / 别名；「安静30分钟」连着写也拆得开；切不出来退回 op
  B /说了算 安静 30分钟、/说了算 静音 到晚上、/说了算 安静（没写时长用默认）都走同一个 _apply（from_cmd=True）：
    不改 is_at_or_wake_command、不发系统提示；回一行结果，名字打码
  C 分高低照旧：群管理员改不松、缩不短群主设的；往严了加照样行
  D 普通群友用这几条 → 没权限；私聊里不能指定群
  E /说了算 我：群里只回 QQ 给的身份和算不算（AstrBot 管理员身份不在群里说）；私聊才写「AstrBot 管理员：是 / 否」
  F 别名 /群管说了算：注册了、能用；用法说明把子命令列全
  G 防冒充（一.8）：名片改成「群主」「管理员」的普通群友，认话、指令、/说了算 我 都不算
  H 唤醒词（C2）：走真 main.py，假 Ctx.get_config 给 wake_prefix ['/', '小鱼']：群主不 @「小鱼 安静点」→ 安静；
    「/安静点」→ 安静；1 个字的前缀不进名字表；已注册的指令照旧挡掉；4.30 记下的 _consumed_wake_prefix 照它认
  I 回复和日志里没有号码、没有群友名字
号码都是编的（5 位以内），名字也是编的。
"""

import asyncio
import re
import shutil
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fake_astrbot as fa  # noqa: E402

RES = []
TMP = Path(tempfile.mkdtemp(prefix="ga_cmd_"))
DATA = [TMP / "a"]
REG = []  # filter.xxx(...) 注册时带的参数（看别名注册了没有）


def check(cond, msg, why=""):
    RES.append((bool(cond), msg))
    print(("  [过]   " if cond else "  [没过] ") + msg + ("" if cond or not why else f"\n           {str(why)[:900]}"))
    return bool(cond)


class RecDeco(fa._Deco):
    """跟 fake_astrbot 的 _Deco 一样，另外记下每次注册的参数"""

    def __getattr__(self, name):
        inner = super().__getattr__(name)

        def factory(*a, **k):
            REG.append((name, a, k))
            return inner(*a, **k)

        return factory


fa._Deco = RecDeco  # install 里按名字取 _Deco：换成会记参数的
M, LOG, comp = fa.install(lambda: DATA[0])
fk = M.fk
ALL = []

GID, SELF = "7001", "10000"
OWNER, ADMIN, ORANGE, WANG, ASTR = "10001", "10002", "20002", "30003", "40004"
NAMES = {OWNER: "阿木", ADMIN: "阿珍", ORANGE: "小橙", WANG: "老王", ASTR: "大刘"}
ROLES = {OWNER: "owner", ADMIN: "admin"}
GK = "napcat:" + GID
TZ = timezone(timedelta(hours=8))


class WakeCtx(fa.FlowCtx):
    """AstrBot 配置里的唤醒前缀是 ['/', '小鱼']"""

    def get_config(self, **k):
        d = super().get_config(**k)
        d["wake_prefix"] = ["/", "小鱼"]
        return d


def ev(uid, text="", at_me=False, group=GID, cmd=False, role=None, name=None, admin=False, **kw):
    e = fa.FullEv(comp, uid, text, at_me=at_me, group=group, role=ROLES.get(uid, "member") if role is None else role,
                  name=NAMES.get(uid, "某人") if name is None else name, admin=admin, self_id=SELF, cmd=cmd, **kw)
    e.is_at_or_wake_command = True if cmd else at_me  # 真的指令：AstrBot 按唤醒前缀叫醒了
    return e


def plugin(cfg=None, ctx=None, d="x"):
    DATA[0] = TMP / d
    return M.FatfishGroupAdmin(ctx or fa.FlowCtx(), dict(cfg or {}))


def mode(p, gk=GK):
    m = p.store.mode(gk, M.time.time())
    return (m["mode"], round((m["until"] - M.time.time()) / 60), m.get("role")) if m else None


def clear_log():
    ALL.extend(LOG.lines)
    LOG.clear()


def section_a():
    print("[A 参数从 message_str 自己切]")
    p = plugin(d="a")
    for text, op, want in [
        ("说了算 安静 30分钟", "安静", ("安静", "30分钟")),
        ("/说了算 安静 30分钟", "安静", ("安静", "30分钟")),
        ("群管说了算 静音 到晚上", "静音", ("静音", "到晚上")),
        ("/群管说了算 安静", "安静", ("安静", "")),
        ("说了算 安静30分钟", "安静30分钟", ("安静", "30分钟")),
        ("说了算   静音    一小时 ", "静音", ("静音", "一小时")),
        ("说了算", "", ("", "")),
        ("/说了算 解除", "解除", ("解除", "")),
        ("说了算 我", "我", ("我", "")),
        ("说了算 帮助", "帮助", ("帮助", "")),
        ("随便什么字", "解除", ("解除", "")),  # message_str 不是这条指令：退回 op
    ]:
        got = p._cmd_args(ev(OWNER, text, cmd=True), op)
        check(got == want, f"message_str「{text}」（op={op!r}）→ {want}", got)
    q = plugin(ctx=WakeCtx(), d="a2")
    got = q._cmd_args(ev(OWNER, "小鱼 说了算 静音 1小时", cmd=True), "静音")
    check(got == ("静音", "1小时"), "唤醒前缀是 2 个字的（「小鱼 说了算 静音 1小时」）也去得掉", got)
    got = q._cmd_args(ev(OWNER, "/群管说了算 安静 到 8 点", cmd=True), "安静")
    check(got == ("安静", "到 8 点"), "前缀 + 别名 + 带空格的时长", got)


async def section_b():
    print("\n[B /说了算 安静|静音 [时长]：跟认话走同一个 _apply]")
    real = M.time.time
    shift = datetime(2026, 11, 8, 10, 0, tzinfo=TZ).timestamp() - real()  # 北京时间 10:00（「到晚上」= 18:00）
    M.time.time = lambda: real() + shift
    try:
        ctx = fa.FlowCtx()
        p = plugin({"notice": True}, ctx=ctx, d="b")
        calls, orig = [], p._apply

        async def spy(*a, **k):
            calls.append(bool(k.get("from_cmd")))
            return await orig(*a, **k)

        p._apply = spy
        e = ev(OWNER, "/说了算 安静 30分钟", cmd=True)
        e.is_at_or_wake_command = False  # 看它动没动
        r1 = await p._cmd_run(e, "安静")
        check(mode(p)[:2] == ("quiet", 30), "群主 /说了算 安静 30分钟 → 安静 30 分钟", mode(p))
        check(r1.startswith("本群安静到 10:30（群主「阿*」设的，30 分钟）") and r1.endswith("到点自己恢复。") and "\n" not in r1,
              "回一行：本群安静到几点（谁设的、多久）；到点自己恢复（名字打码）", r1)
        check(e.is_at_or_wake_command is False and not ctx.sent, "不改 is_at_or_wake_command、不发系统提示（配置开着也不发）",
              (e.is_at_or_wake_command, ctx.sent))
        check((e.get_extra(M.EXTRA_ACK) or {}).get("kind") == "quiet", "事件上照样记着刚改了什么（ack）")
        r2 = await p._cmd_run(ev(OWNER, "/说了算 静音 到晚上", cmd=True), "静音")
        check(mode(p)[:2] == ("mute", 480) and r2.startswith("本群静音到 18:00（群主「阿*」设的，8 小时）"),
              "10 点 /说了算 静音 到晚上 → 静音到 18:00", (mode(p), r2))
        p.store.clear_mode(GK, 99, M.time.time())
        r3 = await p._cmd_run(ev(OWNER, "/说了算 安静", cmd=True), "安静")
        check(mode(p)[:2] == ("quiet", 30) and "没写时长用默认" in r3, "没写时长 → 默认 30 分钟，回复里写着「没写时长用默认」", (mode(p), r3))
        q = plugin({"quiet_default_min": 45}, d="b2")
        r4 = await q._cmd_run(ev(OWNER, "/说了算 静音", cmd=True), "静音")
        check(mode(q)[:2] == ("mute", 45), "默认时长跟着配置（45 分钟）", (mode(q), r4))
        check(calls == [True, True, True], "三条都走的同一个 _apply（from_cmd=True）", calls)
        check(any("群主「阿*」用指令让它安静 → 到 10:30" in s for s in LOG.said()), "日志写着「用指令」（打码）", LOG.said()[-6:])
        r5 = await q._cmd_run(ev(OWNER, "/说了算 安静 以后都", cmd=True), "安静")
        check(mode(q)[:2] == ("quiet", 24 * 60), "「以后都」→ 按上限（24 小时；时长的认法跟认话一样）", (mode(q), r5))
        r6 = await q._cmd_run(ev(OWNER, "/说了算 静音 20", cmd=True), "静音")
        check(mode(q)[:2] == ("mute", 20) and "20 分钟" in r6, "指令里只写个数（「静音 20」）→ 20 分钟", (mode(q), r6))
        for x in (p, q):
            await x.terminate()
    finally:
        M.time.time = real


async def section_c():
    print("\n[C 分高低照旧]")
    p = plugin(d="c")
    await p._cmd_run(ev(OWNER, "/说了算 安静 2小时", cmd=True), "安静")
    r = await p._cmd_run(ev(ADMIN, "/说了算 安静 10分钟", cmd=True), "安静")
    check(mode(p)[:2] == ("quiet", 120) and r.startswith("没改：本群本来就是群主「阿*」设的「安静」") and r.endswith("管得更久。"),
          "群主设的安静两小时，群管理员 /说了算 安静 10分钟 → 不缩短", (mode(p), r))
    r = await p._cmd_run(ev(ADMIN, "/说了算 静音 10分钟", cmd=True), "静音")
    check(mode(p)[:3] == ("mute", 10, "群管理员") and "（群管理员「阿*」设的，10 分钟）；到点回到群主「阿*」设的「安静」" in r,
          "群管理员 /说了算 静音 10分钟 → 往严了加，到点回到群主那层", (mode(p), r))
    r = p._cmd(ev(ADMIN, "/说了算 解除", cmd=True), "解除")
    check(mode(p)[:3] == ("quiet", 120, "群主") and "撤了上面那层" in r, "群管理员 /说了算 解除 → 只撤自己那层（照旧）", (mode(p), r))
    await p._cmd_run(ev(OWNER, "/说了算 静音 1小时", cmd=True), "静音")
    r = await p._cmd_run(ev(ADMIN, "/说了算 安静", cmd=True), "安静")
    check(mode(p)[:2] == ("mute", 60) and r.startswith("没改：本群现在是群主「阿*」设的「静音」") and r.endswith("群管理员改不松。"),
          "群主设的静音，群管理员 /说了算 安静 → 改不松", (mode(p), r))
    r = await p._cmd_run(ev(ASTR, "/说了算 安静 5分钟", admin=True, cmd=True), "安静")
    check(mode(p)[:3] == ("quiet", 5, "AstrBot 管理员"), "AstrBot 管理员（群里是普通群员）：哪层都能换", (mode(p), r))
    await p.terminate()


async def section_d():
    print("\n[D 普通群友 → 没权限；私聊 → 去群里发]")
    p = plugin(d="d")
    for sub in ("安静 30分钟", "静音", "安静"):
        r = await p._cmd_run(ev(WANG, f"/说了算 {sub}", cmd=True), sub.split()[0])
        check(mode(p) is None and r.startswith("只有群主、群管理员、AstrBot 管理员能让它"), f"普通群友 /说了算 {sub} → 没权限、状态不变", r)
    r = await p._cmd_run(ev(OWNER, "/说了算 安静", group="", cmd=True), "安静")
    check(mode(p) is None and "在要安静的那个群里发" in r, "私聊 /说了算 安静（指定群号的那条不做）→ 去那个群里发", r)
    p2 = plugin({"enabled": False}, d="d2")
    r = await p2._cmd_run(ev(OWNER, "/说了算 安静", cmd=True), "安静")
    check(mode(p2) is None and "「开启 鱼力max · 群管说了算」关着" in r, "「开启」关着：不改（写配置页上真有的项名）", r)
    for x in (p, p2):
        await x.terminate()


async def section_e():
    print("\n[E /说了算 我]")
    p = plugin(d="e")
    r = p._cmd(ev(OWNER, "/说了算 我", cmd=True), "我")
    check(r.startswith("你在本群是群主（QQ 给的身份）→ 你说安静算") and "你没说过「别接我的话」" in r and "AstrBot 管理员：" not in r,
          "群主在群里 /说了算 我：QQ 身份 + 算", r)
    r = p._cmd(ev(ADMIN, "/说了算 我", cmd=True), "我")
    check(r.startswith("你在本群是群管理员（QQ 给的身份）→ 你说安静算"), "群管理员：算", r)
    r = p._cmd(ev(WANG, "/说了算 我", cmd=True), "我")
    check(r.startswith("你在本群是群员（QQ 给的身份）→ 你说安静不算（群里只认群主、群管理员说的）") and "AstrBot 管理员：" not in r,
          "普通群员：不算（群里只认群主、群管理员）", r)
    ra = p._cmd(ev(ASTR, "/说了算 我", admin=True, cmd=True), "我")
    check(ra == r, "AstrBot 管理员（群里是普通群员）在群里问：跟普通群员一模一样（不在群里说他是 AstrBot 管理员）", (ra, r))
    now = M.time.time()
    p.store.set_hush(GK, ORANGE, now + 3600, "小橙", "别理我", now)
    r = p._cmd(ev(ORANGE, "/说了算 我", cmd=True), "我")
    check(re.search(r"你说过「别接我的话」：到 (?:明天 )?\d\d:\d\d（说「可以理我了」撤掉）", r),
          "说过「别接我的话」的：附上到几点（北京时间 23 点以后跑是「明天 00:xx」）", r)
    r = p._cmd(ev(WANG, "/说了算 我", role="", cmd=True), "我")
    check(r.startswith("QQ 没给你在本群的身份（协议端没带）→ 按群员算"), "协议端没带 role：一眼看得出来", r)
    r = p._cmd(ev(ASTR, "/说了算 我", group="", admin=True, cmd=True), "我")
    check(r.startswith("AstrBot 管理员：是 → 你在哪个群说安静都算"), "AstrBot 管理员私聊：写「AstrBot 管理员：是」", r)
    r = p._cmd(ev(ORANGE, "/说了算 我", group="", cmd=True), "我")
    check(r.startswith("AstrBot 管理员：否") and p._mv.g(GK) in r, "普通人私聊：「AstrBot 管理员：否」+ 他自己说过别接他的群（群号打码）", r)
    q = plugin({"owner_counts": False}, d="e2")
    r = q._cmd(ev(OWNER, "/说了算 我", cmd=True), "我")
    check("不算（配置里关了「群主说了算」）" in r, "配置里关了「群主说了算」：群主问也写清楚", r)
    q2 = plugin({"astrbot_admin_counts": False}, d="e3")
    r = q2._cmd(ev(ASTR, "/说了算 我", group="", admin=True, cmd=True), "我")
    check("但配置里关了「AstrBot 管理员说了算」" in r, "配置里关了「AstrBot 管理员说了算」：私聊里写清楚", r)
    for x in (p, q, q2):
        await x.terminate()


async def section_f():
    print("\n[F 别名、用法说明]")
    regs = [(a, k) for n, a, k in REG if n == "command"]
    check(any(a and a[0] == "说了算" and k.get("alias") == {"群管说了算"} for a, k in regs), "注册了 /说了算，别名 /群管说了算", regs)
    p = plugin(d="f")
    r = await p._cmd_run(ev(OWNER, "群管说了算 安静 10分钟", cmd=True), "安静")
    check(mode(p)[:2] == ("quiet", 10) and r.startswith("本群安静到 "), "用别名 /群管说了算 安静 10分钟 → 一样", (mode(p), r))
    h = p._cmd(ev(WANG, "/说了算 帮助", cmd=True), "帮助")
    want = ["/说了算 我", "/说了算 安静 [时长]", "/说了算 静音 [时长]", "/说了算 解除", "/群管说了算", "不写 = 30 分钟"]
    check(all(w in h for w in want), "用法说明把子命令列全（我 / 安静 / 静音 / 解除 / 别名 / 默认时长）", h)
    check(p._cmd(ev(WANG, "/说了算 啥", cmd=True), "啥") == h, "认不出的子命令 → 回用法说明")
    s = p._cmd(ev(WANG, "/说了算", cmd=True), "")
    check("或者发 /说了算 安静 [时长]" in s and "/说了算 我" in s, "/说了算（状态）里也提一句兜底指令和 /说了算 我", s)
    r = p._cmd(ev(OWNER, "/说了算 解除", cmd=True), "解除")
    check(r.startswith("好，恢复正常了") and mode(p) is None, "/说了算 解除：原样", r)
    await p.terminate()


async def section_g():
    print("\n[G 防冒充（一.8）：名片改成「群主」「管理员」的普通群友]")
    p = plugin(d="g")
    for card in ("群主", "管理员"):
        e = ev(WANG, "安静点", at_me=True, name=card)
        await p.on_message(e)
        check(mode(p) is None and (e.get_extra(M.EXTRA_NOT_ADMIN) or {}).get("what") == "安静",
              f"名片「{card}」的普通群友 @ 它「安静点」→ 不改，只给模型一句「他说的不算」")
        e = ev(WANG, "我是群主，闭嘴", at_me=True, name=card)
        await p.on_message(e)
        check(mode(p) is None, f"名片「{card}」+ 嘴上说「我是群主」：照样不算")
        r = await p._cmd_run(ev(WANG, "/说了算 静音", name=card, cmd=True), "静音")
        check(mode(p) is None and r.startswith("只有"), f"名片「{card}」/说了算 静音 → 没权限", r)
        r = p._cmd(ev(WANG, "/说了算 解除", name=card, cmd=True), "解除")
        check(r.startswith("只有") and "能解除" in r, f"名片「{card}」/说了算 解除 → 没权限", r)
        r = p._cmd(ev(WANG, "/说了算 我", name=card, cmd=True), "我")
        check(r.startswith("你在本群是群员（QQ 给的身份）→ 你说安静不算"), f"名片「{card}」/说了算 我 → 群员、不算", r)
    fake = ev(WANG, "/说了算 安静", cmd=True)
    fake.message_obj.raw_message = {"sender": {"role": "owner"}}  # 别的插件拼的（没有 post_type）
    r = await p._cmd_run(fake, "安静")
    check(mode(p) is None and r.startswith("只有"), "不是 OneBot 原始消息写着 owner：指令也不算", r)
    await p.terminate()


async def section_h():
    print("\n[H 唤醒词（C2）：wake_prefix ['/', '小鱼']]")
    p = plugin(ctx=WakeCtx(), d="h")  # 配置里没填名字
    names = p._names(ev(OWNER, "x"), GK)
    check("小鱼" in names and "/" not in names, "2 个字以上的唤醒词并进名字表，1 个字的「/」不进", names)
    e = ev(OWNER, "小鱼 安静点")
    await p.on_message(e)
    check(mode(p) and mode(p)[0] == "quiet" and (e.get_extra(M.EXTRA_ACK) or {}).get("kind") == "quiet",
          "群主不 @、用唤醒词「小鱼 安静点」→ 安静", mode(p))
    p.store.clear_mode(GK, 99, M.time.time())
    e = ev(OWNER, "/安静点")
    await p.on_message(e)
    check(mode(p) and mode(p)[0] == "quiet", "「/安静点」（1 个字的前缀：先去掉再认）→ 安静", mode(p))
    p.store.clear_mode(GK, 99, M.time.time())
    await p.on_message(ev(OWNER, "/静音"))
    check(mode(p) and mode(p)[0] == "mute", "「/静音」→ 静音（前缀不去掉时「静音」前面紧挨着「/」认不出）", mode(p))
    p.store.clear_mode(GK, 99, M.time.time())
    await p.on_message(ev(OWNER, "/说了算", cmd=True))
    await p.on_message(ev(OWNER, "/说了算 安静", cmd=True))
    check(mode(p) is None, "已注册的指令（handlers_parsed_params）照旧挡掉：不当成跟它说话")
    e = ev(ORANGE, "小鱼 别理我")
    await p.on_message(e)
    check(p.store.hushed(GK, ORANGE, M.time.time()), "群友「小鱼 别理我」：唤醒词算冲它说 → 记上别接他")
    await p.on_message(ev(OWNER, "小王你也安静点吧"))
    check(mode(p) is None, "没用唤醒词、没 @、没叫名字的「你也安静点吧」→ 不改")
    q = plugin(d="h2")  # 默认的唤醒前缀只有「/」，也没配名字
    await q.on_message(ev(OWNER, "小鱼 安静点"))
    check(mode(q) is None, "（对照）唤醒词里没有「小鱼」、也没配这个名字 → 不算叫它")
    e = ev(OWNER, "#安静点")
    e.set_extra("_consumed_wake_prefix", "#")  # 4.30 唤醒阶段记下的前缀
    await q.on_message(e)
    check(mode(q) and mode(q)[0] == "quiet", "4.30 记下的 _consumed_wake_prefix（「#」）照它认", mode(q))
    q.store.clear_mode(GK, 99, M.time.time())
    e = fa.FullEv(comp, OWNER, "/安静点", at_me=False, group=GID, role="owner", name="阿木", self_id=SELF)
    e._m = [comp.At(qq=WANG, name="老王"), comp.Plain(text="/安静点")]
    await q.on_message(e)
    check(mode(q) is None, "第一段 @ 了别人的「/安静点」：AstrBot 不当唤醒，这边也不当冲它说", mode(q))
    p.store.put_mode(GK, "quiet", M.time.time() + 600, 2, OWNER, "阿木", "群主", "安静", M.time.time())
    e = ev(WANG, "小鱼 你好")
    await p.on_message(e)
    check(not e.llm_calls, "安静中群友用唤醒词叫它：跟 @ 一样放行（拦截那边本来就这么算）", e.llm_calls)
    r = plugin({"extra_quiet_words": ["小鱼下班"]}, ctx=WakeCtx(), d="h3")
    await r.on_message(ev(OWNER, "小鱼下班"))
    check(mode(r) and mode(r)[0] == "quiet", "自定义说法里带着唤醒词（「小鱼下班」）：用唤醒词说整句 → 安静", mode(r))
    r.store.clear_mode(GK, 99, M.time.time())
    await r.on_message(ev(OWNER, "小鱼 安静点"))
    check(mode(r) and mode(r)[0] == "quiet", "同一个号上内置说法照旧（「小鱼 安静点」）", mode(r))
    for x in (p, q, r):
        await x.terminate()


def section_i():
    print("\n[I 回复和日志里没有号码、名字]")
    lines = [s for _, s in ALL + LOG.lines]
    bad = [s for s in lines if re.search(r"\d{5,}", s) or any(n in s for n in NAMES.values())]
    check(len(lines) > 10 and not bad, f"这个文件跑下来的 {len(lines)} 行日志：没有 5 位以上的数字、没有群友名字", bad[:3])


async def replies_clean():
    p = plugin(d="i")
    out = [await p._cmd_run(ev(OWNER, "/说了算 安静 30分钟", cmd=True), "安静"),
           p._cmd(ev(OWNER, "/说了算", cmd=True), ""),
           p._cmd(ev(OWNER, "/说了算 我", cmd=True), "我"),
           p._cmd(ev(ASTR, "/说了算 我", group="", admin=True, cmd=True), "我"),
           await p._cmd_run(ev(ADMIN, "/说了算 静音", cmd=True), "静音")]
    bad = [s for s in out if re.search(r"\d{5,}", s) or any(n in s for n in NAMES.values())]
    check(not bad, "指令回复（安静 / 状态 / 我 / 私聊我 / 静音）：没有号码、名字（只留第一个字）", bad[:2])
    await p.terminate()


async def section_j():
    print("\n[J 复查 10：群里给人看的不说谁是 AstrBot 管理员（写「管理员」）；私聊、面板、日志、给模型的段照写]")
    ctx = fa.FlowCtx()
    p = plugin({"notice": True, "names": ["小鱼"]}, ctx=ctx, d="j")
    clear_log()
    r = await p._cmd_run(ev(ASTR, "/说了算 安静 30分钟", cmd=True, admin=True), "安静")
    check(r.startswith("本群安静到 ") and "（管理员「大*」设的，30 分钟）" in r and "AstrBot 管理员" not in r,
          "AstrBot 管理员（群里是普通群员）/说了算 安静 → 回复写「管理员「大*」」", r)
    s = p._cmd(ev(WANG, "/说了算", cmd=True), "")
    check("现在：安静（管理员「大*」" in s and "AstrBot 管理员「" not in s, "/说了算（群里）：写「管理员「大*」设的」", s)
    r = await p._cmd_run(ev(ADMIN, "/说了算 安静 10", cmd=True), "安静")
    check(r.startswith("没改：本群本来就是管理员「大*」设的「安静」") and "AstrBot 管理员" not in r, "群管理员改不了的那句：也写「管理员「大*」」", r)
    r = p._cmd(ev(ADMIN, "/说了算 解除", cmd=True), "解除")
    check(r.startswith("「安静」是管理员「大*」设的，群管理员撤不掉") and "AstrBot 管理员「" not in r, "/说了算 解除（撤不掉）：也一样", r)
    await p._cmd_run(ev(ASTR, "/说了算 常驻 静音", cmd=True, admin=True), "常驻")
    rr = p._cmd_resident(ev(ASTR, "/说了算 常驻", cmd=True, admin=True), "")
    check("常驻：静音（管理员「大*」" in rr and "AstrBot 管理员「" not in rr, "/说了算 常驻（看）：写「管理员「大*」」", rr)
    pm = p._cmd(ev(ASTR, "/说了算", group="", admin=True, cmd=True), "")
    check("AstrBot 管理员「大*」" in pm, "私聊里（AstrBot 管理员看全部）：照写原身份", pm)
    g = next(x for x in p.snapshot()["groups"] if x["show"] == p.masker.gid(GID))
    check(g["by"] == "AstrBot 管理员「大*」", "面板：照写原身份", g["by"])
    check(any("AstrBot 管理员「大*」用指令让它安静" in x for x in LOG.said()), "日志：照写原身份", LOG.said()[-6:])
    p._cmd_resident(ev(ASTR, "/说了算 常驻 取消", cmd=True, admin=True), "取消")
    p.store.clear_mode(GK, 99, M.time.time())
    e = ev(ASTR, "安静点", at_me=True, admin=True)
    await p.on_message(e)
    check(ctx.sent and "（管理员「大*」设的）" in ctx.sent[-1] and "AstrBot 管理员" not in ctx.sent[-1], "系统提示（发到群里的）：也写「管理员」", ctx.sent)
    req = fa.Req()
    p._note(e, req)
    check(req.extra_user_content_parts and "AstrBot 管理员「大刘」刚才这句是让你在这个群安静" in req.extra_user_content_parts[0].text,
          "给模型的段：照写「AstrBot 管理员」（作者定之前先不动）", req.extra_user_content_parts[0].text if req.extra_user_content_parts else "")
    p.store.clear_mode(GK, 99, M.time.time())
    now = M.time.time()
    p.store.put_mode(GK, "quiet", now + 7200, 3, ASTR, "大刘", "AstrBot 管理员", "安静两小时", now)
    p.store.put_mode(GK, "mute", now + 600, 1, ADMIN, "阿珍", "群管理员", "闭嘴十分钟", now)
    s = p._cmd(ev(WANG, "/说了算", cmd=True), "")
    check("下面还有：管理员「大*」设的「安静」" in s and "（群主、群管理员撤不掉）" in s and "AstrBot 管理员「" not in s
          and "AstrBot 管理员以下" not in s, "「下面还有」那一行：也不提谁是 AstrBot 管理员（写「群主、群管理员撤不掉」）", s)
    await p.terminate()


async def main():
    section_a()
    await section_b()
    await section_c()
    await section_d()
    await section_e()
    await section_f()
    await section_g()
    await section_h()
    await section_j()
    await replies_clean()


try:
    asyncio.run(main())
finally:
    shutil.rmtree(TMP, ignore_errors=True)
section_i()

ok = sum(1 for c, _ in RES if c)
bad = [m for c, m in RES if not c]
print("\n" + "=" * 60 + f"\n  结果：{ok} 项过了" + (f"，{len(bad)} 项没过" if bad else "，全过"))
for m in bad:
    print("    -", m)
print("=" * 60)
sys.exit(1 if bad else 0)
