#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""跟天使之心一起装：群管真恢复了，顺手清掉它在这个群的静默（groupadmin-C1；不用装 AstrBot）：
python tests/test_angel_mute.py [插件目录 默认上一层]

  A core/angel_mute.py 本身（假天使之心：angel_context.silenced_until、config_manager.for_chat(umo).slap_words / silence_duration）：
    清掉所有解析到这个群的会话（开了会话隔离时一人一个）；别的群、别的平台、私聊、群号只是后缀相同的不动；到点了的不碰；
    「过一拍」那两次只清那句之后几秒内新出现的；结构对不上 / 没装 → 什么都不做、不报错；只清不设；读掌嘴词
    chats=[…] 只清给的那几个；restore_chats：本群共享的那个 + 恢复的那个人自己的隔离会话（别的群友自己选的不在里面）
  B 走真 main.py：群管认出来的恢复 / partial、/说了算 解除、面板「解除」→ 只清本群共享的那个会话和恢复的那个人自己的隔离会话
    （开了会话隔离时别的群友自己说掌嘴词静的那份不动：复查 6）；恢复那句含它的掌嘴词 → 过一拍再清（也只看这几个），晚了不碰；
    不含 → 不过一拍；普通群友说恢复、群管撤不掉（denied）、只剩常驻档 → 不清；配置 angel_clear_on_restore 关了 → 一点不碰；
    没装 / 没开 / 结构对不上 → 什么都不做；不改它的配置；天使之心的收口（core/angel.py，test_angel）照旧
号码都是编的（5 位以内），名字也是编的。
"""

import asyncio
import importlib.util
import re
import shutil
import sys
import tempfile
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else HERE.parent).resolve()
RES = []


def check(cond, msg, why=""):
    RES.append((bool(cond), msg))
    print(("  [过]   " if cond else "  [没过] ") + msg + ("" if cond or not why else f"\n           {str(why)[:900]}"))
    return bool(cond)


spec = importlib.util.spec_from_file_location("angel_mute", ROOT / "core" / "angel_mute.py")
am = importlib.util.module_from_spec(spec)
spec.loader.exec_module(am)

GID, GID2, SELF = "7001", "7002", "10000"
OWNER, ADMIN, WANG, ORANGE = "10001", "10002", "30003", "20002"
NAMES = {OWNER: "阿木", ADMIN: "阿珍", WANG: "老王", ORANGE: "小橙"}
ROLES = {OWNER: "owner", ADMIN: "admin"}
U1 = f"napcat:GroupMessage:{GID}"  # 没开会话隔离
U2 = f"napcat:GroupMessage:{ORANGE}_{GID}"  # 开了会话隔离：一人一个
U3 = f"napcat:GroupMessage:{WANG}_{GID}"
OTHER = [f"napcat:GroupMessage:{GID2}", f"napcat2:GroupMessage:{GID}", f"napcat:FriendMessage:{GID}",
         f"napcat:GroupMessage:1{GID}", f"napcat:GroupMessage:{WANG}_1{GID}", "看不懂的会话"]


class View:
    """for_chat(umo) 回的那个：slap_words（一串，「|」分开）、silence_duration；记下有没有人往里写"""

    def __init__(self, cm, umo):
        object.__setattr__(self, "_cm", cm)
        object.__setattr__(self, "umo", umo)

    @property
    def slap_words(self):
        return self._cm.slap

    @property
    def silence_duration(self):
        if self._cm.dur_boom:
            raise RuntimeError("读不到")
        return self._cm.dur

    def __setattr__(self, k, v):
        self._cm.writes.append((k, v))
        object.__setattr__(self, k, v)


class Cm:
    def __init__(self, slap="闭嘴", dur=600):
        self.slap, self.dur, self.dur_boom, self.writes, self.asked = slap, dur, False, [], []

    def for_chat(self, umo):
        self.asked.append(umo)
        return View(self, umo)


def angel(silenced=None, slap="闭嘴", dur=600):
    """假的天使之心插件实例（star_cls）"""
    return types.SimpleNamespace(angel_context=types.SimpleNamespace(silenced_until=dict(silenced or {})),
                                 config_manager=Cm(slap, dur))


def section_a():
    print("[A core/angel_mute.py]")
    now = 1000.0
    s = {U1: now + 500, U2: now + 300, U3: now - 5}
    for k in OTHER:
        s[k] = now + 400
    st = angel(s)
    d = st.angel_context.silenced_until
    n = am.clear_silence(st, "napcat", GID, now=now)
    check(n == 2 and U1 not in d and U2 not in d, "清掉这个群的：没隔离的那个会话 + 开了会话隔离的每个人的（一人一个）", (n, sorted(d)))
    check(all(k in d for k in OTHER) and d.get(U3) == now - 5, "别的群、别的平台、私聊、群号只是后缀相同的（17001）、看不懂的：不动；到点了的不碰", sorted(d))
    check(am.clear_silence(st, "", GID2, now=now) == 1 and f"napcat:GroupMessage:{GID2}" not in d, "不给平台 id：哪个平台的这个群都算")
    before = dict(d)
    am.clear_silence(st, "napcat", GID, now=now)
    check(d == before, "本来就没有：什么都不动（返回 0）")
    check(am.group_of(U2) == GID and am.group_of(U1, "napcat") == GID and am.group_of(U1, "x") == "" and am.group_of(OTHER[2]) == "",
          "会话名 → 群号（会话隔离取下划线后面那段；私聊、别的平台不算）")
    check(sorted(am.chats_of(angel({U1: 1, U2: 2, OTHER[0]: 3}), "napcat", GID)) == sorted([U1, U2]), "chats_of 列出这个群的会话")
    st = angel({U1: now + 500, U2: now + 300, U3: now + 300, OTHER[0]: now + 400})
    d = st.angel_context.silenced_until
    n = am.clear_silence(st, "napcat", GID, now=now, chats=[U1, U3, OTHER[0]])
    check(n == 2 and U1 not in d and U3 not in d and U2 in d and OTHER[0] in d,
          "chats=[…]：只清给的、又是这个群的那几个（别的群的给了也不清）", (n, sorted(d)))
    check(am.restore_chats("napcat", GID) == [U1] and am.restore_chats("napcat", GID, U2) == [U1, U2]
          and am.restore_chats("napcat", GID, U1) == [U1] and am.restore_chats("napcat", GID, OTHER[0]) == [U1]
          and am.restore_chats("napcat", GID, f"napcat:FriendMessage:{ORANGE}") == [U1],
          "restore_chats：本群共享的那个 + 恢复的那个人自己的隔离会话（别的群、私聊的不加）")

    print("  —— 过一拍：只清那句之后几秒内新出现的")
    t0 = 2000.0
    st = angel({U1: t0 + 1 + 600, U2: t0 - 100 + 600, U3: t0 + 30 + 600})
    d = st.angel_context.silenced_until
    n = am.clear_silence(st, "napcat", GID, since=t0, window=5, now=t0 + 1.5)
    check(n == 1 and U1 not in d, "群管那句之后 1 秒它又静了（到期 − 600 秒 = 那句之后）→ 清", (n, d))
    check(U2 in d, "那句之前就有的（推出来是 100 秒前静的）→ 过一拍那次不碰（那句那一下早就清过了）", d)
    check(U3 in d, "那句之后 30 秒才静的（别人后来真心说的掌嘴）→ 不碰", d)
    st = angel({U1: t0 + 2 + 900}, dur=900)
    check(am.clear_silence(st, "napcat", GID, since=t0, window=5, now=t0 + 4) == 1, "按它这个会话自己的静默时长推（900 秒）")
    st = angel({U1: t0 + 2 + 600})
    st.config_manager.dur_boom = True
    check(am.clear_silence(st, "napcat", GID, since=t0, window=5, now=t0 + 4) == 1, "读不到静默时长：还在那句之后 5 秒内 → 清")
    st = angel({U1: t0 + 20 + 600})
    st.config_manager.dur_boom = True
    check(am.clear_silence(st, "napcat", GID, since=t0, window=5, now=t0 + 20) == 0, "读不到静默时长、已经过了 5 秒（这一拍来晚了）→ 不碰")

    print("  —— 结构对不上 / 没装：什么都不做、不报错；只清不设")
    weird = [None, types.SimpleNamespace(), types.SimpleNamespace(angel_context=None),
             types.SimpleNamespace(angel_context=types.SimpleNamespace(silenced_until=[U1])),
             types.SimpleNamespace(angel_context=types.SimpleNamespace(silenced_until="x")), 42]
    ok = True
    for w in weird:
        try:
            ok = ok and am.clear_silence(w, "napcat", GID) == 0 and am.slap_words(w, U1) is None
        except Exception as e:  # noqa: BLE001
            ok = False
            print("     ", repr(e))
    check(ok, "没装（None）、没有 angel_context、silenced_until 不是 dict、乱七八糟的东西 → 0 / None，不抛")

    class Boom(dict):
        def pop(self, *a):
            raise RuntimeError("坏了")

    st = types.SimpleNamespace(angel_context=types.SimpleNamespace(silenced_until=Boom({U1: 9e9})), config_manager=Cm())
    check(am.clear_silence(st, "napcat", GID, now=1) == 0, "它的 dict 自己报错 → 吞掉，返回 0")
    md = types.SimpleNamespace(activated=True, star_cls=angel({U1: 9e9}))
    check(am.clear_silence(md, "napcat", GID, now=1) == 1, "给的是 StarMetadata（star_cls 包着）也认")
    st = angel({U1: 5000.0, OTHER[0]: 5000.0})
    d = st.angel_context.silenced_until
    keys0 = set(d)
    for _ in range(3):
        am.clear_silence(st, "napcat", GID, now=1)
        am.clear_silence(st, "napcat", GID, since=1, now=2)
    check(set(d) <= keys0 and d.get(OTHER[0]) == 5000.0 and not st.config_manager.writes, "只清不设：没往 silenced_until 加过东西、没改过别的值、没写它的配置")

    print("  —— 读它的掌嘴词（体检用）")
    check(am.slap_words(angel(slap="闭嘴|别说了 | |"), U1) == ["闭嘴", "别说了"], "「闭嘴|别说了 | |」→ [闭嘴, 别说了]")
    check(am.slap_words(angel(slap=""), U1) == [] and am.slap_words(angel(slap=None), U1) == [], "清空了（关了掌嘴）→ []")
    check(am.slap_words(angel(slap=["闭嘴", " 住口 "]), U1) == ["闭嘴", "住口"], "以后改成列表也认")
    check(am.slap_words(angel(slap=3), U1) is None, "类型对不上 → None")
    st = angel()
    am.slap_words(st, U2)
    check(st.config_manager.asked == [U2], "按会话读（for_chat(umo)：它有按群的模板覆盖）")
    check(am.slap_hit(["闭嘴"], "不用再闭嘴了") and am.slap_hit(["闭嘴"], "", "可以不闭嘴了") and not am.slap_hit(["闭嘴"], "可以说话了")
          and not am.slap_hit([], "闭嘴") and not am.slap_hit(None, "闭嘴"), "掌嘴词按子串比（「不用再闭嘴了」也算，跟它一样）")
    check(am.ANGEL == "astrbot_plugin_angel_heart", "插件名")


# ───────── B 走真 main.py ─────────
sys.path.insert(0, str(HERE))
import fake_astrbot as fa  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="ga_angelmute_"))
DATA = [TMP / "a"]
M, LOG, comp = fa.install(lambda: DATA[0])
fk = M.fk
GK = "napcat:" + GID
SHIFT = [0.0]
REAL_TIME = M.time.time


def ev(uid, text="", at_me=True, cmd=False, msg=None, group=GID):
    e = fa.FullEv(comp, uid, text, at_me=at_me, group=group, role=ROLES.get(uid, "member"), name=NAMES.get(uid, "某人"),
                  self_id=SELF, cmd=cmd)
    if msg is not None:
        e.message_str = e.message_obj.message_str = msg
    if cmd:
        e.is_at_or_wake_command = True
    return e


def plugin(star=None, d="x", activated=True):
    DATA[0] = TMP / d
    stars = {} if star is None else {M.ANGEL_HEART: types.SimpleNamespace(activated=activated, star_cls=star)}
    return M.FatfishGroupAdmin(fa.FlowCtx(stars=stars), {"names": ["小鱼"]})


def fill(st, now, *umos, ago=0.0):
    """模拟天使之心在 now − ago 的时候静了这几个会话（静 600 秒）"""
    for u in umos:
        st.angel_context.silenced_until[u] = now - ago + 600


async def section_b():
    print("\n[B 走真 main.py]")
    keep = M.ANGEL_LATER
    M.ANGEL_LATER = (0.05, 0.15)  # 测试里把「过一拍」缩短（真的是 1.5、4 秒）
    try:
        st = angel()
        d = st.angel_context.silenced_until
        p = plugin(st, d="b")
        now = M.time.time()
        await p.on_message(ev(OWNER, "安静点"))
        fill(st, now, U1, U2, U3, OTHER[0], ago=60)  # 有人说了「你闭嘴吧」静了共享的那个；开了会话隔离的小橙、老王自己说的静了自己那份
        e = ev(OWNER, "可以说话了")
        await p.on_message(e)
        check(p.store.mode(GK) is None and U1 not in d and U2 in d and U3 in d and OTHER[0] in d,
              "群主「可以说话了」（认出来的恢复）→ 我们恢复了，清掉本群共享的那个会话；小橙、老王自己选的（隔离会话）不动；别的群不动",
              sorted(d))
        texts = [x["text"] for x in p.store.log]
        check(any(t == f"{p.masker.gid(GID)} 群管恢复了 → 顺手清了天使之心在本群的静默（1 个会话）" for t in texts),
              "「最近发生的」（面板）和日志记一笔（打码）", texts[-2:])
        d.clear()
        await p.on_message(ev(OWNER, "安静点"))
        UO = f"napcat:GroupMessage:{OWNER}_{GID}"  # 开了会话隔离：群主自己的那份
        fill(st, M.time.time(), U1, UO, U2, ago=60)
        e = ev(OWNER, "可以说话了")
        e.unified_msg_origin = UO
        await p.on_message(e)
        check(p.store.mode(GK) is None and U1 not in d and UO not in d and U2 in d,
              "开了会话隔离、群主恢复：清共享的那个 + 他自己的那份；别的群友自己选的（小橙）不动", sorted(d))
        d.clear()
        fill(st, M.time.time(), U1)  # 「可以说话了」里没有它的掌嘴词：不会过一拍（这一条是别人刚说的掌嘴）
        await asyncio.sleep(0.3)
        check(U1 in d, "恢复那句里没有它的掌嘴词 → 不过一拍（别人紧接着真心说的掌嘴不碰）")
        d.pop(U1, None)

        print("  —— 恢复那句里有它的掌嘴词（「不用再闭嘴了」）：它排在我们后面，又静了 → 过一拍清掉")
        await p.on_message(ev(OWNER, "闭嘴"))
        t0 = M.time.time()
        e = ev(OWNER, "不用再闭嘴了")
        await p.on_message(e)
        check(p.store.mode(GK) is None, "群主「不用再闭嘴了」→ 我们恢复了")
        fill(st, M.time.time(), U1)  # 天使之心（-10）这时候才处理这一条：含「闭嘴」→ 又静 600 秒
        await asyncio.sleep(0.1)
        check(U1 not in d, "过一拍：它刚因为这一句又静的，清了", d)
        texts = [x["text"] for x in p.store.log]
        check(any("群管恢复的那句里有天使之心的掌嘴词 → 顺手清了天使之心在本群的静默（1 个会话）（它处理这句时又静了" in t for t in texts),
              "这一笔也记下来", texts[-2:])
        SHIFT[0] += 20
        fill(st, M.time.time(), U2)  # 20 秒后别人真心说的掌嘴
        await asyncio.sleep(0.2)
        check(U2 in d, "过一拍那几次只管那句之后几秒内的：20 秒后别人真心说的掌嘴不碰（晚了就不碰）", d)
        d.clear()

        print("  —— /说了算 解除、面板「解除」")
        await p.on_message(ev(OWNER, "安静点"))
        fill(st, M.time.time(), U1, U2, ago=30)
        r = p._cmd(ev(OWNER, at_me=False, cmd=True, msg="/说了算 解除"), "解除")
        check(r.startswith("好，恢复正常了") and U1 not in d and U2 in d,
              "群主 /说了算 解除 → 清了本群共享的那个（小橙自己隔离会话里选的不动）", (r, d))
        d.clear()
        await p.on_message(ev(OWNER, "安静点"))
        fill(st, M.time.time(), U1, ago=30)
        g = next(x for x in p.snapshot()["groups"] if x["show"] == p.masker.gid(GID))
        out = p._web_action({"op": "clear", "ref": g["ref"]})
        check(out["status"] == "ok" and p.store.mode(GK) is None and U1 not in d, "面板「解除」→ 清了（面板没有事件：按群号找会话）", (out.get("status"), d))
        fill(st, M.time.time(), U1, ago=30)
        r = p._cmd(ev(OWNER, at_me=False, cmd=True, msg="/说了算 解除"), "解除")
        check(r == "这个群本来就是正常的。" and U1 in d, "我们这边本来就正常（没真恢复什么）→ 不动它的（只在群管真恢复时动）", r)
        p.store.set_ban(GK, False, M.time.time() + 600, "", M.time.time())
        r = p._cmd(ev(OWNER, at_me=False, cmd=True, msg="/说了算 解除"), "解除")
        check("QQ 禁言的记录也清了" in r and U1 in d, "只清了 QQ 禁言的记录（没撤安静 / 静音）→ 也不动它的", r)
        d.clear()

        print("  —— partial：群管理员撤自己加的那层")
        await p.on_message(ev(OWNER, "安静两小时"))
        await p.on_message(ev(ADMIN, "闭嘴"))
        fill(st, M.time.time(), U1, ago=10)
        e = ev(ADMIN, "可以说话了")
        await p.on_message(e)
        check((e.get_extra(M.EXTRA_ACK) or {}).get("kind") == "partial" and U1 not in d, "partial（回到群主的安静：@ 它的又能回了）→ 清")

        print("  —— 不清的")
        fill(st, M.time.time(), U1, ago=10)
        e = ev(ADMIN, "可以说话了")
        await p.on_message(e)
        check((e.get_extra(M.EXTRA_ACK) or {}).get("kind") == "denied" and U1 in d, "群管理员撤不掉群主那层（denied）→ 不清")
        e = ev(WANG, "可以说话了")
        await p.on_message(e)
        check(e.get_extra(M.EXTRA_NOT_ADMIN) and U1 in d, "普通群友说「可以说话了」→ 不算、不清")
        p._cmd(ev(OWNER, at_me=False, cmd=True, msg="/说了算 解除"), "解除")
        d.clear()
        p._cmd_resident(ev(OWNER, at_me=False, cmd=True, msg="/说了算 常驻 安静"), "安静")
        fill(st, M.time.time(), U1, ago=10)
        e = ev(OWNER, "可以说话了")
        await p.on_message(e)
        check((e.get_extra(M.EXTRA_ACK) or {}).get("kind") == "resident" and U1 in d, "只剩常驻档（「可以说话了」没撤掉什么）→ 不清")
        p._cmd_resident(ev(OWNER, at_me=False, cmd=True, msg="/说了算 常驻 取消"), "取消")
        check(not st.config_manager.writes, "从头到尾没改过它的配置")
        await p.terminate()

        print("  —— 配置关了「群管恢复时顺手清掉天使之心的静默」")
        DATA[0] = TMP / "off"
        q = M.FatfishGroupAdmin(fa.FlowCtx(stars={M.ANGEL_HEART: types.SimpleNamespace(activated=True, star_cls=st)}),
                                {"names": ["小鱼"], "angel_clear_on_restore": False})
        d.clear()
        await q.on_message(ev(OWNER, "安静点"))
        fill(st, M.time.time(), U1, ago=10)
        await q.on_message(ev(OWNER, "不用再闭嘴了"))
        r = q._cmd(ev(OWNER, at_me=False, cmd=True, msg="/说了算 解除"), "解除")
        await asyncio.sleep(0.2)
        check(q.store.mode(GK) is None and U1 in d and not st.config_manager.writes,
              "关了 → 我们照常恢复，它的静默一点不碰（恢复那一下、过一拍、/说了算 解除都不清）", (sorted(d), r))
        await q.terminate()

        print("  —— 没装 / 没开 / 结构对不上")
        LOG.clear()
        for star, act, why in [(None, True, "没装天使之心"), (angel({U1: 9e9}), False, "装了没开"),
                               (types.SimpleNamespace(config_manager=Cm()), True, "它改了结构（没有 angel_context）"),
                               (types.SimpleNamespace(angel_context=types.SimpleNamespace(silenced_until=None)), True, "silenced_until 没了")]:
            q = plugin(star, d="n" + why[:2], activated=act)
            await q.on_message(ev(OWNER, "闭嘴"))
            e = ev(OWNER, "不用再闭嘴了")
            await q.on_message(e)
            await asyncio.sleep(0.2)
            check(q.store.mode(GK) is None and not [s for lv, s in LOG.lines if lv in ("warning", "error")],
                  f"{why} → 我们照常恢复、什么都不做、不报错")
            if star is not None and not act:
                check(U1 in star.angel_context.silenced_until, "装了没开：它的静默不动")
            await q.terminate()
    finally:
        M.ANGEL_LATER = keep


async def main():
    M.time.time = lambda: REAL_TIME() + SHIFT[0]
    try:
        await section_b()
    finally:
        M.time.time = REAL_TIME


section_a()
try:
    asyncio.run(main())
finally:
    shutil.rmtree(TMP, ignore_errors=True)

print("\n[C 天使之心的收口（core/angel.py）照旧]")
angel_py = (ROOT / "core" / "angel.py").read_text(encoding="utf-8")
check("def release_angel(context, event, why=\"\")" in angel_py and "silenced_until" not in angel_py, "core/angel.py 没动（收口归它，清静默归 angel_mute）")
lines = [s for _, s in LOG.lines]
bad = [s for s in lines if re.search(r"\d{5,}", s) or any(n in s for n in NAMES.values())]
check(not bad, "日志：没有 5 位以上的数字、没有群友名字", bad[:3])

ok = sum(1 for c, _ in RES if c)
bad = [m for c, m in RES if not c]
print("\n" + "=" * 60 + f"\n  结果：{ok} 项过了" + (f"，{len(bad)} 项没过" if bad else "，全过"))
for m in bad:
    print("    -", m)
print("=" * 60)
sys.exit(1 if bad else 0)
