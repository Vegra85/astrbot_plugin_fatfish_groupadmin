#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""贴表情回执（groupadmin-05；不用装 AstrBot）：python tests/test_reactions.py [插件目录 默认上一层]

  A 认话那一路真改了状态的每种情况各贴一次：set / stack / restore / partial / self_off / self_on / 常驻档上面撤临时层 /
    别理 / 又理 —— 调的是 set_msg_emoji_like，message_id 是这一条、emoji_id 是配置里的（默认 124）
  B 不贴：没改成（denied / kept / not_admin / 只剩常驻档 / 保护的人）、被禁言的群、指令那一路（/说了算 安静、/说了算 常驻）、
    配置关着、不是 QQ 的平台、拿不到消息 id；配置写坏了按默认编号
  C 限频：群友来回切「别接我的话 / 可以理我了」每人 10 分钟一次；静音中被 @ 默认不贴，开了以后每人每段静音最多一次
    （群管 @ 它、没 @ 的、被群管别理的人都不贴；新的一段静音又能贴一次）；静音中群友说「别理我」改状态的那个（124）不贴
  D 贴不上（协议端不支持、抛错）只记 debug、状态照改；同一个号连着 3 次贴不上先停 30 分钟
  E notice 开着：不 @ 的「别接我的话」（叫名字、它刚回过他）系统提示在正常群能发；安静 / 静音 / 禁言的群不发（main.py 那条防刷屏照旧）；
    他之前就说过的不算「这一条刚设的」；表情跟系统提示同一个判断（安静的群里不 @ 说的也不贴）
  F 复查 3、7：群友那两句的表情 / 系统提示跟「这一条本身让不让它开口」走 —— 平时照贴照发；静音中不贴不发；
    群管让它别理的人自己说「别理我 / 可以理我了」不贴不发（被针对的人不收任何提示）；群管改状态的照贴
号码都是编的（5 位以内），名字也是编的。
"""

import asyncio
import re
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fake_astrbot as fa  # noqa: E402

RES = []
TMP = Path(tempfile.mkdtemp(prefix="ga_react_"))
DATA = [TMP / "a"]


def check(cond, msg, why=""):
    RES.append((bool(cond), msg))
    print(("  [过]   " if cond else "  [没过] ") + msg + ("" if cond or not why else f"\n           {str(why)[:900]}"))
    return bool(cond)


M, LOG, comp = fa.install(lambda: DATA[0])
fk = M.fk
GID, GID2, SELF = "7001", "7002", "10000"
OWNER, ADMIN, ORANGE, WANG, LI, ASTR, RED = "10001", "10002", "20002", "30003", "50005", "40004", "60006"
NAMES = {OWNER: "阿木", ADMIN: "阿珍", ORANGE: "小橙", WANG: "老王", LI: "小李", ASTR: "大刘", RED: "小红"}
ROLES = {OWNER: "owner", ADMIN: "admin"}
GK, GK2 = "napcat:" + GID, "napcat:" + GID2
MID = [100]
SHIFT = [0.0]
REAL_TIME = M.time.time


class Bot:
    """假的 NapCat：记下每次 call_action；fail=True 时贴表情抛错（协议端不支持）；get_group_member_info 回 QQ 身份"""

    def __init__(self, fail=False):
        self.calls, self.fail = [], fail

    async def call_action(self, action, **kw):
        self.calls.append((action, dict(kw)))
        if action == "set_msg_emoji_like" and self.fail:
            raise RuntimeError("ActionFailed retcode=1404")
        if action == "get_group_member_info":
            return {"role": ROLES.get(str(kw.get("user_id")), "member"), "card": NAMES.get(str(kw.get("user_id")), "")}
        return {}

    def likes(self):
        return [kw for a, kw in self.calls if a == "set_msg_emoji_like"]


def ev(uid, text="", at_me=True, bot=None, platform="aiocqhttp", ats=(), group=GID, cmd=False, msg=None, mid=None):
    MID[0] += 1
    e = fa.FullEv(comp, uid, text, at_me=at_me, group=group, role=ROLES.get(uid, "member"), name=NAMES.get(uid, "某人"),
                  self_id=SELF, platform=platform, cmd=cmd)
    e.message_obj.message_id = str(MID[0]) if mid is None else mid
    parts = ([comp.At(qq=SELF)] if at_me else []) + ([comp.Plain(text=text)] if text else [])
    for q in ats:
        parts.append(comp.At(qq=q, name=NAMES.get(q, "")))
    e._m = parts
    if msg is not None:
        e.message_str = e.message_obj.message_str = msg
    if cmd:
        e.is_at_or_wake_command = True
    e.bot = bot
    return e


def plugin(cfg=None, ctx=None, d="x"):
    DATA[0] = TMP / d
    return M.FatfishGroupAdmin(ctx or fa.FlowCtx(admins=[ASTR]), dict({"names": ["小鱼"]}, **(cfg or {})))


async def settle():
    for _ in range(3):
        await asyncio.sleep(0.02)


async def say(p, e):
    await p.on_message(e)
    await settle()
    return e


def mode(p, gk=GK):
    m = p.store.mode(gk, M.time.time())
    return m["mode"] if m else None


def liked(bot, e):
    """这一条被贴了哪些表情 → [emoji_id]"""
    mid = e.message_obj.message_id
    want = int(mid) if str(mid).isdigit() else mid
    return [kw.get("emoji_id") for kw in bot.likes() if kw.get("message_id") == want]


async def section_a():
    print("[A 真改了状态：每种情况各贴一次]")
    p, bot = plugin(d="a"), Bot()
    e = await say(p, ev(OWNER, "安静点", bot=bot))
    kw = bot.likes()[-1] if bot.likes() else {}
    check(mode(p) == "quiet" and len(bot.likes()) == 1 and kw.get("message_id") == int(e.message_obj.message_id)
          and kw.get("emoji_id") == "124" and kw.get("set") is True,
          "set：群主 @ 它「安静点」→ 安静，在这一条上贴了一次 set_msg_emoji_like（message_id 是这条、emoji_id 默认 124）", bot.calls)
    check("self_id" not in kw, "只连着一个号：不带 self_id（fishkit.call_onebot 的约定）", kw)
    e = await say(p, ev(ADMIN, "闭嘴", bot=bot))
    check(mode(p) == "mute" and (e.get_extra(M.EXTRA_ACK) or {}).get("kind") == "mute" and liked(bot, e) == ["124"],
          "stack：群主设了安静，群管理员「闭嘴」→ 往严了加了一层静音 → 贴", bot.likes())
    e = await say(p, ev(ADMIN, "可以说话了", bot=bot))
    check(mode(p) == "quiet" and (e.get_extra(M.EXTRA_ACK) or {}).get("kind") == "partial" and liked(bot, e) == ["124"],
          "partial：群管理员撤自己加的那层 → 回到群主的安静 → 贴", bot.likes())
    n0 = len(bot.likes())
    e = await say(p, ev(ADMIN, "可以说话了", bot=bot))
    check((e.get_extra(M.EXTRA_ACK) or {}).get("kind") == "denied" and len(bot.likes()) == n0, "denied：群管理员撤不掉群主那层 → 不贴")
    e = await say(p, ev(ADMIN, "安静十分钟", bot=bot))
    check((e.get_extra(M.EXTRA_ACK) or {}).get("kind") == "kept" and len(bot.likes()) == n0, "kept：群主那层本来就管得更久 → 不贴")
    e = await say(p, ev(WANG, "安静点", bot=bot))
    check(e.get_extra(M.EXTRA_NOT_ADMIN) and len(bot.likes()) == n0, "not_admin：普通群友让它安静 → 不算、不贴")
    e = await say(p, ev(OWNER, "可以说话了", bot=bot))
    check(mode(p) is None and (e.get_extra(M.EXTRA_ACK) or {}).get("kind") == "restore" and liked(bot, e) == ["124"],
          "restore：群主「可以说话了」→ 恢复 → 贴", bot.likes())
    e = await say(p, ev(ORANGE, "别理我", bot=bot))
    check(p.store.hushed(GK, ORANGE) and liked(bot, e) == ["124"], "self_off：群友 @ 它「别理我」→ 贴（他知道生效了）", bot.likes())
    e = await say(p, ev(LI, "小鱼 别接我的话", at_me=False, bot=bot))
    check(p.store.hushed(GK, LI) and liked(bot, e) == ["124"], "self_off（不 @、叫名字）：以前完全没回执 → 现在贴一个", bot.likes())
    now = M.time.time()
    p.store.set_hush(GK, WANG, now + 3600, "老王", "别理我", now - 3600)
    e = await say(p, ev(WANG, "可以理我了", bot=bot))
    check(not p.store.hushed(GK, WANG) and liked(bot, e) == ["124"], "self_on：「可以理我了」→ 撤了 → 贴", bot.likes())
    e = await say(p, ev(WANG, "可以理我了", bot=bot))
    check(not e.get_extra(M.EXTRA_ACK) and liked(bot, e) == [], "本来就没说过别接他（状态没变）→ 不贴")

    print("  —— 常驻档")
    n0 = len(bot.likes())
    r = await p._cmd_run(ev(OWNER, cmd=True, at_me=False, msg="/说了算 常驻 安静", bot=bot), "常驻")
    check(p.store.resident(GK) and "常驻「安静」" in r and len(bot.likes()) == n0, "/说了算 常驻 安静：设上了，指令自己回一行 → 不贴", r)
    e = await say(p, ev(OWNER, "安静一小时", bot=bot))
    check(liked(bot, e) == ["124"], "常驻档上面再加一层临时的安静 → 贴")
    e = await say(p, ev(OWNER, "可以说话了", bot=bot))
    a = e.get_extra(M.EXTRA_ACK) or {}
    check(a.get("kind") == "partial" and (a.get("base") or {}).get("resident") and liked(bot, e) == ["124"],
          "常驻：「可以说话了」撤了临时层、回到常驻档（partial）→ 贴", a)
    e = await say(p, ev(OWNER, "可以说话了", bot=bot))
    check((e.get_extra(M.EXTRA_ACK) or {}).get("kind") == "resident" and liked(bot, e) == [],
          "只剩常驻档：「可以说话了」撤不掉（状态没变）→ 不贴")
    p._cmd_resident(ev(OWNER, cmd=True, at_me=False, msg="/说了算 常驻 取消", bot=bot), "取消")

    print("  —— 群管让它别理 / 又理某人")
    e = await say(p, ev(OWNER, "别理他 ", ats=[WANG], bot=bot))
    a = e.get_extra(M.EXTRA_ACK) or {}
    check(a.get("kind") == "hush_other" and a.get("how") == "set" and liked(bot, e) == ["124"], "别理：群主「别理他 @老王」设上了 → 贴", a)
    e = await say(p, ev(OWNER, "可以理他了 ", ats=[WANG], bot=bot))
    a = e.get_extra(M.EXTRA_ACK) or {}
    check(a.get("kind") == "unhush_other" and a.get("how") == "cleared" and liked(bot, e) == ["124"], "又理：「可以理他了 @老王」撤了 → 贴", a)
    e = await say(p, ev(OWNER, "别理他 ", ats=[ADMIN], bot=bot))
    a = e.get_extra(M.EXTRA_ACK) or {}
    check(a.get("how") == "protected" and liked(bot, e) == [], "别理的是群管理员（保护的人，没设）→ 不贴", a)
    n0 = len(bot.likes())
    r = await p._cmd_run(ev(OWNER, cmd=True, at_me=False, msg=f"/说了算 别理 {WANG}", bot=bot), "别理")
    await settle()
    check(p.store.ignored(GK, WANG) and r.startswith("好：") and len(bot.likes()) == n0, "/说了算 别理 老王（指令那一路）：设上了 → 不贴", r)
    r = await p._cmd_run(ev(OWNER, cmd=True, at_me=False, msg=f"/说了算 可以理 {WANG}", bot=bot), "可以理")
    await settle()
    check(not p.store.ignored(GK, WANG) and len(bot.likes()) == n0, "/说了算 可以理（指令那一路）→ 不贴", r)
    e = ev(OWNER, "安静点", bot=bot, mid="m9")
    await say(p, e)
    check(liked(bot, e) == ["124"], "消息 id 不是数字（别的协议端）：原样传字符串", bot.likes()[-1:])
    await p.terminate()


async def section_b():
    print("\n[B 不贴的那几种]")
    p, bot = plugin(d="b"), Bot()
    now = M.time.time()
    p.store.set_ban(GK, False, now + 600, "", now)
    e = await say(p, ev(OWNER, "安静点", bot=bot))
    check(mode(p) == "quiet" and not bot.likes(), "被禁言的群：状态照改，不贴（贴了也贴不上）", bot.calls)
    p.store.lift_ban(GK, None, now)
    r = await p._cmd_run(ev(OWNER, cmd=True, at_me=False, msg="/说了算 静音 30", bot=bot), "静音")
    check(mode(p) == "mute" and "本群静音到" in r and not bot.likes(), "/说了算 静音 30（指令那一路）：状态改了，指令自己回一行 → 不贴", r)
    p2 = plugin({"react_on_change": False}, d="b2")
    e = await say(p2, ev(OWNER, "安静点", bot=bot))
    check(mode(p2) == "quiet" and not bot.likes(), "react_on_change 关着 → 不贴（被风控时关掉它）")
    p3 = plugin({"react_emoji_id": 76}, d="b3")
    e = await say(p3, ev(OWNER, "安静点", bot=bot))
    check(liked(bot, e) == ["76"], "react_emoji_id 改成 76 → 贴 76", bot.likes())
    for bad, d in [(0, "b4"), ("abc", "b5"), (-3, "b6")]:
        q, qb = plugin({"react_emoji_id": bad}, d=d), Bot()
        e = await say(q, ev(OWNER, "安静点", bot=qb))
        check(liked(qb, e) == ["124"], f"react_emoji_id 写成 {bad!r} → 按默认 124", qb.likes())
        await q.terminate()
    q, qb = plugin(d="b7"), Bot()
    e = await say(q, ev(OWNER, "安静点", bot=qb, platform="webchat"))
    check(mode(q) == "quiet" and not qb.likes(), "不是 QQ 的平台（webchat）→ 不贴")
    e = await say(q, ev(OWNER, "可以说话了", bot=qb, mid=""))
    check(mode(q) is None and not qb.likes(), "拿不到消息 id → 不贴")
    LOG.clear()
    e = await say(q, ev(OWNER, "安静点", bot=None))
    check(mode(q) == "quiet" and not [s for lv, s in LOG.lines if lv in ("warning", "error")], "没有 bot（假事件）→ 不贴、不报错")
    for x in (p, p2, p3, q):
        await x.terminate()


async def section_c():
    print("\n[C 限频]")
    p, bot = plugin(d="c"), Bot()
    e1 = await say(p, ev(ORANGE, "别理我", bot=bot))
    e2 = await say(p, ev(ORANGE, "可以理我了", bot=bot))
    e3 = await say(p, ev(ORANGE, "别理我", bot=bot))
    check(liked(bot, e1) == ["124"] and liked(bot, e2) == [] and liked(bot, e3) == [] and p.store.hushed(GK, ORANGE),
          "群友来回切「别理我 / 可以理我了」：10 分钟内只贴第一次（状态照改）", [liked(bot, x) for x in (e1, e2, e3)])
    e4 = await say(p, ev(LI, "别理我", bot=bot))
    check(liked(bot, e4) == ["124"], "别人的不受影响（按人限频）")
    SHIFT[0] += M.REACT_SELF_GAP + 1
    e5 = await say(p, ev(ORANGE, "可以理我了", bot=bot))
    check(liked(bot, e5) == ["124"], "过了 10 分钟：又能贴了", bot.likes()[-2:])
    e6 = await say(p, ev(OWNER, "安静点", bot=bot))
    e7 = await say(p, ev(OWNER, "可以说话了", bot=bot))
    check(liked(bot, e6) == ["124"] and liked(bot, e7) == ["124"], "群管改状态不按人限频（每一次都是真改了）")
    await p.terminate()

    print("  —— 静音中被 @")
    p, bot = plugin(d="c2"), Bot()
    await say(p, ev(OWNER, "闭嘴", bot=bot))
    e = await say(p, ev(WANG, "在吗", bot=bot))
    check(mode(p) == "mute" and e.get_extra(M.EXTRA_BLOCKED) == "静音" and liked(bot, e) == [],
          "静音中普通群友 @ 它：默认不贴（react_when_muted_at 默认关）", liked(bot, e))
    await p.terminate()
    p, bot = plugin({"react_when_muted_at": True}, d="c3"), Bot()
    await say(p, ev(OWNER, "别理他 ", ats=[LI], bot=bot))
    await say(p, ev(OWNER, "闭嘴", bot=bot))
    w1 = await say(p, ev(WANG, "在吗", bot=bot))
    w2 = await say(p, ev(WANG, "在吗在吗", bot=bot))
    o1 = await say(p, ev(ORANGE, "你好", bot=bot))
    check(w1.get_extra(M.EXTRA_BLOCKED) == "静音" and liked(bot, w1) == ["33"] and liked(bot, w2) == [] and liked(bot, o1) == ["33"],
          "开了：静音中被 @ 贴 33（嘘）；同一个人同一段静音只贴一次，别人照贴", [liked(bot, x) for x in (w1, w2, o1)])
    n0 = len(bot.likes())
    a1 = await say(p, ev(ADMIN, "你好", bot=bot))
    s1 = await say(p, ev(RED, "随便说说", at_me=False, bot=bot))
    l1 = await say(p, ev(LI, "你好呀", bot=bot))
    check(not a1.get_extra(M.EXTRA_BLOCKED) and s1.get_extra(M.EXTRA_BLOCKED) == "静音" and l1.get_extra(M.EXTRA_BLOCKED) == "别理他"
          and len(bot.likes()) == n0, "群管 @ 它（照回）、没 @ 它的（这一段里头一回说话）、被群管别理的人（不收任何提示）→ 都不贴",
          bot.likes()[n0:])
    q1 = ev(WANG, "引用一下", at_me=False, bot=bot)
    q1._m = [comp.Reply(id="m3", sender_id=SELF), comp.Plain(text="引用一下")]
    await say(p, q1)
    check(liked(bot, q1) == [], "（对照）同一段静音里他引用它：也算被找过了，不再贴")
    SHIFT[0] += 2
    await say(p, ev(OWNER, "闭嘴一小时", bot=bot))
    w3 = await say(p, ev(WANG, "现在呢", bot=bot))
    check(liked(bot, w3) == ["33"], "群主又设了一段静音：新的一段，他 @ 又能贴一次", bot.likes()[-2:])
    e = await say(p, ev(ORANGE, "别理我", bot=bot))
    check(p.store.hushed(GK, ORANGE) and liked(bot, e) == ["33"],
          "静音中他 @ 它说「别理我」：状态照改；改状态的那个（124）不贴（静音中群友不能靠这句让它有动静），"
          "开着「静音中被 @ 贴表情」→ 照那一项贴 33（这一段头一回）", liked(bot, e))
    await p.terminate()
    p, bot = plugin({"react_when_muted_at": True, "react_muted_emoji_id": 269}, d="c4"), Bot()
    await say(p, ev(OWNER, "闭嘴", bot=bot))
    e = await say(p, ev(WANG, "在吗", bot=bot))
    check(liked(bot, e) == ["269"], "react_muted_emoji_id 改成 269 → 贴 269", bot.likes())
    now = M.time.time()
    p.store.set_ban(GK, False, now + 600, "", now)
    e = await say(p, ev(ORANGE, "在吗", bot=bot))
    check(e.get_extra(M.EXTRA_BLOCKED) == "被禁言" and liked(bot, e) == [], "被禁言着（拦的原因是禁言）→ 不贴")
    await p.terminate()


async def section_d():
    print("\n[D 贴不上：只记 debug，状态照改]")
    p, bot = plugin(d="d"), Bot(fail=True)
    LOG.clear()
    e = await say(p, ev(OWNER, "安静点", bot=bot))
    dbg = [s for lv, s in LOG.lines if lv == "debug" and "贴表情没贴上" in s]
    loud = [s for lv, s in LOG.lines if lv in ("warning", "error")]
    check(mode(p) == "quiet" and len(bot.likes()) == 1 and dbg and not loud,
          "协议端不支持（call_action 抛错）：状态照改，只记一行 debug，没有 warning", (dbg, loud))
    check(dbg and p.masker.gid(GID) in dbg[0] and "RuntimeError" in dbg[0], "那行 debug 打码（群#xxxx），写着异常类型", dbg)
    await say(p, ev(OWNER, "可以说话了", bot=bot))
    await say(p, ev(OWNER, "安静点", bot=bot))
    check(len(bot.likes()) == 3 and any("先停 30 分钟" in s for lv, s in LOG.lines if lv == "debug"),
          "连着 3 次贴不上：这个号先停 30 分钟（只记 debug）", len(bot.likes()))
    await say(p, ev(OWNER, "可以说话了", bot=bot))
    check(len(bot.likes()) == 3 and mode(p) is None, "停着的时候：不再调（状态照改）", len(bot.likes()))
    SHIFT[0] += M.REACT_PAUSE + 1
    bot.fail = False
    e = await say(p, ev(OWNER, "安静点", bot=bot))
    check(len(bot.likes()) == 4 and liked(bot, e) == ["124"] and p._react_stat["ok"] == 1 and p._react_stat["fail"] == 3,
          "停够了：又贴了，这次贴上了（这次运行贴上 1 次、没贴上 3 次，体检用）", p._react_stat)
    check(not [s for lv, s in LOG.lines if lv in ("warning", "error")], "整段没有 warning / error")
    await p.terminate()


async def section_e():
    print("\n[E notice 开着：不 @ 的「别接我的话」也有系统提示；防刷屏照旧]")
    ctx = fa.FlowCtx(admins=[ASTR])
    p, bot = plugin({"notice": True}, ctx=ctx, d="e"), Bot()
    e = await say(p, ev(ORANGE, "小鱼 别理我", at_me=False, bot=bot))
    check(p.store.hushed(GK, ORANGE) and len(ctx.sent) == 1 and "之后不主动接「小*」的话" in ctx.sent[0],
          "正常的群、叫名字说「别理我」（不 @）→ 系统提示发了（以前：自己刚设的「别接他」把它拦掉了）", ctx.sent)
    check(not p._decide(e, GK, "self_off", M.time.time())[0] and p._decide(e, GK, "self_off", M.time.time(), skip_hush=True)[0],
          "（对照）不跳过他刚设的「别接他」→ 拦；跳过 → 放（只差这一样）")
    p._recent[(GK, LI)] = M.time.time()
    await say(p, ev(LI, "别接我的话", at_me=False, bot=bot))
    check(p.store.hushed(GK, LI) and len(ctx.sent) == 2, "它刚回过他、他不 @ 说「别接我的话」→ 系统提示也发了", ctx.sent)
    await say(p, ev(ORANGE, "小鱼 别理我 两小时", at_me=False, bot=bot))
    check(len(ctx.sent) == 2, "他之前就说过（不是这一条刚设的）、又不 @ 说一遍 → 不发（他的「别接他」照算）", ctx.sent)
    await say(p, ev(WANG, "别理我", bot=bot))
    check(len(ctx.sent) == 3, "（对照）@ 它说的照发（跟以前一样）", ctx.sent)
    n0 = len(ctx.sent)
    await say(p, ev(OWNER, "安静点", group=GID2, bot=bot))
    q1 = await say(p, ev(ORANGE, "小鱼 别理我", at_me=False, group=GID2, bot=bot))
    check(p.store.hushed(GK2, ORANGE) and len(ctx.sent) == n0 + 1, "安静的群：他不 @ 说「别理我」→ 状态改了，系统提示不发（只有群主那句的）",
          ctx.sent[n0:])
    await say(p, ev(OWNER, "闭嘴", group=GID2, bot=bot))
    n1 = len(ctx.sent)
    await say(p, ev(LI, "小鱼 别理我", at_me=False, group=GID2, bot=bot))
    await say(p, ev(WANG, "别理我", group=GID2, bot=bot))
    check(p.store.hushed(GK2, LI) and p.store.hushed(GK2, WANG) and len(ctx.sent) == n1,
          "静音的群：不 @、@ 它说的都不发（静音中谁都不能拿这句让它在群里说话）", ctx.sent[n1:])
    now = M.time.time()
    p.store.set_ban("napcat:7003", False, now + 600, "", now)
    n2 = len(ctx.sent)
    await say(p, ev(ORANGE, "小鱼 别理我", at_me=False, group="7003", bot=bot))
    await say(p, ev(WANG, "别理我", group="7003", bot=bot))
    check(len(ctx.sent) == n2, "被禁言的群：都不发", ctx.sent[n2:])
    check(all(not re.search(r"\d{5,}", s) and "小橙" not in s and "老王" not in s for s in ctx.sent), "系统提示里的名字打码、没有号码", ctx.sent)
    check(liked(bot, q1) == [], "安静的群里他不 @ 说的那句：也不贴表情（跟系统提示同一个判断：这一条本身不让它开口）", liked(bot, q1))
    q2 = await say(p, ev(LI, "别理我", group=GID2, bot=bot))
    check(liked(bot, q2) == [], "静音的群里 @ 它说的：也不贴", liked(bot, q2))
    await p.terminate()


async def section_f():
    print("\n[F 复查 3、7：群友那两句的表情 / 系统提示跟「这一条本身让不让它开口」走]")
    ctx = fa.FlowCtx(admins=[ASTR])
    p, bot = plugin({"notice": True}, ctx=ctx, d="f"), Bot()
    e = await say(p, ev(ORANGE, "别接我的话", bot=bot))
    check(p.store.hushed(GK, ORANGE) and liked(bot, e) == ["124"] and len(ctx.sent) == 1,
          "平时：群友 @ 它「别接我的话」→ 贴 124、系统提示照发", (liked(bot, e), ctx.sent))
    await say(p, ev(OWNER, "闭嘴", bot=bot))
    n0, s0 = len(bot.likes()), len(ctx.sent)
    e1 = await say(p, ev(LI, "别接我的话", bot=bot))
    e2 = await say(p, ev(WANG, "小鱼 别接我的话", at_me=False, bot=bot))
    e3 = await say(p, ev(ORANGE, "可以理我了", bot=bot))
    check(p.store.hushed(GK, LI) and p.store.hushed(GK, WANG) and not p.store.hushed(GK, ORANGE)
          and len(bot.likes()) == n0 and len(ctx.sent) == s0,
          "静音中群友说「别接我的话 / 可以理我了」（@ 它、叫名字）：状态照改，不贴表情、不发系统提示", (bot.likes()[n0:], ctx.sent[s0:]))
    e = await say(p, ev(OWNER, "可以说话了", bot=bot))
    check(liked(bot, e) == ["124"], "（对照）群管改状态的那几种照贴", liked(bot, e))
    await say(p, ev(OWNER, "别理他 ", ats=[RED], bot=bot))
    check(p.store.ignored(GK, RED), "（准备）群主「别理他 @小红」")
    n1, s1 = len(bot.likes()), len(ctx.sent)
    e = await say(p, ev(RED, "别理我", bot=bot))
    check(p.store.hushed(GK, RED) and liked(bot, e) == [] and len(ctx.sent) == s1 and e.get_extra(M.EXTRA_BLOCKED) == "别理他",
          "被群管别理的人 @ 它说「别理我」：他自己的「别接我的话」照记，但不贴、不发（被针对的人不收任何提示）",
          (liked(bot, e), ctx.sent[s1:]))
    e = await say(p, ev(RED, "可以理我了", bot=bot))
    check(not p.store.hushed(GK, RED) and liked(bot, e) == [] and len(ctx.sent) == s1, "他再说「可以理我了」：也不贴、不发",
          (liked(bot, e), ctx.sent[s1:]))
    check(not p._decide(e, GK, "self_on", M.time.time(), skip_hush=True)[0] and len(bot.likes()) == n1,
          "_decide 认得「群管让它别理他」（系统提示、表情两处同一个判断）")
    await p.terminate()


async def main():
    M.time.time = lambda: REAL_TIME() + SHIFT[0]
    try:
        await section_a()
        await section_b()
        await section_c()
        await section_d()
        await section_e()
        await section_f()
    finally:
        M.time.time = REAL_TIME


try:
    asyncio.run(main())
finally:
    shutil.rmtree(TMP, ignore_errors=True)

lines = [s for _, s in LOG.lines]
bad = [s for s in lines if re.search(r"\d{5,}", s) or any(n in s for n in NAMES.values())]
check(not bad, "这个文件跑下来的日志：没有 5 位以上的数字、没有群友名字", bad[:3])

ok = sum(1 for c, _ in RES if c)
bad = [m for c, m in RES if not c]
print("\n" + "=" * 60 + f"\n  结果：{ok} 项过了" + (f"，{len(bad)} 项没过" if bad else "，全过"))
for m in bad:
    print("    -", m)
print("=" * 60)
sys.exit(1 if bad else 0)
