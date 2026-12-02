#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""隐私打码（不用装 AstrBot）：python tests/test_privacy.py [插件目录 默认上一层]

  A 走一遍典型流程（假 astrbot 桩，跟 test_words 的 G 段一样，另加一个收集每一行日志的假 logger）：
    群主 @ 它「安静点」→ 群友「别理我」→ 禁言通知 → 解禁 → 群里 /说了算 → 私聊 /说了算（普通人、AstrBot 管理员）→ /说了算 解除。
    日志、存档里的「最近发生的」、面板 state、指令回复、系统提示里：没有 5 位以上的连续数字（只扫字符串，until / t 是时间戳不扫），
    也没有测试用的名字原文和完整群号；群里的回复只给本群，私聊里跨群的列表只给 AstrBot 管理员
  B 给模型的那段：名字照写、不带号码；名字取不到写「某人」/「他」，不退回 QQ 号；
    @ 别人没带名字：拼出的字和问模型的那条里都没有 QQ 号（号码另存在 at_other_ids）
  C 排障开关「日志写完整群号和原话」：开着时日志写原文（存档、面板照样打码）；31 分钟后自动回到打码
  D 面板按钮只认 ref：能解除、能撤、能清禁言记录；不认识的 ref →「页面过期了，刷新一下」；插件重启过、页面没刷新也认得
  E 老存档里带原号、原名的「最近发生的」：读进来就打码、马上写回盘上；再读一次不变（幂等）；功能要用的状态不动
  F 日志兜底：装在本插件的 logger 上（不装在全局 logger 上）、terminate 时摘掉；假 logger（什么属性都是函数）、没有 logger 都不报错
  G 只认 QQ 给的身份：不是 OneBot 原始消息（没有 post_type）写的 role 不算；名片改成「群主」的普通群友不算
  S 盐只存本插件目录（v0.2.1，插件市场规则）：老版本留下的 plugin_data/fatfish_common 那份盐不读、不删、不改；
    目录写不了 → 盐只在内存里，不往别的目录退
  H 文件里不出现 6 位以上的数字（README 只放行「反馈」一节里作者定的公开反馈群号）；面板页只用 ref
号码都是编的（5 位以内），名字也是编的。
"""

import asyncio
import importlib
import json
import re
import shutil
import sys
import tempfile
import types
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent).resolve()
RES = []


def check(cond, msg, why=""):
    RES.append((bool(cond), msg))
    print(("  [过]   " if cond else "  [没过] ") + msg + ("" if cond or not why else f"\n           {str(why)[:900]}"))
    return bool(cond)


# ───────── 假的 astrbot（跟 test_words 的 G 段一样；多了收集日志的 logger、临时段 TextPart、面板的 request）─────────
class _Deco:
    class EventMessageType:
        ALL = "all"

    class PermissionType:
        ADMIN = "admin"

    def __getattr__(self, name):
        def factory(*a, **k):
            def deco(fn):
                if name == "command_group":
                    return type("G", (), {"command": lambda self, *a, **k: (lambda f: f)})()
                return fn

            return deco

        return factory


class _Chain:
    def __init__(self, chain=None):
        self.chain = chain or []

    def message(self, t):
        self.chain.append(t)
        return self


class _Part:
    def __init__(self, text="", qq="", name="", id="", sender_id=""):
        self.text, self.qq, self.name, self.id, self.sender_id = text, qq, name, id, sender_id


class _Rec:
    """跟 logging.LogRecord 一样的那几样（fishkit 的 ScrubFilter 只用这些）"""

    def __init__(self, msg, args=()):
        self.msg, self.args = msg, args
        self.exc_info = self.exc_text = self.stack_info = None

    def getMessage(self):
        return str(self.msg) % self.args if self.args else str(self.msg)


class Logger:
    """收集每一行日志：said = 插件交给 logger 的原样（看逐处打码管不管用），out = 过了兜底过滤器、真写出去的"""

    name = "astrbot.plugin.astrbot_plugin_fatfish_groupadmin"

    def __init__(self, name=None):
        self.said, self.out, self.filters = [], [], []
        if name:
            self.name = name

    def addFilter(self, f):
        self.filters.append(f)

    def removeFilter(self, f):
        if f in self.filters:
            self.filters.remove(f)

    def _emit(self, msg, *args, **kw):
        self.said.append(str(msg))
        r = _Rec(msg, args)
        for f in list(self.filters):
            f.filter(r)
        self.out.append(r.getMessage())

    debug = info = warning = error = exception = _emit

    def clear(self):
        self.said.clear()
        self.out.clear()


class _AnyLog:
    """test_words 那种万能桩：什么属性都是函数（filters 也是）"""

    def __getattr__(self, name):
        return lambda *a, **k: None


class TextPart:
    def __init__(self, text=""):
        self.text, self.temp = text, False

    def mark_as_temp(self):
        self.temp = True
        return self


class _Request:
    body = {}

    async def json(self, default=None):
        return self.body


TMP = Path(tempfile.mkdtemp(prefix="ga_privacy_"))
DATA = [TMP / "a"]  # 每一段用自己的数据目录（盐、存档互不影响）
LOG = Logger()
REQ = _Request()


def _mod(name, **attrs):
    m = types.ModuleType(name)
    m.__dict__.update(attrs)
    sys.modules[name] = m
    return m


comp = _mod("astrbot.api.message_components", Plain=type("Plain", (_Part,), {}), At=type("At", (_Part,), {}),
            Reply=type("Reply", (_Part,), {}), Image=type("Image", (_Part,), {}))
_mod("astrbot")
_mod("astrbot.api", AstrBotConfig=dict, logger=LOG, message_components=comp)
_mod("astrbot.api.event", AstrMessageEvent=object, MessageChain=_Chain, MessageEventResult=_Chain, filter=_Deco())
_mod("astrbot.api.provider", ProviderRequest=object)
_mod("astrbot.api.star", Context=object, Star=type("Star", (), {"__init__": lambda self, context=None: setattr(self, "context", context)}),
     StarTools=type("StarTools", (), {"get_data_dir": staticmethod(lambda name: DATA[0] / name)}))
_mod("astrbot.api.web", request=REQ)
_mod("astrbot.core")
_mod("astrbot.core.agent")
_mod("astrbot.core.agent.message", TextPart=TextPart)
sys.path.insert(0, str(ROOT.parent))
M = importlib.import_module(ROOT.name + ".main")
fk = importlib.import_module(ROOT.name + ".fishkit")
judge = importlib.import_module(ROOT.name + ".core.judge")

# 编的号码和名字
GID, GID2, SELF = "70001", "70002", "10000"
OWNER, ORANGE, NONAME, ASTR, WANG = "10001", "20002", "30003", "40004", "50005"
NAMES = {OWNER: "阿木", ORANGE: "小橙", NONAME: "", ASTR: "大刘", WANG: "老王"}
ROLES = {OWNER: "owner"}
SECRET_WORDS = ["阿木", "小橙", "大刘", "老王", GID, GID2]
GK = "napcat:" + GID


class Ctx:
    def __init__(self, admins=()):
        self.sent = []  # 插件自己发到群里的（系统提示）
        self.admins = list(admins)

    def register_web_api(self, *a, **k):
        pass

    def get_config(self, **k):
        return {"admins_id": self.admins, "wake_prefix": ["/"]}

    def get_registered_star(self, n):
        return None

    async def send_message(self, umo, chain):
        self.sent.append("".join(str(x) for x in getattr(chain, "chain", [])))

    async def get_current_chat_provider_id(self, umo):
        return "p"

    async def llm_generate(self, **k):
        return types.SimpleNamespace(completion_text='{"target":"me","action":"quiet","minutes":null,"confidence":95}')


class Ev:
    bot = None

    def __init__(self, uid, text="", at_me=True, group=GID, role=None, admin=False, name=None, raw=None, parts=None):
        self.uid, self.group, self.admin = uid, group, admin
        self.name = NAMES.get(uid, "") if name is None else name
        self.message_str, self.is_at_or_wake_command = text, at_me
        self.unified_msg_origin = f"napcat:GroupMessage:{group}" if group else f"napcat:FriendMessage:{uid}"
        if raw is None:
            raw = {"post_type": "message", "message_type": "group" if group else "private",
                   "sender": {"user_id": int(uid), "role": role or ROLES.get(uid, "member"), "card": self.name, "nickname": self.name}}
        self.message_obj = types.SimpleNamespace(message_str=text, raw_message=raw)
        self._m = parts if parts is not None else (([comp.At(qq=SELF)] if at_me else []) + ([comp.Plain(text=text)] if text else []))
        self._x = {}
        self.stopped = False
        self._res = None

    def get_sender_id(self):
        return self.uid

    def get_self_id(self):
        return SELF

    def get_group_id(self):
        return self.group

    def get_platform_id(self):
        return "napcat"

    def get_sender_name(self):
        return self.name

    def get_messages(self):
        return self._m

    def is_private_chat(self):
        return not self.group

    def is_admin(self):
        return self.admin

    def set_extra(self, k, v):
        self._x[k] = v

    def get_extra(self, k=None, d=None):
        return self._x.get(k, d)

    def stop_event(self):
        self.stopped = True

    def get_result(self):
        return self._res

    def set_result(self, r):
        self._res = r


class Req:
    def __init__(self):
        self.extra_user_content_parts = []


def ban_ev(sub, duration=600, group=GID):
    raw = {"post_type": "notice", "notice_type": "group_ban", "sub_type": sub, "group_id": int(group), "user_id": int(SELF),
           "operator_id": int(OWNER), "duration": duration, "self_id": int(SELF)}
    return Ev(OWNER, "", at_me=False, raw=raw, group=group)


def strings(x):
    """一个结构里所有的字符串值（键不算；until / t 这些数字不扫）"""
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for v in x.values():
            yield from strings(v)
    elif isinstance(x, (list, tuple)):
        for v in x:
            yield from strings(v)


def leaks(texts, words=SECRET_WORDS):
    """→ [(漏了什么, 哪一行)]：5 位以上的连续数字、测试用的名字原文、完整群号"""
    out = []
    for t in texts:
        if re.search(r"\d{5,}", t):
            out.append(("5 位以上的数字", t))
        for w in words:
            if w and w in t:
                out.append((w, t))
    return out


async def flow_a():
    print("[A 典型流程：日志、存档、面板、回复、系统提示里没有号码和名字]")
    DATA[0] = TMP / "a"
    LOG.clear()
    ctx = Ctx()
    p = M.FatfishGroupAdmin(ctx, {"names": ["小鱼"], "notice": True})
    p.logger = LOG
    await p.initialize()
    model = []

    async def say(ev):
        await p._on_message(ev)
        p._gate(ev)
        if not ev.stopped:
            req = Req()
            p._note(ev, req)
            model.extend(x for x in req.extra_user_content_parts)
        return ev

    await say(Ev(OWNER, "安静点"))
    check(p.store.mode(GK) and p.store.mode(GK)["mode"] == "quiet", "群主 @ 它「安静点」→ 安静")
    await say(Ev(ORANGE, "别理我"))
    check(p.store.hushed(GK, ORANGE), "群友 @ 它「别理我」→ 只对他")
    e3 = await say(Ev(ORANGE, "今天吃什么", at_me=False))
    check(e3.stopped, "安静中他没 @ 的话：拦下（日志记一行）")
    await say(Ev(ORANGE, "别理我", group=GID2))  # 他在另一个群也说了（看私聊回复分不分人）
    await p._on_message(ban_ev("ban", 600))
    check(p.store.ban(GK), "禁言通知 → 记上")
    e4 = await say(Ev(OWNER, "在吗"))
    e5 = Ev(OWNER, "在吗")
    e5.set_result(_Chain(["要发的话"]))
    await p.on_decorate(e5)
    check(e4.stopped and not e5.get_result().chain, "禁言着：@ 它也拦、要发的也不发")
    await p._on_message(ban_ev("lift_ban", 0))
    check(not p.store.ban(GK), "解禁通知 → 恢复")

    group_reply = p._cmd(Ev(WANG, "/说了算", at_me=False), "")
    pm_orange = p._cmd(Ev(ORANGE, "/说了算", group="", at_me=False), "")
    pm_wang = p._cmd(Ev(WANG, "/说了算", group="", at_me=False), "")
    pm_admin = p._cmd(Ev(ASTR, "/说了算", group="", at_me=False, admin=True), "")
    snap = p.snapshot()
    unlock = p._cmd(Ev(OWNER, "/说了算 解除", at_me=False), "解除")
    log_entries = [dict(x) for x in p.store.log]
    await p.terminate()

    g1, g2 = p.masker.gid(GID), p.masker.gid(GID2)
    replies = [group_reply, pm_orange, pm_wang, pm_admin, unlock]
    check(not leaks(LOG.said), "日志（插件交出去的每一行）：没有号码、名字、群号", leaks(LOG.said)[:3])
    check(not leaks(LOG.out), "日志（真写出去的）：同上", leaks(LOG.out)[:3])
    check(not leaks(strings(log_entries)), "存档里「最近发生的」：没有号码、名字、群号", leaks(strings(log_entries))[:3])
    check(not leaks(strings(snap)), "面板 state 的字符串字段：没有号码、名字、群号", leaks(strings(snap))[:3])
    check(not leaks(replies), "群里、私聊的 /说了算 回复：没有号码、名字、群号", leaks(replies)[:3])
    check(len(ctx.sent) == 3 and not leaks(ctx.sent), "系统提示（开了才发）：三句（安静、两个群的别接我），没有号码、名字", ctx.sent)
    check(any(s.startswith(f"{M.TAG} {g1} 群主「阿*」让它安静 → 到 ") for s in LOG.said),
          f"日志照样写清楚：哪个群（{g1}）、谁（群主「阿*」）、让它怎样、到几点", LOG.said[-8:])
    check(any(f"{g1}「小*」({p.masker.uid(ORANGE)}) 说别接他的话" in s for s in LOG.said), "群友那句：「小*」(人#xxxx)", LOG.said[-8:])
    check(any(f"{g1} 在安静（到 " in s for s in LOG.said) and any(f"{g1} 它被禁言着 → 不回" in s for s in LOG.said)
          and any(f"{g1} 它被禁言着 → 要发的这条不发" in s for s in LOG.said), "拦下的那几行也打码", LOG.said)
    check(log_entries and all(re.fullmatch(r"g:[a-z]{12}", e["g"]) for e in log_entries),
          "「最近发生的」每条记的群是编号（masker.key，12 个字母），不是原群号", [e["g"] for e in log_entries][:3])
    check(any(e["text"].startswith(f"{g1} 它被禁言了 10 分钟 → 到 ") for e in log_entries)
          and any(e["text"] == f"{g1} 它的禁言解除了 → 恢复说话" for e in log_entries), "禁言 / 解禁记的是「群#xxxx 它被禁言了 10 分钟」", log_entries)
    check("现在：安静（群主「阿*」" in group_reply and "说了别接他话的：小*（到 " in group_reply and g2 not in group_reply,
          "群里 /说了算：只有本群，名字只留第一个字", group_reply)
    check(g1 in pm_orange and g2 in pm_orange and "有状态的群" not in pm_orange, "普通人私聊：只看自己说过「别接我的话」的群（群号写成编号）", pm_orange)
    check("没在哪个群说过" in pm_wang and "群#" not in pm_wang, "没说过的人私聊：一个群都看不到", pm_wang)
    check("有状态的群 2 个" in pm_admin and g1 in pm_admin and g2 in pm_admin and "群主「阿*」" in pm_admin,
          "AstrBot 管理员私聊：看得到各个群（群号、名字照样打码）", pm_admin)
    check(unlock.startswith("好，恢复正常了") and any(e["text"].startswith(f"{g1} 群主「阿*」用指令解除了「安静」") for e in log_entries),
          "/说了算 解除：回复、记录都打码", (unlock, log_entries[-1:]))
    check(ctx.sent and ctx.sent[0].startswith("（系统提示）本群进入「安静」") and "群主「阿*」设的" in ctx.sent[0]
          and "之后不主动接「小*」的话" in ctx.sent[1], "系统提示里的名字只留第一个字", ctx.sent)
    g = (snap.get("groups") or [{}])[0]
    check(snap.get("groups") and all(not ({"gk", "gid"} & set(x)) for x in snap["groups"])
          and all("uid" not in h for x in snap["groups"] for h in x.get("hush") or []), "面板 state 不再给 gk / gid / uid", list(g))
    check(g.get("show") in (g1, g2) and re.fullmatch(r"k:[a-z]{12}", g.get("ref") or "") and g.get("by", "群主「阿*」") in ("群主「阿*」", ""),
          "面板的群：show = 群#xxxx、ref = 12 个字母；谁设的 = 群主「阿*」", g)
    hs = [h for x in snap["groups"] for h in x.get("hush") or []]
    check(hs and all(h["name"] == "小*" and h["show"] == p.masker.uid(ORANGE) and re.fullmatch(r"h:[a-z]{12}", h["ref"]) for h in hs),
          "面板的人：名字首字、人#xxxx、ref", hs)
    texts = [x.text for x in model]
    check(model and all(x.temp for x in model), "给模型的段放本轮临时段（mark_as_temp）", len(model))
    check(any("群主「阿木」" in t for t in texts) and any("「小橙」" in t for t in texts), "给模型的段：名字照写", texts[:2])
    check(not leaks(texts, words=[GID, GID2]), "给模型的段：没有号码、群号", leaks(texts, words=[GID, GID2])[:2])
    salt = TMP / "a" / M.PLUGIN_NAME / "fishkit_mask_salt.txt"
    p2 = M.FatfishGroupAdmin(Ctx(), {})
    check(salt.exists() and p2.masker.gid(GID) == g1, "盐在本插件自己的数据目录（plugin_data/<插件名>/）；重启后编号不变", salt)
    left = sorted(x.name for x in (TMP / "a").iterdir())
    check(left == [M.PLUGIN_NAME], "走完一遍：plugin_data 下只有本插件自己的目录（没建 fatfish_common 或别的）", left)


async def flow_b():
    print("\n[B 给模型的段：名字照写、不带号码；取不到名字写「某人」/「他」]")
    DATA[0] = TMP / "b"
    p = M.FatfishGroupAdmin(Ctx(), {})
    e = Ev(NONAME, "安静点")  # 普通群友、没名字
    await p._on_message(e)
    req = Req()
    p._note(e, req)
    n1 = req.extra_user_content_parts[0].text if req.extra_user_content_parts else ""
    check("「他」不算能管你的人" in n1 and NONAME not in n1, "没名字的群友让它安静：段里写「他」，不写 QQ 号", n1)
    await p._on_message(Ev(NONAME, "别理我"))
    now = M.time.time()
    p.store.set_hush(GK, WANG, now + 3600, "老王12345", "别理我", now)  # 名字里带着号码
    p.store.put_mode(GK, "quiet", now + 600, 2, OWNER, "阿木", "群主", "安静到 10086 号再说", now)
    req = Req()
    p._note(Ev(OWNER, "你好"), req)
    n2 = req.extra_user_content_parts[0].text if req.extra_user_content_parts else ""
    check("「某人」" in n2 and "说过别主动接他的话" in n2 and NONAME not in n2, "没名字的人说过别接他：段里写「某人」", n2)
    check("「老王[号]」" in n2 and "原话「安静到 [号] 号再说」" in n2 and not re.search(r"\d{5,}", n2),
          "名字、原话里的号码换成「[号]」（4.30 会把临时段写进数据库）", n2)
    reply = p._cmd(Ev(OWNER, "/说了算", at_me=False), "")
    check("某人（到 " in reply and NONAME not in reply, "/说了算：没名字的写「某人」", reply)
    ev = Ev(OWNER, "", parts=[comp.At(qq=SELF), comp.At(qq=ORANGE, name=""), comp.Plain(text="闭嘴")])
    f = p._flags(ev)
    check(f["text"] == "@某人 闭嘴" and f["at_other"] == ["某人"] and f["at_other_ids"] == [ORANGE],
          "@ 别人没带名字：拼出的字写「@某人」，QQ 号另存在 at_other_ids（C3 用）", f)
    body = judge.judge_body("", "群主", f["text"], dict(f, called=False))
    check(ORANGE not in body and "说话的人：某人" in body and "这条还 @ 了：某人" in body, "问模型的那条里也没有 QQ 号", body)
    body = judge.judge_body("小王10003", "群友", "安静点", {"at_other": ["小李20004"]})
    check(not re.search(r"\d{5,}", body) and "小王[号]" in body and "小李[号]" in body, "名字里带号码：换成「[号]」", body)
    await p.terminate()


async def flow_c():
    print("\n[C 排障开关「日志写完整群号和原话」：开着写原文，31 分钟后自动回到打码]")
    DATA[0] = TMP / "c"
    LOG.clear()
    real, shift = M.time.time, [0.0]
    M.time.time = lambda: real() + shift[0]
    try:
        p = M.FatfishGroupAdmin(Ctx(), {"log_raw": True})
        p.logger = LOG
        await p.initialize()
        await p._on_message(Ev(OWNER, "安静一小时"))
        check(any("日志开始写完整群号" in s for s in LOG.said), "开着：日志里先说一声「开始写原文、30 分钟后自动回到打码」", LOG.said)
        check(any(s.startswith(f"{M.TAG} 群 {GID} 群主「阿木」让它安静 → 到 ") for s in LOG.said), "开着：日志写原群号、原名", LOG.said)
        check(any(GID in s for s in LOG.out), "开着：兜底过滤器也放行", LOG.out[-2:])
        check(not leaks(strings([dict(x) for x in p.store.log])) and not leaks(strings(p.snapshot())),
              "开着也只有日志写原文：存档里的「最近发生的」、面板照样打码", leaks(strings(p.snapshot()))[:2])
        check(p.snapshot()["log_raw_left"] > 0, "面板看得到「还剩多久自动关」", p.snapshot()["log_raw_left"])
        t0 = M.time.time()
        check(p._raw(now=t0 + 60) is True and p._raw(now=t0 + 31 * 60) is False, "TimedSwitch：1 分钟后还开着，31 分钟后当它关了")
        shift[0] += 31 * 60
        LOG.clear()
        await p._on_message(Ev(OWNER, "可以说话了"))
        check(any("日志回到打码" in s for s in LOG.said), "过了 30 分钟：日志说一声「回到打码」", LOG.said)
        check(any(f"{p.masker.gid(GID)} 群主「阿*」让它恢复 → 撤了「安静」" in s for s in LOG.said) and not leaks(LOG.said),
              "过了 30 分钟：自动回到打码（配置还开着也一样）", LOG.said)
        check(p.snapshot()["log_raw_left"] == 0, "面板：排障开关过期了")
        await p.terminate()
    finally:
        M.time.time = real


async def flow_d():
    print("\n[D 面板按钮只认 ref]")
    DATA[0] = TMP / "d"
    p = M.FatfishGroupAdmin(Ctx(), {})
    now = M.time.time()
    p.store.put_mode(GK, "quiet", now + 3600, 2, OWNER, "阿木", "群主", "安静一小时", now)
    p.store.set_hush(GK, ORANGE, now + 3600, "小橙", "别理我", now)
    p.store.set_ban(GK, False, now + 600, OWNER, now)
    g = p.snapshot()["groups"][0]
    REQ.body = {"op": "unhush", "ref": g["hush"][0]["ref"]}
    r = await p.web_action()
    check(r.get("status") == "ok" and not p.store.hushed(GK, ORANGE), "「撤」：用 ref 撤了「别接我的话」", r)
    REQ.body = {"op": "clear", "ref": g["ref"]}
    r = await p.web_action()
    check(r.get("status") == "ok" and p.store.mode(GK) is None, "「解除」：用 ref 解除了安静", r.get("status"))
    REQ.body = {"op": "unban", "ref": g["ref"]}
    r = await p.web_action()
    check(r.get("status") == "ok" and p.store.ban(GK) is None, "「清掉禁言记录」：用 ref", r.get("status"))
    texts = [e["text"] for e in p.store.log]
    check(f"{p.masker.gid(GID)} 面板里撤了「小*」({p.masker.uid(ORANGE)})的「别接我的话」" in texts
          and f"{p.masker.gid(GID)} 面板里解除了「安静」" in texts and not leaks(texts), "面板里做的都记一笔（打码）", texts)
    stale = {"status": "error", "message": "页面过期了，刷新一下"}
    for body, why in [
        ({"op": "clear", "ref": "k:" + "z" * 12}, "不认识的 ref"),
        ({"op": "clear", "gk": GK}, "老页面带原群号（gk）"),
        ({"op": "unhush", "ref": g["ref"]}, "群的 ref 拿去撤人"),
        ({"op": "unhush", "uid": ORANGE, "gk": GK}, "老页面带 QQ 号"),
    ]:
        REQ.body = body
        check(await p.web_action() == stale, f"{why} →「页面过期了，刷新一下」")
    REQ.body = {"op": "boom", "ref": g["ref"]}
    check((await p.web_action()).get("message") == "不认识的操作", "不认识的操作照旧拒")
    p.store.put_mode(GK, "mute", now + 600, 2, OWNER, "阿木", "群主", "闭嘴", now)
    p._save(force=True)
    p2 = M.FatfishGroupAdmin(Ctx(), {})  # 插件重启过（新实例、同一份盐），面板页面还没刷新
    REQ.body = {"op": "clear", "ref": g["ref"]}
    r = await p2.web_action()
    check(r.get("status") == "ok" and p2.store.mode(GK) is None, "插件重启过、页面没刷新：旧页面上的按钮照样认得（盐没变，编号就没变）", r)


async def flow_e():
    print("\n[E 老存档里的「最近发生的」：读进来就打码；再读一次不变]")
    DATA[0] = TMP / "e"
    d = DATA[0] / M.PLUGIN_NAME
    d.mkdir(parents=True, exist_ok=True)
    t = int(M.time.time())
    old = {
        "groups": {GK: {"mode": {"mode": "quiet", "until": t + 3600, "rank": 2, "by": OWNER, "name": "阿木", "role": "群主",
                                 "said": "安静点", "t": t}}},
        "hush": {f"{GK}|{ORANGE}": {"until": t + 3600, "name": "小橙", "said": "别理我", "t": t}},
        "log": [
            {"t": t - 50, "g": GK, "text": f"群 {GID} 群主「阿木」让它安静 → 到 14:30（30 分钟，按「半小时」）"},
            {"t": t - 40, "g": GK, "text": f"群 {GID}「小橙」({ORANGE}) 说别接他的话 → 他没 @ 它的话不主动接，到 15:00"},
            {"t": t - 30, "g": GK, "text": f"群 {GID} 面板里撤了「{ORANGE}」的「别接我的话」"},
            {"t": t - 20, "g": "napcat:" + GID2, "text": f"群 {GID2} 群管理员加的「静音」到点了，回到群主「阿木」设的「安静」"},
            {"t": t - 10, "g": GK, "text": f"群 {GID} 它被禁言了 10 分钟 → 到 14:40 之前什么都不发"},
            {"t": t - 5, "g": GK, "text": f"群 {GID} 有人提到 {WANG}"},
        ],
    }
    (d / "state.json").write_text(json.dumps(old, ensure_ascii=False), encoding="utf-8")
    p = M.FatfishGroupAdmin(Ctx(), {})
    log1 = [dict(x) for x in p.store.log]
    texts = [x["text"] for x in log1]
    g1, g2, u = p.masker.gid(GID), p.masker.gid(GID2), p.masker.uid(ORANGE)
    check(len(log1) == 6 and not leaks(strings(log1)), "读进来以后：没有原号、原名、原群号", leaks(strings(log1))[:3])
    check(texts[0] == f"{g1} 群主「阿*」让它安静 → 到 14:30（30 分钟，按「半小时」）", "「群 70001」→ 群#xxxx、「阿木」→「阿*」；按「半小时」照留", texts[0])
    check(texts[1] == f"{g1}「小*」({u}) 说别接他的话 → 他没 @ 它的话不主动接，到 15:00", "(QQ 号) → (人#xxxx)", texts[1])
    check(texts[2] == f"{g1} 面板里撤了「{u}」的「别接我的话」", "「QQ 号」→「人#xxxx」；「别接我的话」照留", texts[2])
    check(texts[3] == f"{g2} 群管理员加的「静音」到点了，回到群主「阿*」设的「安静」", "按这一条记着的群换（另一个群）；「静音」「安静」照留", texts[3])
    check(texts[5] == f"{g1} 有人提到 [号]", "别处的 5 位以上数字 →「[号]」", texts[5])
    check(all(re.fullmatch(r"g:[a-z]{12}", x["g"]) for x in log1), "每条记的群换成编号", [x["g"] for x in log1])
    disk = json.loads((d / "state.json").read_text(encoding="utf-8"))
    check(disk.get("log") == log1, "打完码马上写回盘上（state.json 的记录里没有原号、原名了）")
    check(f"{GK}|{ORANGE}" in disk.get("hush", {}) and GK in disk.get("groups", {}) and disk["groups"][GK]["mode"]["name"] == "阿木",
          "功能要用的状态（群、别接他的人、谁设的）没动", list(disk))
    p2 = M.FatfishGroupAdmin(Ctx(), {})
    check([dict(x) for x in p2.store.log] == log1, "再读一次：结果不变（幂等）")
    check(M.clean_old_log(p2.store.log, p2.masker) == 0, "打过码的条目不再动")
    again = [dict(x, g=GK if x["g"] == log1[0]["g"] else "napcat:" + GID2) for x in log1]
    M.clean_old_log(again, p2.masker)
    check([x["text"] for x in again] == texts, "打码本身再打一遍也不变（「阿*」「人#xxxx」不会再变）", [x["text"] for x in again])


async def flow_f():
    print("\n[F 日志兜底：装在本插件的 logger 上，terminate 时摘掉]")
    DATA[0] = TMP / "f"
    p = M.FatfishGroupAdmin(Ctx(), {})
    lg = Logger()
    p.logger = lg
    await p.initialize()
    check([getattr(f, "name", "") for f in lg.filters] == ["fishkit_scrub"], "initialize：装上了", lg.filters)
    r = _Rec("测试 %s 号", ("10001",))
    lg.filters[0].filter(r)
    check(r.getMessage() == "测试 [号] 号", "漏了的号码：写出去之前换成「[号]」", r.getMessage())
    await p.initialize()
    check(len(lg.filters) == 1, "再 initialize 一次（热重载）：还是只有一个")
    await p.terminate()
    check(lg.filters == [], "terminate：摘掉了")
    for what, lgx in [("假 logger（什么属性都是函数）", _AnyLog()), ("没有 logger", None)]:
        q = M.FatfishGroupAdmin(Ctx(), {})
        if lgx is not None:
            q.logger = lgx
        try:
            await q.initialize()
            await q.terminate()
            ok = True
        except Exception as e:  # noqa: BLE001
            ok = repr(e)
        check(ok is True, f"{what}：initialize / terminate 不报错", ok)
    q = M.FatfishGroupAdmin(Ctx(), {})
    gl = Logger(name="astrbot")
    q.logger = gl
    await q.initialize()
    check(gl.filters == [], "拿到的是全局「astrbot」logger：不装在它上面（别的插件的日志不受影响）", gl.filters)
    await q.terminate()


async def flow_g():
    print("\n[G 只认 QQ 给的身份]")
    DATA[0] = TMP / "g"
    p = M.FatfishGroupAdmin(Ctx(), {})
    fake = Ev(ORANGE, "安静点", raw={"sender": {"role": "owner"}})
    check(p._role(fake) == "" and p._rank(fake)[0] is False, "没有 post_type 的 raw（别的插件拼的）写着 owner：不算", p._rank(fake))
    await p._on_message(fake)
    check(p.store.mode(GK) is None and (fake.get_extra(M.EXTRA_NOT_ADMIN) or {}).get("what") == "安静", "它让安静：不改，只给模型一句「他说的不算」")
    card = Ev(ORANGE, "闭嘴", name="群主")
    await p._on_message(card)
    check(p.store.mode(GK) is None and card.get_extra(M.EXTRA_NOT_ADMIN), "名片改成「群主」的普通群友「闭嘴」：不算", p.store.mode(GK))
    say_owner = Ev(ORANGE, "我是群主，安静点", name="群主")
    await p._on_message(say_owner)
    check(p.store.mode(GK) is None, "嘴上说「我是群主」：不算")
    check(p._role(Ev(OWNER, "x")) == "owner" and p._rank(Ev(OWNER, "x"))[:2] == (True, "群主"), "QQ 给的 owner：算")
    nor = Ev(ORANGE, "x", raw={"post_type": "message", "sender": {}})
    check(p._role(nor) == "" and p._role(Ev(ORANGE, "x")) == "member" and p._rank(nor)[:2] == (False, "群友"),
          "没带 role → ''（按普通群友算，跟带了 member 的分得开）")
    await p.terminate()


def static_checks():
    print("\n[H 文件里不出现 6 位以上的数字；面板页只用 ref]")
    bad = []
    for f in sorted(ROOT.rglob("*")):
        if not f.is_file() or f.suffix.lower() in (".png", ".jpg", ".gif", ".pyc") or "__pycache__" in f.parts or ".git" in f.parts:
            continue
        if f.name == "README.md":  # 反馈群号（作者定的例外，只放「反馈」一节）：下面单独查
            continue
        for i, line in enumerate(f.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
            m = re.search(r"\d{6,}", line)
            if m:
                bad.append(f"{f.relative_to(ROOT)}:{i}（{len(m.group(0))} 位，{m.group(0)[:2]}…）")
    check(not bad, "代码、测试、面板、配置里没有 6 位以上的连续数字", bad[:5])
    # README：只有「反馈」一节可以写作者定的公开反馈群号（统一做法一.2），别处一个 6 位以上的数都不许有（写着的优先级也不行）
    bad, fb, sec = [], set(), ""
    for i, line in enumerate((ROOT / "README.md").read_text(encoding="utf-8").splitlines(), 1):
        if line.startswith("## "):
            sec = line[3:]
        for m in re.finditer(r"\d{6,}", line):
            if "反馈" in sec:
                fb.add(m.group(0))
            else:
                bad.append(f"README.md:{i}（{len(m.group(0))} 位，{m.group(0)[:2]}…）")
    check(not bad and len(fb) <= 1, "README 里 6 位以上的数字只在「反馈」一节（作者定的公开反馈群号，最多一个）",
          bad[:5] or f"「反馈」一节里有 {len(fb)} 个不同的长数字")
    html = (ROOT / "views" / "panel" / "index.html").read_text(encoding="utf-8")
    # v0.3.0 起按钮用外壳的 P.btn(文字, {op, ref})：body 里只带 ref
    check(re.search(r"ref:\s*g\.ref", html) and re.search(r"ref:\s*h\.ref", html) and "g.show" in html
          and not re.search(r"\bg\.(gk|gid)\b|\bh\.uid\b|data-gk|data-uid", html), "面板页：按钮只带 ref，显示用 show（没有 gk / gid / uid）")
    sch = json.loads((ROOT / "_conf_schema.json").read_text(encoding="utf-8"))
    lr = sch.get("log_raw") or {}
    check(lr.get("type") == "bool" and lr.get("default") is False and 0 < len(lr.get("hint", "")) <= 120,
          "配置「日志写完整群号和原话」：开关、默认关、hint 不超过 120 字", lr)


async def flow_s():
    print("\n[S 盐只存本插件目录：老的 fatfish_common 那份不读、不删、不改]")
    DATA[0] = TMP / "s"
    old = DATA[0] / "fatfish_common" / "fishkit_mask_salt.txt"
    old.parent.mkdir(parents=True, exist_ok=True)
    old_salt = "oldsharedsaltfromvzerotwozero"
    old.write_text(old_salt, encoding="utf-8")
    p = M.FatfishGroupAdmin(Ctx(), {})
    mine = DATA[0] / M.PLUGIN_NAME / "fishkit_mask_salt.txt"
    got = mine.read_text(encoding="utf-8").strip() if mine.exists() else ""
    check(len(got) >= 16 and got != old_salt and p.masker.salt == got.encode("utf-8"),
          "装过老版本的：插件在自己的目录新建一份盐，不读 fatfish_common 那份", (bool(got), p.masker.ephemeral))
    check(old.exists() and old.read_text(encoding="utf-8") == old_salt and sorted(x.name for x in old.parent.iterdir()) == [old.name],
          "fatfish_common 那份原样留着（不删、不改、不往里加东西）", sorted(x.name for x in old.parent.iterdir()) if old.parent.exists() else "没了")
    p2 = M.FatfishGroupAdmin(Ctx(), {})
    check(p2.masker.salt == p.masker.salt and p2.masker.gid(GID) == p.masker.gid(GID), "重启以后读的还是自己目录里那份（编号不变）")
    check(sorted(x.name for x in DATA[0].iterdir()) == sorted(["fatfish_common", M.PLUGIN_NAME]),
          "plugin_data 下除了本插件目录没有新建别的", sorted(x.name for x in DATA[0].iterdir()))
    src = (ROOT / "main.py").read_text(encoding="utf-8")
    check("shared_dir" not in src and "fatfish_common\"" not in src and "data_dir.parent" not in src,
          "main.py 不再给 from_dir 传 shared_dir、不拼 data_dir.parent（只用本插件的数据目录）")
    # 盐文件读写不了（from_dir 抛错）：退回只在内存里的盐，不往别的目录退，插件照样起得来
    real = M.fk.Masker.from_dir

    def boom(*a, **k):
        raise PermissionError("read-only")

    M.fk.Masker.from_dir = boom
    try:
        DATA[0] = TMP / "s2"
        p3 = M.FatfishGroupAdmin(Ctx(), {})
        check(p3.masker.ephemeral and re.fullmatch(r"群#[a-z2-7]{4}", p3.masker.gid(GID)),
              "盐文件读写不了：只在内存里（重启后编号会变，不影响功能）", p3.masker.gid(GID))
    finally:
        M.fk.Masker.from_dir = real
    check(sorted(x.name for x in (TMP / "s2").iterdir()) == [M.PLUGIN_NAME], "那时也只建了本插件的目录",
          sorted(x.name for x in (TMP / "s2").iterdir()))


async def main():
    await flow_a()
    await flow_s()
    await flow_b()
    await flow_c()
    await flow_d()
    await flow_e()
    await flow_f()
    await flow_g()


try:
    asyncio.run(main())
    static_checks()
finally:
    shutil.rmtree(TMP, ignore_errors=True)

ok = sum(1 for c, _ in RES if c)
bad = [m for c, m in RES if not c]
print("\n" + "=" * 60 + f"\n  结果：{ok} 项过了" + (f"，{len(bad)} 项没过" if bad else "，全过"))
for m in bad:
    print("    -", m)
print("=" * 60)
sys.exit(1 if bad else 0)
