#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""QQ 禁言字段兼容不同协议端（groupadmin-08；不用装 AstrBot）：python tests/test_ban_compat.py [插件目录 默认上一层]

  A _shut_until：截止时间戳、剩余秒数、毫秒时间戳、0、字符串写法、没这个字段 / 看不懂 → None（不动状态）；先认 shut_up_timestamp
  B _whole_shut：四种字段名（group_all_shut / shutup_all / is_whole_ban / whole_ban）、-1、true / false、全都没有 → None
  C 全量对账：群列表那一条没有全员禁言字段 → 补调 get_group_info；有 → 不调；保留 0.2 秒间隔、最多 300 个群；
    NapCat 的老字段（shut_up_timestamp 截止时间戳、group_all_shut -1 / 0）走下来跟以前一样（test_groupadmin E / I 段一个字没动）
  D 手动清了禁言记录（/说了算 解除、面板「清掉禁言记录」）马上去 QQ 复查：QQ 那边还禁着 → 记录恢复（回复 / 面板 / 日志里说明）；
    没禁 → 照常；查不了 → 先按清掉算、记一笔
  E 「全员禁言中有普通群友说话 = 已经解了」只认 raw sender 里真带了 role=member 的：没带 role（群主说话）不推断
号码都是编的（5 位以内），名字也是编的。
"""

import asyncio
import re
import shutil
import sys
import tempfile
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fake_astrbot as fa  # noqa: E402

RES = []
TMP = Path(tempfile.mkdtemp(prefix="ga_bancompat_"))
DATA = [TMP / "a"]


def check(cond, msg, why=""):
    RES.append((bool(cond), msg))
    print(("  [过]   " if cond else "  [没过] ") + msg + ("" if cond or not why else f"\n           {str(why)[:900]}"))
    return bool(cond)


M, LOG, comp = fa.install(lambda: DATA[0])
fk = M.fk
GID, SELF = "7001", "10000"
OWNER, WANG = "10001", "30003"
NAMES = {OWNER: "阿木", WANG: "老王"}
GK = "napcat:" + GID
T = 17 * 10**8  # 一个固定的「现在」（Unix 秒；不写死长数字）


class Bot:
    """假的 OneBot 协议端：member = get_group_member_info 回的（它自己的），info = get_group_info 回的，
    groups = get_group_list 回的；记下每次调用"""

    def __init__(self, member=None, info=None, groups=None, fail=()):
        self.member, self.info, self.groups, self.fail, self.calls = dict(member or {}), dict(info or {}), list(groups or []), set(fail), []

    async def call_action(self, action, **kw):
        self.calls.append((action, dict(kw)))
        if action in self.fail:
            raise RuntimeError("超时")
        if action == "get_login_info":
            return {"user_id": int(SELF), "nickname": "小鱼"}
        if action == "get_group_member_info":
            return dict(self.member, role=self.member.get("role", "member"))
        if action == "get_group_info":
            return dict(self.info.get(str(kw.get("group_id")), {}), group_id=kw.get("group_id"))
        if action == "get_group_list":
            return [dict(g) for g in self.groups]
        return {}

    def n(self, action, group=None):
        return sum(1 for a, kw in self.calls if a == action and (group is None or str(kw.get("group_id")) == str(group)))


class Plat:
    def __init__(self, bot, pid="napcat"):
        self.bot, self._pid = bot, pid

    def meta(self):
        return types.SimpleNamespace(name="aiocqhttp", id=self._pid)


class Ctx(fa.FlowCtx):
    def __init__(self, bot=None, **k):
        super().__init__(**k)
        self.platform_manager = types.SimpleNamespace(platform_insts=[Plat(bot)] if bot is not None else [])


def plugin(cfg=None, ctx=None, d="x"):
    DATA[0] = TMP / d
    return M.FatfishGroupAdmin(ctx or Ctx(), dict({"names": ["小鱼"]}, **(cfg or {})))


def ev(uid, text, at_me=True, role="member", raw=None, bot=None, cmd=False, msg=None):
    e = fa.FullEv(comp, uid, text, at_me=at_me, group=GID, role=role, name=NAMES.get(uid, "某人"), self_id=SELF, cmd=cmd)
    if raw is not None:
        e.message_obj.raw_message = raw
    if msg is not None:
        e.message_str = e.message_obj.message_str = msg
    e.bot = bot
    return e


async def settle(t=0.05):
    for _ in range(4):
        await asyncio.sleep(t)


def section_a():
    print("[A _shut_until：它自己的禁言到几点]")
    su = M._shut_until
    check(su({"shut_up_timestamp": T + 600}, T) == T + 600, "截止时间戳（NapCat 的写法）→ 原样")
    check(su({"shut_up_timestamp": 0}, T) == 0 and su({"shut_up_time": 0}, T) == 0, "0 → 没被禁言（0）")
    check(su({"shut_up_time": 300}, T) == T + 300, "剩余秒数（300）→ 现在 + 300")
    check(su({"shut_up_time": T + 900}, T) == T + 900, "shut_up_time 给的也是时间戳（比 10**9 大）→ 当截止时间戳")
    check(su({"shut_up_timestamp": (T + 600) * 1000}, T) == T + 600, "毫秒时间戳（比 10**12 大）→ 换成秒（不当成禁言到几万年以后）")
    check(su({"shut_up_timestamp": str(T + 60)}, T) == T + 60 and su({"shut_up_time": " 120 "}, T) == T + 120, "字符串写法也认")
    check(su({"shut_up_timestamp": -1}, T) == 0, "负数 → 没被禁言")
    check(su({}, T) is None and su(None, T) is None and su({"role": "member", "card": "x"}, T) is None and su("x", T) is None,
          "没这个字段 / 不是 dict → None（不动状态）")
    check(su({"shut_up_timestamp": None, "shut_up_time": 30}, T) == T + 30 and su({"shut_up_timestamp": "abc", "shut_up_time": 60}, T) == T + 60,
          "第一个字段是空的 / 看不懂 → 看下一个")
    check(su({"shut_up_timestamp": True}, T) is None and su({"shut_up_timestamp": "nan"}, T) is None, "true、nan 这种看不懂 → None")
    check(su({"shut_up_timestamp": 0, "shut_up_time": 300}, T) == 0, "两个都有：先认 shut_up_timestamp")
    check(M.TS_MIN == 10**9 and M.TS_MS == 10**12 and M.SHUT_KEYS == ("shut_up_timestamp", "shut_up_time"), "门槛 10**9、字段顺序")


def section_b():
    print("\n[B _whole_shut：全员禁言]")
    ws = M._whole_shut
    check(ws({"group_all_shut": -1}) is True and ws({"group_all_shut": 0}) is False, "group_all_shut：-1（NapCat、e2e 假 QQ 给的）→ 开着；0 → 没开")
    check(ws({"shutup_all": 1}) is True and ws({"is_whole_ban": True}) is True and ws({"whole_ban": "1"}) is True,
          "另外三种字段名：shutup_all / is_whole_ban / whole_ban 都认")
    check(ws({"whole_ban": "false"}) is False and ws({"is_whole_ban": False}) is False and ws({"shutup_all": "0"}) is False
          and ws({"group_all_shut": "true"}) is True, "true / false、字符串的 0 / 1 也认")
    check(ws({}) is None and ws(None) is None and ws({"group_name": "群", "member_count": 3}) is None and ws([1]) is None,
          "全都没有 / 不是 dict → None（不动状态）")
    check(ws({"group_all_shut": None, "shutup_all": -1}) is True and ws({"group_all_shut": "abc", "whole_ban": 0}) is False,
          "第一个是空的 / 看不懂 → 看下一个")
    check(ws({"group_all_shut": 0, "shutup_all": -1}) is False, "几个都有：按顺序先认 group_all_shut")


async def section_c():
    print("\n[C 全量对账：群列表不带全员禁言字段 → 补调 get_group_info]")
    groups = [{"group_id": 7001, "group_name": "甲"}, {"group_id": 7002, "group_name": "乙", "group_all_shut": 0},
              {"group_id": 7003, "group_name": "丙", "shutup_all": -1}]
    bot = Bot(member={"shut_up_timestamp": 0, "role": "member"}, info={"7001": {"is_whole_ban": True}}, groups=groups)
    p = plugin(ctx=Ctx(bot), d="c")
    real_sleep, slept = asyncio.sleep, []

    async def fast_sleep(d, *a, **k):
        slept.append(d)
        await real_sleep(0)

    asyncio.sleep = fast_sleep
    try:
        ok = await p._sync_all(why="测试")
    finally:
        asyncio.sleep = real_sleep
    check(ok and bot.n("get_group_info", 7001) == 1, "7001 的列表那一条没有全员禁言字段 → 补调了一次 get_group_info", bot.calls)
    check(bot.n("get_group_info", 7002) == 0 and bot.n("get_group_info", 7003) == 0, "7002（group_all_shut）、7003（shutup_all）带着 → 不调")
    b1, b2, b3 = p.store.ban("napcat:7001"), p.store.ban("napcat:7002"), p.store.ban("napcat:7003")
    check(b1 and b1["whole"] and b2 is None and b3 and b3["whole"],
          "7001 补查到 is_whole_ban → 记上全员禁言；7002 没禁；7003 列表里 shutup_all=-1 → 记上", (b1, b2, b3))
    check(slept.count(0.2) == 3, "每个群之间照样隔 0.2 秒", slept)
    await p.terminate()

    many = [{"group_id": 7000 + i, "group_all_shut": 0} for i in range(305)]
    bot = Bot(member={"shut_up_timestamp": 0}, groups=many)
    p = plugin(ctx=Ctx(bot), d="c2")
    slept.clear()
    asyncio.sleep = fast_sleep
    try:
        await p._sync_all(why="测试")
    finally:
        asyncio.sleep = real_sleep
    check(M.SYNC_GROUPS_MAX == 300 and bot.n("get_group_member_info") == 300 and bot.n("get_group_info") == 0,
          "305 个群：最多查 300 个（列表都带着字段：一次 get_group_info 都没调）", (bot.n("get_group_member_info"), bot.n("get_group_info")))
    await p.terminate()

    print("  —— NapCat 的老字段走下来跟以前一样")
    bot = Bot(member={"shut_up_timestamp": 0, "role": "member"}, info={GID: {"group_all_shut": -1}})
    p = plugin(ctx=Ctx(bot), d="c3")
    now = M.time.time()
    p.store.set_ban(GK, False, now + 3 * 86400, "", now)
    ch, shut, whole = await p._sync_group(bot, "napcat", GID, SELF)
    check(("self_off", 0) in ch and ("all_on", 0) in ch and p.store.ban(GK)["whole"] and not p.store.ban(GK)["mine"],
          "记着禁言 3 天、QQ 查到 shut_up_timestamp=0（漏了解禁）→ 解；group_all_shut=-1 → 记上全员禁言", ch)
    bot.member, bot.info = {"shut_up_timestamp": int(now) + 900, "role": "member"}, {GID: {"group_all_shut": 0}}
    ch, _, _ = await p._sync_group(bot, "napcat", GID, SELF)
    check([k for k, _ in ch] == ["self_on", "all_off"] and abs(p.store.ban_until(GK) - (int(now) + 900)) < 2,
          "QQ 查到禁言到 15 分钟后、全员禁言解了 → 记上它自己的、撤全员", ch)
    bot.member, bot.info = {"role": "member"}, {GID: {"group_name": "x"}}
    ch, shut, whole = await p._sync_group(bot, "napcat", GID, SELF)
    check(ch == [] and shut is None and whole is None and p.store.ban(GK)["mine"], "字段都没有（别的协议端）→ 两样都是 None，什么都不改", ch)
    bot.member = {"shut_up_time": 120, "role": "member"}
    p.store.lift_ban(GK, None, now)
    ch, _, _ = await p._sync_group(bot, "napcat", GID, SELF)
    check([k for k, _ in ch] == ["self_on"] and 100 < p.store.ban_until(GK) - M.time.time() <= 121,
          "只给剩余秒数（shut_up_time=120）的协议端 → 记上禁言 2 分钟", (ch, p.store.ban_until(GK) - M.time.time()))
    await p.terminate()

    print("  —— 禁言通知没带时长：去查（_query_shut 也认两种写法）")
    p = plugin(ctx=Ctx(), d="c4")
    bot = Bot(member={"shut_up_time": 300})
    raw = {"post_type": "notice", "notice_type": "group_ban", "sub_type": "ban", "group_id": int(GID), "user_id": int(SELF),
           "operator_id": int(OWNER), "duration": 0, "self_id": int(SELF)}
    n = ev(OWNER, "", at_me=False, raw=raw, bot=bot)
    await p.on_message(n)
    left = p.store.ban_until(GK) - M.time.time()
    check(p.store.ban(GK) and 280 < left <= 301, "通知没带时长、QQ 回剩余秒数 300 → 禁言 5 分钟（以前：没有 shut_up_timestamp 就当查不到、先停 10 分钟）", left)
    await p.terminate()


async def section_d():
    print("\n[D 手动清了禁言记录 → 马上去 QQ 复查]")
    now = M.time.time()
    bot = Bot(member={"shut_up_timestamp": int(now) + 600, "role": "member"}, info={GID: {"group_all_shut": 0}})
    p = plugin(ctx=Ctx(bot), d="d")
    p.store.set_ban(GK, False, now + 600, "", now)
    r = p._cmd(ev(OWNER, "", at_me=False, role="owner", bot=bot, cmd=True, msg="/说了算 解除"), "解除")
    check(p.store.ban(GK) is None and "马上去 QQ 复查" in r, "/说了算 解除：先把记录清了，回复里说「马上去 QQ 复查」", r)
    await settle()
    b = p.store.ban(GK)
    check(b and b["mine"] and abs(b["self_until"] - (int(now) + 600)) < 2 and bot.n("get_group_member_info") >= 1,
          "复查：QQ 那边还禁着（shut_up_timestamp 还没到）→ 记录恢复了", (b, bot.calls))
    texts = [e["text"] for e in p.store.log]
    check(any(t.startswith(f"{p.masker.gid(GID)} 用指令清了禁言记录，去 QQ 复查：它还被 QQ 禁言到 ") and "记录恢复了" in t for t in texts),
          "「最近发生的」（面板）和日志里写明：去 QQ 复查、还禁着、记录恢复了（打码）", texts[-3:])
    e = ev(WANG, "在吗", bot=bot)
    await p.on_message(e)
    check(e.get_extra(M.EXTRA_BLOCKED) == "被禁言", "恢复以后：@ 它照样不叫模型（不会白花钱、发送失败）")

    bot.member = {"shut_up_timestamp": 0, "role": "member"}
    p._cmd(ev(OWNER, "", at_me=False, role="owner", bot=bot, cmd=True, msg="/说了算 解除"), "解除")
    await settle()
    texts = [e["text"] for e in p.store.log]
    check(p.store.ban(GK) is None and any("去 QQ 复查：QQ 那边没禁它 → 照常说话" in t for t in texts),
          "QQ 那边已经没禁了 → 记录就清着，记一笔「那边没禁它」", texts[-2:])
    n0 = bot.n("get_group_member_info")
    r = p._cmd(ev(OWNER, "", at_me=False, role="owner", bot=bot, cmd=True, msg="/说了算 解除"), "解除")
    await settle()
    check(r == "这个群本来就是正常的。" and bot.n("get_group_member_info") == n0, "没有禁言记录的群 /说了算 解除：不去复查")

    print("  —— 面板「清掉禁言记录」")
    REQ = types.SimpleNamespace(body={})

    async def _json(default=None):
        return REQ.body

    REQ.json = _json
    web = types.ModuleType("astrbot.api.web")
    web.request = REQ
    sys.modules["astrbot.api.web"] = web  # 面板接口的 request（跟 test_privacy 的桩一样）
    bot.member, bot.info = {"shut_up_timestamp": 0, "role": "member"}, {GID: {"group_all_shut": -1}}
    p.store.set_ban(GK, True, 0, "", M.time.time())
    g = next(x for x in p.snapshot()["groups"] if x["show"] == p.masker.gid(GID))
    REQ.body = {"op": "unban", "ref": g["ref"]}
    out = await p.web_action()
    b = p.store.ban(GK)
    gs = next((x for x in out.get("data", {}).get("groups", []) if x["show"] == p.masker.gid(GID)), {})
    check(out.get("status") == "ok" and b and b["whole"] and "QQ 那边还禁着：禁言记录恢复了（全员禁言，等解除）" == out.get("message")
          and (gs.get("ban") or {}).get("whole"), "面板清掉全员禁言的记录、QQ 那边还在全员禁言 → 记录恢复，面板上那句写明、数据是复查以后的",
          (out.get("message"), b, gs.get("ban")))
    texts = [e["text"] for e in p.store.log]
    check(any(t == f"{p.masker.gid(GID)} 面板里清掉了 QQ 禁言的记录" for t in texts)
          and any(t.startswith(f"{p.masker.gid(GID)} 面板里清了禁言记录，去 QQ 复查：还在全员禁言 → 记录恢复了") for t in texts),
          "「最近发生的」：先记清掉，再记复查的结果", texts[-3:])
    bot.info = {GID: {"group_all_shut": 0}}
    REQ.body = {"op": "unban", "ref": g["ref"]}
    out = await p.web_action()
    check(out.get("status") == "ok" and p.store.ban(GK) is None and out.get("message") == "清掉了禁言记录；去 QQ 复查过，那边没禁它",
          "QQ 那边没禁了 → 面板上写「去 QQ 复查过，那边没禁它」", out.get("message"))
    await p.terminate()

    q = plugin(ctx=Ctx(None), d="d2")
    q.store.set_ban(GK, False, M.time.time() + 600, "", M.time.time())
    g = q.snapshot()["groups"][0]
    REQ.body = {"op": "unban", "ref": g["ref"]}
    out = await q.web_action()
    texts = [e["text"] for e in q.store.log]
    check(out.get("status") == "ok" and q.store.ban(GK) is None and "没查成（找不到 QQ 那边的连接）" in (out.get("message") or "")
          and any("去 QQ 复查：没查成（找不到 QQ 那边的连接）→ 先按清掉算" in t for t in texts),
          "找不到 QQ 那边的连接（查不了）→ 先按清掉算，面板和「最近发生的」都写明", (out.get("message"), texts[-1:]))
    bot2 = Bot(fail={"get_group_member_info", "get_group_info"})
    q.store.set_ban(GK, False, M.time.time() + 600, "", M.time.time())
    q._cmd(ev(OWNER, "", at_me=False, role="owner", bot=bot2, cmd=True, msg="/说了算 解除"), "解除")
    await settle()
    texts = [e["text"] for e in q.store.log]
    check(q.store.ban(GK) is None and any("没查成（QQ 没回禁言的字段）" in t for t in texts), "QQ 那边两样都没查到（调用报错）→ 先按清掉算、记一笔", texts[-1:])
    async def hang(action, **kw):  # QQ 那边卡着不回
        await asyncio.sleep(30)

    q.context.platform_manager.platform_insts = [Plat(types.SimpleNamespace(call_action=hang))]
    M.WEB_RECHECK_WAIT, keep = 0.2, M.WEB_RECHECK_WAIT
    try:
        q.store.set_ban(GK, False, M.time.time() + 600, "", M.time.time())
        REQ.body = {"op": "unban", "ref": g["ref"]}
        out = await q.web_action()
    finally:
        M.WEB_RECHECK_WAIT = keep
    check(out.get("status") == "ok" and "还在去 QQ 复查" in (out.get("message") or ""), "复查等不到（QQ 那边卡着）→ 面板先回「还在查，过一会儿刷新」",
          out.get("message"))
    await q.terminate()


async def section_e():
    print("\n[E 全员禁言中有人说话：只认带了 role=member 的]")
    p = plugin(d="e")
    now = M.time.time()
    p.store.set_ban(GK, True, 0, "", now)
    no_role = {"post_type": "message", "message_type": "group", "sender": {"user_id": int(OWNER), "card": "阿木", "nickname": "阿木"}}
    await p.on_message(ev(OWNER, "大家好", at_me=False, raw=no_role))
    check(p.store.ban(GK) and p.store.ban(GK)["whole"], "raw sender 里没带 role（可能是群主在说话）→ 不推断「全员禁言已解」（以前：当普通群友，解了）")
    fake = {"sender": {"user_id": int(WANG), "role": "member"}}  # 没有 post_type：别的插件拼的假事件
    await p.on_message(ev(WANG, "我能说话了", at_me=False, raw=fake))
    check(p.store.ban(GK) and p.store.ban(GK)["whole"], "不是 OneBot 给的（没有 post_type）写的 role=member 也不算")
    await p.on_message(ev(OWNER, "群主说两句", at_me=False, role="owner"))
    check(p.store.ban(GK) and p.store.ban(GK)["whole"], "带了 role=owner（全员禁言管不到群主）→ 不推断")
    await p.on_message(ev(WANG, "我能说话了诶", at_me=False, role="member"))
    texts = [e["text"] for e in p.store.log]
    check(p.store.ban(GK) is None and any("有普通群友说话了 → 全员禁言应该已经解了" in t for t in texts),
          "带了 role=member 的普通群友说话了 → 照旧推断全员禁言解了、恢复（e2e D 段就是这样）", texts[-1:])
    p.store.set_ban(GK, False, now + 600, "", now)
    await p.on_message(ev(WANG, "说话", at_me=False, role="member"))
    check(p.store.ban(GK) and p.store.ban(GK)["mine"], "（对照）它自己被禁言（不是全员）：普通群友说话不算解了")
    await p.terminate()


async def main():
    section_a()
    section_b()
    await section_c()
    await section_d()
    await section_e()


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
