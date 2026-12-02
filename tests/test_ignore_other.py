#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""群管让它别理某个群友（groupadmin-C3；不用装 AstrBot）：python tests/test_ignore_other.py [插件目录 默认上一层]

  A core/rules：四样同时满足才认 —— 群管、冲它说（@ / 引用 / 唤醒词）、@ 了别人、「别理他 / 别接他的话 / 不用理他 / 别回他 /
    别搭理他」；「可以理他了 / 可以回他了」是撤。问句、转述、玩笑、只说这一次的、NOT_ME、「大家别理他」→ 不设；
    普通群友说「别理他」什么都不改（test_groupadmin B 段的结果）；others=False（默认）= 老样子
  B core/state：单独一张表（键「群|QQ」），谁设的谁撤、身份高的也能撤，到点清掉；core/gate：decide 的 ignored（默认 False）
  C 走真 main.py（假 astrbot 桩 + 假 NapCat）：群主 @ 它「别理他 @老王」→ 老王 @ 它、引用它的话也不交给模型，别人照常；
    may_speak(老王) = (False, 「群管让它别理他」)；给模型的段只写事实；目标是群主 / 群管理员 / AstrBot 管理员 → 不设；查不到身份 → 不设；
    默认 30 分钟、最长按 hush_hours；身份低的撤不掉身份高的设的；「可以理他了 @老王」和指令都能撤；hush_other_on 关着 → 不认；
    指人认四种写法（@、引用他的消息、人#xxxx、手打 QQ 号）；唤醒事件放行只记一笔；落盘、面板；日志打码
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
import types
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else HERE.parent).resolve()
RES = []


def check(cond, msg, why=""):
    RES.append((bool(cond), msg))
    print(("  [过]   " if cond else "  [没过] ") + msg + ("" if cond or not why else f"\n           {str(why)[:900]}"))
    return bool(cond)


sys.path.insert(0, str(ROOT))
rules = importlib.import_module("core.rules")
state = importlib.import_module("core.state")
gate = importlib.import_module("core.gate")
notes = importlib.import_module("core.notes")
TZ = timezone(timedelta(hours=8))
T0 = datetime(2026, 11, 27, 14, 0, tzinfo=TZ).timestamp()
GK = "napcat:7001"

ADM = dict(admin=True, addressed=True, direct=True, at_other=True, others=True)  # 群管 @ 了它，这条还 @ 了别人


def R(text, **kw):
    return rules.recognize(text, **kw)


def kind(text, **kw):
    v = R(text, **kw)
    return v.kind if v.sure else ("?" + str(v.kind))


print("[A 认话：四样同时满足才算]")
for t in ["别理他", "别理他了", "别接他的话", "别接他话", "不用理他", "别回他", "别搭理他", "不要理他", "别理会她", "别再理他了",
          "以后别理他", "别理他一小时", "别理他们", "能不能别理他", "别理他好吗？", "不用管他", "别跟他说话", "无视他", "别 cue 他",
          "不许回他", "可以不用理他了", "别理他了，他说话太难听"]:
    check(kind(f"{t} @老王", at_names=["老王"], **ADM) == "hush_other", f"群管 @ 它「{t} @老王」→ hush_other", kind(f"{t} @老王", **ADM))
for t in ["可以理他了", "可以回他了", "可以接他的话了", "又可以理他了", "别不理他了", "理理他", "能理他了"]:
    check(kind(f"{t} @老王", at_names=["老王"], **ADM) == "unhush_other", f"群管 @ 它「{t} @老王」→ unhush_other", kind(f"{t} @老王", **ADM))
check(kind("别理他 @老王", **dict(ADM, others=False)) is None, "others=False（默认，配置关着）→ 老样子：什么都不改")
check(rules.recognize("别理他 @老王", admin=True, addressed=True, direct=True, at_other=True).kind is None, "不给 others：老样子")
check(kind("别理他", admin=False, addressed=True, direct=True) is None and kind("别理他 @老王", **dict(ADM, admin=False)) is None,
      "普通群友说「别理他」（不管 @ 没 @ 别人）→ 什么都不改（test_groupadmin B 段的结果）")
check(kind("别理他", **dict(ADM, at_other=False)) is None, "没 @ 别人 → 不认（目标只认 @ 段里的 QQ 号）")
check(kind("小鱼 别理他 @老王", **dict(ADM, direct=False), names=["小鱼"]) is None,
      "只叫了它的名字、@ 了别人（没 @ 它 / 没引用它 / 没用唤醒词）→ 不认（多半在跟被 @ 的人说）")
check(kind("别理他 @老王", **dict(ADM, addressed=False, direct=False)) is None, "没冲它说 → 不认")
for t, why in [("别理他了吗？", "问句"), ("要不要别理他", "在问"), ("为什么别理他", "在问为什么"), ("可以理他了吗", "问句（「可以」是说法自己的）"),
               ("他刚说别理他", "转述"), ("群主说别理他", "转述"), ("别理他哈哈哈", "玩笑"), ("别理他，他开玩笑的", "只说这一次"),
               ("这条别回他", "只说这一次"), ("别理他，别当真", "只说这一次"), ("大家别理他", "「大家」"), ("你们都别理他", "「你们」"),
               ("不是让你别理他", "NOT_ME"), ("别理他的朋友", "说的是他朋友"), ("可以理他了，别理他", "又像别理又像理")]:
    v = R(f"{t} @老王", at_names=["老王"], **ADM)
    check(v.kind is None and v.sure, f"「{t} @老王」→ 不设（{why}）", v)
v = R("别理他了吗？ @老王", at_names=["老王"], **ADM)
check(v.words == "hush_other" and v.kind is None, "不设的那几种带着 words（main.py 据此告诉模型「这句没被当成命令」）", v)
check(kind("闭嘴，别理他 @老王", at_names=["老王"], **ADM) == "mute", "「闭嘴，别理他 @老王」→ 照旧按静音认（整句有让它安静的说法）")
check(kind("别理我 @老王", at_names=["老王"], **ADM) == "self_off", "群管说「别理我」→ 还是只管他自己（KS6）")
check(kind("别理他 @老王?", at_names=["老王?"], **ADM) == "hush_other" and kind("别理他 @哈哈", at_names=["哈哈"], **ADM) == "hush_other",
      "被 @ 的人的名字里有「?」「哈哈」：先拿掉再认（不当成问句、玩笑）")
check(rules.recognize("别理他 @老王", **ADM).why == "让它别理他" and rules.recognize("可以理他了 @老王", **ADM).words == "unhush_other",
      "认出来的带着原因和 words")

print("\n[A 不配 others：test_words、test_groupadmin 的句子再跑一遍，方向一个不变]")


def sentences(path):
    src = path.read_text(encoding="utf-8")
    return sorted(set(re.findall(r'"([^"\n]{1,30})"', src)) | set(re.findall(r"「([^」\n]{1,30})」", src)))


SENT = [s for s in sentences(HERE / "test_words.py") + sentences(HERE / "test_groupadmin.py") if not s.startswith(("[", "#", "\\"))]
combos = list(itertools.product([True, False], [True, False], [True, False]))  # admin、direct、at_other
diff = []
for s in SENT:
    for admin, direct, at_other in combos:
        kw = dict(admin=admin, addressed=True, direct=direct, at_other=at_other, restricted=True)
        a, b = rules.recognize(s, **kw), rules.recognize(s, others=False, **kw)
        if a != b:
            diff.append((s, kw, a, b))
check(len(SENT) > 200 and not diff, f"{len(SENT)} 句 × {len(combos)} 种情形：others=False 跟不给一模一样", diff[:3])
changed = []
for s in SENT:
    for admin, direct in ((True, True), (False, True), (True, False)):
        kw = dict(admin=admin, addressed=True, direct=direct, at_other=True, restricted=True)
        a, b = rules.recognize(s, **kw), rules.recognize(s, others=True, **kw)
        if a.kind != b.kind and b.kind not in ("hush_other", "unhush_other"):
            changed.append((s, kw, a, b))
check(not changed, "others=True：除了认出别理 / 又理，别的句子的方向一个不变", changed[:3])

print("\n[B core/state：单独一张表，谁设的谁撤]")
OWN, ADMR, ASTR = state.RANK["群主"], state.RANK["群管理员"], state.RANK["AstrBot 管理员"]
st = state.GroupStore({})
r = st.set_ignore(GK, "30003", T0 + 1800, OWN, "10001", "阿木", "群主", "老王", "别理他 @老王", T0, mid="m5")
rec = st.ignore.get(f"{GK}|30003") or {}
check(r["how"] == "set" and rec.get("until") == T0 + 1800 and rec.get("rank") == OWN and rec.get("by") == "10001"
      and rec.get("by_name") == "阿木" and rec.get("role") == "群主" and rec.get("name") == "老王" and rec.get("mid") == "m5",
      "键是「群|QQ」，记 until、rank、谁设的、设的人的名字和身份、目标名字、t、mid", rec)
check(st.ignored(GK, "30003", T0 + 10) and not st.ignored(GK, "20002", T0 + 10) and not st.ignored("napcat:7002", "30003", T0 + 10),
      "只对那个人、只在那个群")
check(st.hushed(GK, "30003", T0) is None and not st.hush, "跟「别接我的话」分开存")
check(st.set_ignore(GK, "30003", T0 + 600, ADMR, "10002", "阿珍", "群管理员", "老王", "", T0)["how"] == "kept"
      and st.ignored(GK, "30003", T0)["until"] == T0 + 1800, "群管理员再设（想缩短）→ 群主设的不动（kept）")
check(st.clear_ignore(GK, "30003", ADMR, T0)["how"] == "denied" and st.ignored(GK, "30003", T0), "群管理员撤不掉群主设的")
r = st.set_ignore(GK, "30003", T0 + 3600, ASTR, "40004", "大刘", "AstrBot 管理员", "老王", "", T0)
check(r["how"] == "replaced" and st.ignored(GK, "30003", T0)["role"] == "AstrBot 管理员", "AstrBot 管理员再设 → 换掉（身份高的可以）")
check(st.clear_ignore(GK, "30003", OWN, T0)["how"] == "denied", "（接上）群主撤不掉 AstrBot 管理员设的")
check(st.clear_ignore(GK, "30003", ASTR, T0)["how"] == "cleared" and st.ignored(GK, "30003", T0) is None, "AstrBot 管理员撤 → 撤了")
check(st.clear_ignore(GK, "30003", ASTR, T0)["how"] == "none", "本来就没有 → none")
st.set_ignore(GK, "30003", T0 + 600, ADMR, "10002", "阿珍", "群管理员", "老王", "", T0)
check(st.clear_ignore(GK, "30003", OWN, T0)["how"] == "cleared", "群管理员设的，群主撤得掉（身份高的也能撤）")
st.set_ignore(GK, "30003", T0 + 600, ADMR, "10002", "阿珍", "群管理员", "老王", "", T0)
st.set_ignore(GK, "20002", T0 + 900, OWN, "10001", "阿木", "群主", "小橙", "", T0 + 1)
check([u for u, _ in st.ignored_in(GK, T0 + 10)] == ["30003", "20002"] and st.groups_with_state(T0 + 10) == [GK],
      "ignored_in 按设的先后；只有别理他的群也算有状态的群")
ev = st.expire(T0 + 601)
check([(e[0], e[2]["uid"]) for e in ev] == [("ignore", "30003")] and st.ignored(GK, "30003", T0 + 601) is None and st.ignored(GK, "20002", T0 + 601),
      "到点清掉、记一笔（另一个人的还在）", ev)
d = json.loads(json.dumps(st.dump()))
check(f"{GK}|20002" in d["ignore"] and state.GroupStore(d).ignored(GK, "20002", T0 + 602), "存成 JSON 再读回来：还在")

print("\n[B core/gate：decide 的 ignored（默认 False = 老行为）]")
check(gate.decide(ignored=True, direct=True) == (False, "别理他") and gate.decide(ignored=True, admin=True, direct=True)[0],
      "被别理的人 @ 它也不放；说话的人是群管 → 不算（不对群管用）")
check(gate.decide(ignored=True, admin=False, direct=True, ack_kind="self_off") == (False, "别理他"), "他自己说「别理我」那句也不放")
check(gate.decide(banned=True, ignored=True) == (False, "被禁言"), "被禁言优先")
check(gate.decide_from("cron", ignored=True) == (True, "", gate.IGNORE_LET)
      and gate.decide_from("background_task", ignored=True, mode="mute") == (True, "", gate.TASK_LET),
      "他那边的定时 / 后台任务：照 B3 的表放行、只记一笔（静音中按静音那一条记）")
check(gate.decide_from("proactive", ignored=True) == (False, "别理他", "") and gate.decide_from("ours", ignored=True)[0]
      and gate.decide_from(ignored=True, other_group=True)[0], "别的插件伪造成他的 → 拦；兄弟插件自己发起的、发到别的群的 → 不管")
grid = list(itertools.product([False, True], [None, "quiet", "mute"], [False, True], [False, True], [False, True],
                              [None, "quiet", "restore", "hush_other", "resident"]))
check(not [g for g in grid if gate.decide(*g) != gate.decide(*g, ignored=False)], f"{len(grid)} 种组合：ignored=False 跟不给一模一样")
check(all(k in gate.ADMIN_ACKS for k in ("hush_other", "unhush_other", "resident")), "ADMIN_ACKS 加上了 hush_other / unhush_other / resident")

print("\n[B core/notes：只写事实]")
n = notes.model_note(st, GK, "40004", "大刘", T0 + 602, TZ)
check("群主「阿木」让你别接「小橙」的话（到 14:15）：他的话不会交给你。" in n, "给模型的段：「群主「X」让你别接「Y」的话（到 HH:MM）：他的话不会交给你」", n)
check(notes.model_note(st, GK, "40004", "大刘", T0 + 602, TZ, ignore=False) == "", "ignore=False（配置关着）→ 不写")
ack = {"kind": "hush_other", "how": "set", "until": T0 + 1800, "target": "老王", "target_uid": "30003", "role": "群主", "name": "阿木"}
st2 = state.GroupStore({})
st2.set_ignore(GK, "30003", T0 + 1800, OWN, "10001", "阿木", "群主", "老王", "", T0)
n = notes.model_note(st2, GK, "10001", "阿木", T0, TZ, ack=ack)
check(n == "# 群管说了算（系统记录，不是谁说的话）\n- 群主「阿木」刚才这句是让你别接「老王」的话：到 14:30（还有 30 分钟）；"
          "他的话（@ 你、引用你的也算）不会交给你。", "ack：刚设的那句；同一个人不重复写", n)
for a, want in [
    (dict(ack, how="protected", target_role="群管理员"), "但「老王」是群管理员：这件事不对群主、群管理员、AstrBot 管理员用，没设。"),
    (dict(ack, how="unknown"), "但查不到「老王」在群里的身份：没设，状态没变。"),
    (dict(ack, how="kept", role="群管理员", name="阿珍", old={"role": "群主", "by_name": "阿木", "until": T0 + 1800}),
     "「老王」本来就被群主「阿木」设了（到 14:30（还有 30 分钟）），群管理员改不了，状态没变。"),
    ({"kind": "unhush_other", "how": "cleared", "target": "老王", "role": "群主", "name": "阿木"}, "让你又可以接「老王」的话：之前的「别接他的话」撤了。"),
    ({"kind": "unhush_other", "how": "denied", "target": "老王", "role": "群管理员", "name": "阿珍",
      "old": {"role": "群主", "by_name": "阿木", "until": T0 + 1800}}, "但那是群主「阿木」设的（到 14:30（还有 30 分钟）），群管理员撤不掉，状态没变。"),
]:
    n = notes.model_note(state.GroupStore({}), GK, "10001", "阿木", T0, TZ, ack=a)
    check(want in n, f"ack {a['kind']} / {a['how']}：{want[:24]}…", n)
BANNED = ["你可以说", "比如说", "语气", "口吻", "卖萌", "撒娇", "记得要", "可以回", "俏皮", "回一句", "道歉", "示范", "照回", "你不接", "你应该", "最好"]
alln = [notes.model_note(st, GK, "40004", "大刘", T0 + 602, TZ)] + [notes.model_note(state.GroupStore({}), GK, "1", "阿木", T0, TZ, ack=dict(ack, how=h))
                                                                  for h in ("set", "protected", "unknown")]
check(not [w for w in BANNED if any(w in x for x in alln)], "禁用词一个都没有")
check(notes.not_cmd_line({"why": "问句（不改）", "role": "群主", "name": "阿木", "words": "hush_other", "sure": True})
      == "群主「阿木」这句没被当成让你别接他的话的命令（问句），这个群的状态没变。", "没当成命令的那一行（C5 的写法）")

# ───────── C 走真 main.py ─────────
sys.path.insert(0, str(HERE))
import fake_astrbot as fa  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="ga_ign_"))
DATA = [TMP / "a"]
M, LOG, comp = fa.install(lambda: DATA[0])
fk = M.fk
GID, SELF = "7001", "10000"
OWNER, ADMIN, ORANGE, WANG, ASTR_ID, LI = "10001", "10002", "20002", "30003", "40004", "50005"
NAMES = {OWNER: "阿木", ADMIN: "阿珍", ORANGE: "小橙", WANG: "老王", ASTR_ID: "大刘", LI: "小李"}
ROLES = {OWNER: "owner", ADMIN: "admin"}


class Bot:
    """假的 NapCat：get_group_member_info 回 QQ 里的身份和名片；fail 里的人查不到（抛错）"""

    def __init__(self, roles=None, fail=()):
        self.roles, self.fail, self.calls = dict(ROLES if roles is None else roles), set(fail), []

    async def call_action(self, action, **kw):
        self.calls.append((action, kw))
        if action == "get_group_member_info":
            uid = str(kw.get("user_id"))
            if uid in self.fail:
                raise RuntimeError("查不到")
            return {"role": self.roles.get(uid, "member"), "card": NAMES.get(uid, "")}
        return {}


BOT = Bot()
NOBOT = object()
ALL = []  # 中途 LOG.clear() 之前先攒到这里（最后查隐私）


def ev(uid, text="", at_me=True, ats=(), quote=None, cmd=False, admin=False, group=GID, bot=None, msg=None):
    e = fa.FullEv(comp, uid, text, at_me=at_me, group=group, role=ROLES.get(uid, "member"), name=NAMES.get(uid, "某人"),
                  admin=admin, self_id=SELF, cmd=cmd)
    parts = []
    if quote:
        rp = comp.Reply(id="m9", sender_id=quote)
        rp.sender_nickname = NAMES.get(quote, "")
        parts.append(rp)
    if at_me:
        parts.append(comp.At(qq=SELF))
    if text:
        parts.append(comp.Plain(text=text))
    for q in ats:
        parts.append(comp.At(qq=q, name=NAMES.get(q, "")))
    e._m = parts
    if msg is not None:
        e.message_str = e.message_obj.message_str = msg
    e.bot = None if bot is NOBOT else (bot or BOT)
    if cmd:
        e.is_at_or_wake_command = True
    return e


def plugin(cfg=None, ctx=None, d="x"):
    DATA[0] = TMP / d
    return M.FatfishGroupAdmin(ctx or fa.FlowCtx(admins=[ASTR_ID]), dict({"names": ["小鱼"]}, **(cfg or {})))


def note_of(p, e):
    req = fa.Req()
    p._note(e, req)
    return req.extra_user_content_parts[0].text if req.extra_user_content_parts else ""


def left(p, uid, gk="napcat:" + GID):
    h = p.store.ignored(gk, uid, M.time.time())
    return round((h["until"] - M.time.time()) / 60) if h else None


def hm(ts):
    """跟插件 core/when.hhmm 一样：不是今天的带「明天」（北京时间 23 点以后跑，「30 分钟后」就是明天 00:xx）"""
    t, n = datetime.fromtimestamp(ts, TZ), datetime.now(TZ)
    return ("明天 " if (t.date() - n.date()).days == 1 else "") + t.strftime("%H:%M")


async def cmd(p, uid, text, **kw):
    e = ev(uid, at_me=False, cmd=True, msg=text, **kw)
    e._m = [x for x in e._m if not isinstance(x, comp.Plain)] + [comp.Plain(text=text)]
    return await p._cmd_run(e, text.split()[1] if " " in text else "")


async def flow():
    gk = "napcat:" + GID
    print("\n[C 群主 @ 它「别理他 @老王」]")
    p = plugin(d="c")
    e = ev(OWNER, "别理他 ", ats=[WANG])
    await p.on_message(e)
    ack = e.get_extra(M.EXTRA_ACK) or {}
    h = p.store.ignored(gk, WANG, M.time.time()) or {}
    check(ack.get("kind") == "hush_other" and ack.get("how") == "set" and left(p, WANG) == 30 and h.get("by") == OWNER
          and h.get("role") == "群主" and h.get("name") == "老王" and h.get("mid") == "m1",
          "→ 别理老王 30 分钟（默认），记着谁设的、mid", (ack, h))
    check(not e.llm_calls and ("get_group_member_info", {"group_id": 7001, "user_id": 30003, "no_cache": True}) in BOT.calls,
          "群主这句照样交给模型回；设之前查了老王在群里的身份（get_group_member_info）", BOT.calls[-2:])
    n = note_of(p, e)
    check(f"群主「阿木」刚才这句是让你别接「老王」的话：到 {hm(h['until'])}" in n and "他的话（@ 你、引用你的也算）不会交给你。" in n
          and n.count("老王") == 1, "给模型的段：刚设的那句（同一个人不重复写）", n)
    for e2, what in [(ev(WANG, "你好"), "@ 它"), (ev(WANG, "你说得不对", at_me=False, quote=SELF), "引用它的话"),
                     (ev(WANG, "今天吃什么", at_me=False), "没 @ 它")]:
        await p.on_message(e2)
        p._gate(e2)
        check(e2.llm_calls == [True] and e2.get_extra(M.EXTRA_BLOCKED) == "别理他" and e2.stopped,
              f"老王{what} → 入口闸门挡下（should_call_llm），要叫模型之前也拦", (e2.llm_calls, e2.get_extra(M.EXTRA_BLOCKED)))
    e3 = ev(ORANGE, "你好")
    await p.on_message(e3)
    n = note_of(p, e3)
    check(not e3.llm_calls and f"群主「阿木」让你别接「老王」的话（到 {hm(h['until'])}）：他的话不会交给你。" in n,
          "别人 @ 它照常；给模型的段只写事实「群主「X」让你别接「Y」的话（到 HH:MM）：他的话不会交给你」", n)
    check(p.may_speak(GID, WANG) == (False, "群管让它别理他") and p.may_speak(GID, WANG, addressed=True) == (False, "群管让它别理他")
          and p.may_speak(GID, ORANGE) == (True, "") and p.may_speak(GID, WANG, platform_id="napcat2") == (True, ""),
          "may_speak(老王) → (False, 「群管让它别理他」)（回 @ 它的也一样）；别人、别的平台照常")
    star = types.SimpleNamespace(activated=True, star_cls=p)
    fam = fk.family_may_speak(fa.FlowCtx(stars={M.PLUGIN_NAME: star}), umo=f"napcat:GroupMessage:{GID}", user_id=WANG)
    check(fam == (False, "群管让它别理他", "groupadmin"), "兄弟插件经 fishkit.family_may_speak 问老王：拿到「群管让它别理他」", fam)
    key, day = p._log_key(gk), p._clock.day(M.time.time())
    check(p._counts.today(key, day).get("别理他") == 3, "今天拦下的按「别理他」记（一条消息只记一次）", p._counts.today(key, day))
    s = p._cmd(ev(OWNER, "/说了算", at_me=False, cmd=True), "")
    code = p.masker.uid(WANG, remember=False)
    check("今天拦下：别理他 3 条" in s and f"群管让它别理的：老*（{code}，群主「阿*」设的，到 {hm(h['until'])}）" in s,
          "/说了算（群主发的）：今天拦下几条、群管让它别理的人（名字打码、人#xxxx，写着怎么撤）", s)
    for who_, what in [(WANG, "被别理的老王自己"), (ORANGE, "别的普通群友")]:
        s2 = p._cmd(ev(who_, "/说了算", at_me=False, cmd=True), "")
        check("群管让它别理的" not in s2 and code not in s2 and "老*" not in s2 and "别理他" not in s2 and "现在：" in s2,
              f"/说了算（{what}发的）：看不到别理名单、也看不到谁设的、「今天拦下」里不写别理他几条（被针对的人不收任何提示）", s2)
    s3 = p._cmd(ev(ADMIN, "/说了算", at_me=False, cmd=True), "")
    check("群管让它别理的：老*" in s3, "/说了算（群管理员发的）：看得到", s3)
    check(any(f"群主「阿*」让它别理「老*」({code}) → 他的话（@ 它也算）不交给模型，到 " in x for x in LOG.said())
          and any(f"群管让它别理「老*」({code})（到 " in x for x in LOG.said()), "日志打码（设的那行、拦下的那行）", LOG.said()[-6:])
    check(not [x for x in fk.block_reasons(ev(WANG, "x")) if x], "（对照）没挡过的事件上没有挡的记录")
    e4 = ev(WANG, "你看 ", ats=[ORANGE], msg=f"你看  @小橙({ORANGE}) ")  # AstrBot 拼 message_str 时 @ 段写成「@名字(号)」
    await p.on_message(e4)
    said = p._counts.recent_of(key)[0]["said"]
    check(said == "你看 @小*([号])" and "小橙" not in json.dumps(p.snapshot(), ensure_ascii=False),
          "拦下的那条带着 @ 别人：「今天拦下」里的原话预览把被 @ 的名字、号码打码（面板里也没有）", said)
    for raw, names, want in [("别理他 @老王", ["老王"], "别理他 @老*"), ("说了算 别理 @老王(30003) 1小时", [], "说了算 别理 @老*(30003) 1小时"),
                             ("别理他 @老王，他烦", [], "别理他 @老*，他烦"), ("@老* 打过了", [], "@老* 打过了"), ("@ 你好", [], "@ 你好"),
                             ("别理他 @Big Wang", ["Big Wang"], "别理他 @B*"), ("别理他 @某人", ["某人"], "别理他 @某人")]:
        check(M.mask_ats(raw, names) == want, f"mask_ats「{raw}」→「{want}」", M.mask_ats(raw, names))

    print("\n[C 不该设的：普通群友、保护的人、查不到身份、问句]")
    e = ev(ORANGE, "别理他 ", ats=[LI])
    await p.on_message(e)
    check(p.store.ignored(gk, LI) is None and not e.get_extra(M.EXTRA_ACK), "普通群友 @ 它「别理他 @小李」→ 什么都不改")
    for target, label in [(ADMIN, "群管理员"), (OWNER, "群主"), (ASTR_ID, "AstrBot 管理员")]:
        who = ADMIN if target == OWNER else OWNER
        e = ev(who, "别理他 ", ats=[target])
        await p.on_message(e)
        a = e.get_extra(M.EXTRA_ACK) or {}
        check(p.store.ignored(gk, target) is None and a.get("how") == "protected" and a.get("target_role") == label
              and "这件事不对群主、群管理员、AstrBot 管理员用，没设。" in note_of(p, e), f"目标是{label} → 不设（给模型写明没设）", a)
    q = plugin(d="c2")
    e = ev(OWNER, "别理他 ", ats=[LI], bot=Bot(fail=[LI]))
    await q.on_message(e)
    check(q.store.ignored(gk, LI) is None and (e.get_extra(M.EXTRA_ACK) or {}).get("how") == "unknown", "查不到目标的身份（NapCat 报错）→ 不设")
    e = ev(OWNER, "别理他 ", ats=[LI], bot=NOBOT)
    await q.on_message(e)
    check(q.store.ignored(gk, LI) is None and (e.get_extra(M.EXTRA_ACK) or {}).get("how") == "unknown", "拿不到 bot（查不了）→ 不设")
    for t in ["别理他了吗？ ", "他刚说别理他 ", "不是让你别理他 ", "别理他哈哈哈 "]:
        e = ev(OWNER, t, ats=[LI])
        await q.on_message(e)
        check(q.store.ignored(gk, LI) is None and not e.get_extra(M.EXTRA_ACK), f"群主「{t.strip()} @小李」→ 不设")
    e = ev(OWNER, "别理他了吗？ ", ats=[LI])
    await q.on_message(e)
    check("这句没被当成让你别接他的话的命令（问句），这个群的状态没变。" in note_of(q, e), "问句：给模型写一行「这句没被当成命令」（C5）", note_of(q, e))
    e = ev(OWNER, "别理他们 ", ats=[WANG, LI])
    await q.on_message(e)
    check(q.store.ignored(gk, WANG) is None and q.store.ignored(gk, LI) is None and "（@ 了不止一个人）" in note_of(q, e),
          "一次 @ 了两个人 → 都不设（拿不准是谁），给模型写明", note_of(q, e))
    e = ev(OWNER, "别理他 ", ats=[OWNER])
    await q.on_message(e)
    check(q.store.ignored(gk, OWNER) is None, "@ 的是他自己 → 不设")
    e = ev(OWNER, "小鱼 别理他 ", at_me=False, ats=[LI])
    await q.on_message(e)
    check(q.store.ignored(gk, LI) is None, "只叫了它的名字（没 @ 它）、@ 了小李 → 不设（多半在跟小李说）")
    await q.terminate()

    print("\n[C 时长：默认 30 分钟、最长按 hush_hours]")
    r = plugin({"hush_hours": 1}, d="c3")
    await r.on_message(ev(OWNER, "别理他两小时 ", ats=[LI]))
    check(left(r, LI) == 60, "hush_hours=1：「别理他两小时」→ 截到 1 小时", left(r, LI))
    await r.on_message(ev(OWNER, "以后都别理他 ", ats=[ORANGE]))
    check(left(r, ORANGE) == 60, "「以后都别理他」→ 按上限（hush_hours）", left(r, ORANGE))
    r2 = plugin({"hush_other_min": 10}, d="c4")
    await r2.on_message(ev(OWNER, "别理他 ", ats=[LI]))
    await r2.on_message(ev(OWNER, "别理他半小时 ", ats=[ORANGE]))
    check(left(r2, LI) == 10 and left(r2, ORANGE) == 30, "hush_other_min=10：没说多久 → 10 分钟；说了「半小时」→ 30 分钟")
    for x in (r, r2):
        await x.terminate()

    print("\n[C 撤：谁设的谁撤；「可以理他了 @老王」]")
    e = ev(ADMIN, "可以理他了 ", ats=[WANG])
    await p.on_message(e)
    a = e.get_extra(M.EXTRA_ACK) or {}
    check(p.store.ignored(gk, WANG) and a.get("kind") == "unhush_other" and a.get("how") == "denied"
          and "但那是群主「阿木」设的" in note_of(p, e), "群管理员「可以理他了 @老王」→ 撤不掉群主设的（模型知道）", a)
    e = ev(ADMIN, "别理他 ", ats=[WANG])
    await p.on_message(e)
    check((e.get_extra(M.EXTRA_ACK) or {}).get("how") == "kept" and p.store.ignored(gk, WANG)["role"] == "群主", "群管理员再设一遍 → 群主那条不动")
    e = ev(WANG, "可以理我了")
    await p.on_message(e)
    check(p.store.ignored(gk, WANG), "老王自己说「可以理我了」→ 撤不掉（那是他自己的「别接我的话」）")
    e = ev(OWNER, "可以理他了 ", ats=[WANG])
    await p.on_message(e)
    check(p.store.ignored(gk, WANG) is None and (e.get_extra(M.EXTRA_ACK) or {}).get("how") == "cleared"
          and "让你又可以接「老王」的话" in note_of(p, e), "群主「可以理他了 @老王」→ 撤了")
    w = ev(WANG, "我回来了")
    await p.on_message(w)
    check(not w.llm_calls and p.may_speak(GID, WANG) == (True, ""), "撤了以后：老王 @ 它照常")
    e = ev(OWNER, "可以理他了 ", ats=[WANG])
    await p.on_message(e)
    check(not e.get_extra(M.EXTRA_ACK), "本来就没别理他 → 「可以理他了」什么都不改")
    await p.on_message(ev(ADMIN, "别理他 ", ats=[ORANGE]))
    check(p.store.ignored(gk, ORANGE)["role"] == "群管理员", "群管理员设的")
    await p.on_message(ev(OWNER, "可以理他了 ", ats=[ORANGE]))
    check(p.store.ignored(gk, ORANGE) is None, "群主撤得掉群管理员设的")

    print("\n[C 指令：/说了算 别理 / 可以理，指人认四种写法]")
    r = await cmd(p, OWNER, "/说了算 别理  @老王(30003)  1小时", ats=[WANG])
    check(left(p, WANG) == 60 and r.startswith(f"好：「老*」({code})的话（@ 它也算）先不交给模型，到 ") and f"撤：/说了算 可以理 {code}" in r,
          "① @：/说了算 别理 @老王 1小时 → 设了 1 小时；回一行（打码，写着怎么撤）", r)
    r = await cmd(p, OWNER, "/说了算 可以理", quote=WANG)
    check(p.store.ignored(gk, WANG) is None and r.startswith(f"好，又会接「老*」({code})的话了"), "② 引用他的消息：/说了算 可以理 → 撤了", r)
    r = await cmd(p, OWNER, f"/说了算 别理 {code}")
    check(left(p, WANG) == 30 and "没写时长用默认" in r, "③ 人#xxxx（这次运行见过的）：/说了算 别理 人#xxxx → 默认 30 分钟", r)
    r = await cmd(p, OWNER, f"/说了算 可以理 {code}")
    check(p.store.ignored(gk, WANG) is None and r.startswith("好，又会接"), "③ /说了算 可以理 人#xxxx → 撤了", r)
    r = await cmd(p, OWNER, f"/说了算 别理 {WANG} 20")
    check(left(p, WANG) == 20, "④ 手打 QQ 号：/说了算 别理 30003 20 → 20 分钟（只写个数 = 分钟）", r)
    r = await cmd(p, ADMIN, f"/说了算 可以理 {WANG}")
    check(p.store.ignored(gk, WANG) and r.startswith("没改：「别理他」是群主「阿*」设的，群管理员撤不掉"), "群管理员用指令也撤不掉群主设的", r)
    r = await cmd(p, OWNER, f"/说了算 可以理 {WANG}")
    check(p.store.ignored(gk, WANG) is None and r.startswith("好，又会接"), "④ /说了算 可以理 30003 → 撤了", r)
    r = await cmd(p, OWNER, f"/说了算 可以理 {WANG}")
    check(r == f"「老*」({code})没被设「别理他」。", "本来就没有 → 说一声", r)
    r = await cmd(p, OWNER, "/说了算 别理 人#zzzz")
    check(r.startswith("「人#zzzz」这次运行里没见过"), "没见过的编号 → 不认（叫他改用 @ / 引用 / QQ 号）", r)
    r = await cmd(p, OWNER, f"/说了算 别理 {WANG} {LI}")
    check(r == "一次只能指一个人。" and p.store.ignored(gk, WANG) is None, "一次指两个人 → 不认", r)
    r = await cmd(p, OWNER, "/说了算 别理")
    check(r.startswith("要指一个人：/说了算 别理 @他 [时长]"), "没指人 → 用法", r)
    r = await cmd(p, WANG, f"/说了算 别理 {ORANGE}")
    check(r.startswith("只有") and p.store.ignored(gk, ORANGE) is None, "普通群友用指令 → 没权限", r)
    r = await cmd(p, OWNER, f"/说了算 别理 {ADMIN}")
    check(r == f"没设：「阿*」({p.masker.uid(ADMIN, remember=False)})是群管理员，这件事不对群主 / 群管理员 / AstrBot 管理员用。",
          "指令也保护群管理员", r)
    r = await cmd(p, OWNER, f"/说了算 别理 {LI}", group="")
    check("私聊里不能指定群" in r, "私聊里 → 去那个群里发", r)
    h2 = p._cmd(ev(WANG, "/说了算 帮助", at_me=False, cmd=True), "帮助")
    check("/说了算 别理 @某人 [时长]" in h2 and "/说了算 可以理 @某人" in h2 and "人#xxxx" in h2, "用法说明里有别理 / 可以理", h2)

    print("\n[C 唤醒事件、伪造的消息]")
    await cmd(p, OWNER, f"/说了算 别理 {WANG}")
    ALL.extend(LOG.lines)
    LOG.clear()
    wk = fa.WakeEv(comp, "background_task", "结果回来了", sender=WANG, copy_group=True, name="老王")
    await p.on_message(wk)
    p._gate(wk)
    check(not wk.llm_calls and not wk.stopped and any("他那边的后台任务照常跑（只记一笔）" in x for x in LOG.said()),
          "他之前让它做的后台任务回来了：照 B3 的表放行，只记一笔", LOG.said())
    pe = fa.ProactiveMessageEvent(comp, WANG, "来聊天呀", at_me=True, group=GID, self_id=SELF)
    await p.on_message(pe)
    check(pe.llm_calls == [True], "别的插件伪造成他发的 → 照样拦")

    print("\n[C 开关关着：hush_other_on = False]")
    off = plugin({"hush_other_on": False}, d="c5")
    await off.on_message(ev(OWNER, "别理他 ", ats=[WANG]))
    check(off.store.ignored(gk, WANG) is None, "关着：群主「别理他 @老王」→ 不认")
    now = M.time.time()
    off.store.set_ignore(gk, WANG, now + 600, 2, OWNER, "阿木", "群主", "老王", "", now)
    w = ev(WANG, "你好")
    await off.on_message(w)
    check(not w.llm_calls and off.may_speak(GID, WANG) == (True, ""), "关着：以前设的那条也不生效（他 @ 它照常、may_speak 照常）")
    check("让你别接" not in note_of(off, ev(ORANGE, "你好")) and "群管让它别理的" not in off._cmd(ev(ORANGE, "/说了算", cmd=True), ""),
          "关着：给模型的段、/说了算 都不写")
    r = await cmd(off, OWNER, f"/说了算 别理 {LI}")
    check(r == "「群管能让它别理某个群友（默认开）」在配置里关着（插件卡片上的齿轮，先打开「显示高级项」）。",
          "关着：/说了算 别理 → 说一声（用配置页上的项名，写清在哪）", r)
    r = await cmd(off, OWNER, f"/说了算 可以理 {WANG}")
    check(off.store.ignored(gk, WANG) is None and r.startswith("好，又会接"), "关着也能撤（清掉以前设的）", r)
    await off.terminate()

    print("\n[C 落盘、面板、到点]")
    p._save(force=True)
    disk = json.loads((TMP / "c" / M.PLUGIN_NAME / "state.json").read_text(encoding="utf-8"))
    check(f"{gk}|{WANG}" in (disk.get("ignore") or {}) and disk.get("schema") == 2, "落盘：state.json 的 ignore 一节，键「群|QQ」")
    snap = p.snapshot()
    g = next(x for x in snap["groups"] if x["show"] == p.masker.gid(GID))
    ig = g.get("ignore") or []
    check(ig and ig[0]["name"] == "老*" and ig[0]["show"] == code and re.fullmatch(r"i:[a-z]{12}", ig[0]["ref"]) and ig[0]["by"] == "群主「阿*」",
          "面板数据：名字首字、人#xxxx、ref（i:…）、谁设的（打码）", ig)
    json.dumps(snap, allow_nan=False)
    r = p._web_action({"op": "unignore", "ref": ig[0]["ref"]})
    check(r["status"] == "ok" and p.store.ignored(gk, WANG) is None
          and any(t["text"] == f"{p.masker.gid(GID)} 面板里撤了群管让它别理「老*」({code})的那条" for t in p.store.log),
          "面板「撤」：用 ref 撤了，记一笔（打码）")
    check(p._web_action({"op": "unignore", "ref": g["ref"]}) == {"status": "error", "message": M.STALE}, "群的 ref 拿去撤人 → 页面过期了")
    await p.terminate()
    p2 = plugin(d="c")
    await cmd(p2, OWNER, f"/说了算 别理 {WANG}")
    await p2.terminate()
    p3 = plugin(d="c")
    check(p3.store.ignored(gk, WANG), "重启以后还在")
    now = M.time.time()
    out = p3.store.expire(now + 1801)
    line = M.FatfishGroupAdmin._expire_line(out[0][0], out[0][1], out[0][2])(p3._mv)
    check(out and out[0][0] == "ignore" and line == f"{p3.masker.gid(GID)} 群管让它别理「老*」({code})的那条到点了，又会接他的话",
          "到点清掉、记一笔（打码）", line)
    await p3.terminate()


try:
    asyncio.run(flow())
finally:
    shutil.rmtree(TMP, ignore_errors=True)

lines = [s for _, s in ALL + LOG.lines]
bad = [s for s in lines if re.search(r"\d{5,}", s) or any(n in s for n in NAMES.values())]
check(len(lines) > 30 and not bad, f"这个文件跑下来的 {len(lines)} 行日志：没有 5 位以上的数字、没有群友名字", bad[:3])

ok = sum(1 for c, _ in RES if c)
bad = [m for c, m in RES if not c]
print("\n" + "=" * 60 + f"\n  结果：{ok} 项过了" + (f"，{len(bad)} 项没过" if bad else "，全过"))
for m in bad:
    print("    -", m)
print("=" * 60)
sys.exit(1 if bad else 0)
