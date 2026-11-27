#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""多号部署（groupadmin-21；不用装 AstrBot）：python tests/test_multi_account.py [插件目录 默认上一层]

  A 它的 QQ 昵称按「平台:机器人号」分开存：两个号昵称不同 → 叫 A 号的名字，B 号不当成在叫它；名片也按机器人号分开；
    查昵称时带上机器人号（一个适配器连着几个号才带）；最多记几十个号
  B group_state / may_speak 不带平台、两个平台上同一个群号：取最严（静音 > 安静、until 取最晚、任一边禁言就算禁言、
    任一边说过别接他就算）；带了平台就只看那一个
  C may_speak / group_state 里出错：不往外抛，may_speak 回 (False, 「群管说了算出错，先不主动说」)，group_state 回保守值；
    签名不变（掉线补回按 (群号, QQ, addressed=, admin=) 在调）；兄弟插件经 fishkit.family_may_speak 问也拿得到「先不说」
号码都是编的（5 位以内），名字也是编的。
"""

import asyncio
import inspect
import re
import shutil
import sys
import tempfile
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fake_astrbot as fa  # noqa: E402

RES = []
TMP = Path(tempfile.mkdtemp(prefix="ga_multi_"))
DATA = [TMP / "a"]


def check(cond, msg, why=""):
    RES.append((bool(cond), msg))
    print(("  [过]   " if cond else "  [没过] ") + msg + ("" if cond or not why else f"\n           {str(why)[:900]}"))
    return bool(cond)


M, LOG, comp = fa.install(lambda: DATA[0])
fk = M.fk
GID, BOT_A, BOT_B = "7001", "10000", "10007"
OWNER, WANG = "10001", "30003"


class Bot:
    """假的 aiocqhttp：get_login_info 回它的昵称、get_group_member_info 回它在群里的名片；ws 连着几个号（_wsr_api_clients）"""

    def __init__(self, nick, card="", clients=()):
        self.nick, self.card, self.calls = nick, card, []
        self._wsr_api_clients = {c: object() for c in clients}

    async def call_action(self, action, **kw):
        self.calls.append((action, kw))
        if action == "get_login_info":
            return {"nickname": self.nick}
        if action == "get_group_member_info":
            return {"card": self.card, "role": "member"}
        return {}


class Ev(fa.FullEv):
    def __init__(self, uid, text, self_id, platform_id="napcat", bot=None, at_me=False):
        super().__init__(comp, uid, text, at_me=at_me, group=GID, role="owner" if uid == OWNER else "member",
                         name="阿木" if uid == OWNER else "老王", self_id=self_id)
        self.pid, self.bot = platform_id, bot
        self.unified_msg_origin = f"{platform_id}:GroupMessage:{GID}"

    def get_platform_id(self):
        return self.pid


def plugin(cfg=None, ctx=None, d="x"):
    DATA[0] = TMP / d
    return M.FatfishGroupAdmin(ctx or fa.FlowCtx(), dict(cfg or {}))


def mode(p, gk):
    m = p.store.mode(gk, M.time.time())
    return m["mode"] if m else None


async def section_a():
    print("[A 昵称、名片按机器人号分开]")
    p = plugin(d="a")
    ba, bb = Bot("小鱼", card="鱼鱼子"), Bot("大白", card="白白")
    ea, eb = Ev(OWNER, "x", BOT_A, "qqa", ba), Ev(OWNER, "x", BOT_B, "qqb", bb)
    await p._fetch_names(ea, "qqa:" + GID)
    await p._fetch_names(eb, "qqb:" + GID)
    na, nb = p._names(ea, "qqa:" + GID), p._names(eb, "qqb:" + GID)
    check("小鱼" in na and "大白" not in na and "大白" in nb and "小鱼" not in nb, "A 号的名字表有「小鱼」没有「大白」，B 号反过来", (na, nb))
    check("鱼鱼子" in na and "鱼鱼子" not in nb and "白白" in nb, "名片也按机器人号分开记", (na, nb))
    check(set(p._nick) == {"qqa:" + BOT_A, "qqb:" + BOT_B}, "昵称按「平台:机器人号」存", list(p._nick))
    await p.on_message(Ev(OWNER, "小鱼安静点", BOT_B, "qqb", bb))
    check(mode(p, "qqb:" + GID) is None, "群主叫 A 号的名字（发给 B 号的那条）：B 号不当成在叫它", p.store.groups)
    await p.on_message(Ev(OWNER, "小鱼安静点", BOT_A, "qqa", ba))
    check(mode(p, "qqa:" + GID) == "quiet" and mode(p, "qqb:" + GID) is None, "同一句发给 A 号：A 号那边安静了，B 号那边不动")
    await p.on_message(Ev(OWNER, "白白 闭嘴", BOT_B, "qqb", bb))
    check(mode(p, "qqb:" + GID) == "mute", "叫 B 号的名片「白白」→ B 号那边静音")
    print("  —— 一个适配器（同一个平台）连着两个号、两个号在同一个群")
    q = plugin(d="a2")
    shared = Bot("小鱼", clients=(BOT_A, BOT_B))
    ea2, eb2 = Ev(OWNER, "x", BOT_A, "napcat", shared), Ev(OWNER, "x", BOT_B, "napcat", shared)
    await q._fetch_names(ea2, "napcat:" + GID)
    got = [kw.get("self_id") for a, kw in shared.calls if a == "get_login_info"]
    check(got == [BOT_A], "连着几个号：查昵称时带上机器人号（路由到对的号）", shared.calls)
    shared.nick = "大白"
    await q._fetch_names(eb2, "napcat:" + GID)
    check(q._nick.get("napcat:" + BOT_A, [""])[0] == "小鱼" and q._nick.get("napcat:" + BOT_B, [""])[0] == "大白",
          "同一个平台的两个号：昵称各记各的", q._nick)
    single = Bot("小鱼")
    await q._fetch_names(Ev(OWNER, "x", "10008", "solo", single), "solo:" + GID)
    check(all("self_id" not in kw for _, kw in single.calls), "只连着一个号：不带 self_id（跟以前一样）", single.calls)
    for i in range(M.NICK_MAX + 20):
        q._nick[f"p{i}:{i}"] = ["某号", float(i)]
    q._names(Ev(OWNER, "x", BOT_A, "napcat", None), "napcat:" + GID)
    await q._fetch_names(Ev(OWNER, "x", "10009", "napcat", Bot("新号")), "napcat:" + GID)
    check(len(q._nick) <= M.NICK_MAX, f"最多记 {M.NICK_MAX} 个号（超了删最久没查的）", len(q._nick))
    for x in (p, q):
        await x.terminate()


async def section_b():
    print("\n[B 两个平台上同一个群号：不带平台时取最严]")
    p = plugin(d="b")
    now = M.time.time()
    p.store.put_mode("napcat:" + GID, "quiet", now + 3600, 2, OWNER, "阿木", "群主", "安静一小时", now)
    p.store.put_mode("napcat2:" + GID, "mute", now + 600, 2, OWNER, "阿木", "群主", "闭嘴十分钟", now)
    st = p.group_state(GID)
    check(st["mode"] == "mute" and abs(st["until"] - (now + 3600)) < 1 and st["banned"] is False,
          "一边安静一小时、一边静音十分钟 → 静音（更严），until 取最晚的那个", st)
    check(p.group_state(GID, "napcat")["mode"] == "quiet" and p.group_state(GID, "napcat2")["mode"] == "mute",
          "带了平台：只看那一个（多平台请传 platform_id）")
    real_keys = p._keys_of
    got = []
    for order in (["napcat:" + GID, "napcat2:" + GID], ["napcat2:" + GID, "napcat:" + GID]):
        p._keys_of = lambda gid, pid="", order=order: list(order) if not pid else real_keys(gid, pid)
        st = p.group_state(GID)
        got.append((st["mode"], round(st["until"] - now)))
    p._keys_of = real_keys
    check(got == [("mute", 3600), ("mute", 3600)], "不管先看到哪个平台：都是静音、到最晚的那个点（不是「最后一个说了算」）", got)
    check(p.may_speak(GID) == (False, "群管让它静音着") and p.may_speak(GID, "", addressed=True, admin=True) == (True, ""),
          "may_speak 不带平台也按最严：没人找它 → 不说；群管 @ 它 → 能说")
    check(p.may_speak(GID, platform_id="napcat", addressed=True) == (True, ""), "带平台：安静的那边，回 @ 它的能说")
    p.store.set_ban("napcat2:" + GID, False, now + 600, "", now)
    check(p.group_state(GID)["banned"] is True and p.may_speak(GID, addressed=True, admin=True) == (False, "被 QQ 禁言着"),
          "任一边被禁言 → 算禁言")
    check(p.group_state(GID, "napcat")["banned"] is False, "带平台：另一边的禁言不算")
    q = plugin(d="b2")
    q.store.set_hush("napcat2:" + GID, WANG, now + 3600, "老王", "别理我", now)
    check(q.may_speak(GID, WANG) == (False, "他说过别接他的话") and q.may_speak(GID, WANG, platform_id="napcat") == (True, ""),
          "任一边他说过别接他 → 不主动接他；带平台只看那边")
    check(q.group_state("7009") == {"mode": None, "until": 0.0, "banned": False} and q.may_speak("7009") == (True, ""),
          "没状态的群：正常")
    off = plugin({"enabled": False}, d="b3")
    off.store.put_mode("napcat:" + GID, "mute", now + 600, 2, OWNER, "阿木", "群主", "闭嘴", now)
    check(off.may_speak(GID) == (True, "") and off.group_state(GID)["mode"] is None, "总开关关着：什么都不管（照旧）")
    for x in (p, q, off):
        await x.terminate()


async def section_c():
    print("\n[C 公开方法里出错：不往外抛，回保守值]")
    sig = inspect.signature(M.FatfishGroupAdmin.may_speak)
    check(list(sig.parameters) == ["self", "group_id", "user_id", "addressed", "platform_id", "admin"], "may_speak 签名没变", sig)
    check(list(inspect.signature(M.FatfishGroupAdmin.group_state).parameters) == ["self", "group_id", "platform_id"], "group_state 签名没变")
    p = plugin(d="c")
    now = M.time.time()
    p.store.put_mode("napcat:" + GID, "quiet", now + 600, 2, OWNER, "阿木", "群主", "安静", now)

    def boom(*a, **k):
        raise RuntimeError("坏了")

    p.store.mode = boom
    LOG.clear()
    try:
        r = p.may_speak(GID, WANG, addressed=True, admin=True)
        g = p.group_state(GID)
        raised = None
    except Exception as e:  # noqa: BLE001
        r, g, raised = None, None, e
    check(raised is None and r == (False, M.API_ERR) and M.API_ERR == "群管说了算出错，先不主动说",
          "may_speak 里出错 → (False, 「群管说了算出错，先不主动说」)，不抛", (r, raised))
    check(g and g.get("error") is True and g.get("mode") == "mute" and g.get("banned") is False, "group_state 里出错 → 保守值（当它静音着）、带 error", g)
    check(any("may_speak 出错（回了保守值）：RuntimeError" in s for s in LOG.said(("warning",))), "日志记一行（只写异常类型）", LOG.said())
    for _ in range(5):
        p.may_speak(GID)
    check(sum("may_speak 出错" in s for s in LOG.said(("warning",))) == 1, "一直在调：一分钟只记一行")
    r = p.may_speak(GID, WANG, addressed=True, admin=True)  # 掉线补回的调法
    check(r == (False, M.API_ERR), "掉线补回那种调法（位置参数 + addressed= / admin=）照样不抛", r)
    star = types.SimpleNamespace(activated=True, star_cls=p)
    ctx = fa.FlowCtx(stars={M.PLUGIN_NAME: star})
    ok, why, who = fk.family_may_speak(ctx, umo=f"napcat:GroupMessage:{GID}", user_id=WANG)
    check(ok is False and who == "groupadmin" and "先不主动说" in why, "兄弟插件经 fishkit.family_may_speak 问：拿到「先不说」", (ok, why, who))
    p2 = plugin(d="c2")
    p2.store.mode = boom
    p2._on = boom  # 连读配置都坏了
    check(p2.may_speak(GID) == (False, M.API_ERR) and p2.group_state(GID).get("error") is True, "读配置出错也一样不抛")
    del p.store.mode  # 换回类上的方法，terminate 能正常写盘
    await p.terminate()


async def main():
    await section_a()
    await section_b()
    await section_c()


try:
    asyncio.run(main())
finally:
    shutil.rmtree(TMP, ignore_errors=True)

lines = [s for _, s in LOG.lines]
check(not [s for s in lines if re.search(r"\d{5,}", s) or "阿木" in s or "老王" in s], "日志里没有号码、没有群友名字")

ok = sum(1 for c, _ in RES if c)
bad = [m for c, m in RES if not c]
print("\n" + "=" * 60 + f"\n  结果：{ok} 项过了" + (f"，{len(bad)} 项没过" if bad else "，全过"))
for m in bad:
    print("    -", m)
print("=" * 60)
sys.exit(1 if bad else 0)
