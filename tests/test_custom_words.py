#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""群里自己的叫法（自定义说法，groupadmin-04；不用装 AstrBot）：python tests/test_custom_words.py [插件目录 默认上一层]

  A CustomWords：整句比（去掉标点、表情、句末语气字）；少于 2 个字的、同一句填进两个方向的不认；说法自己带的语气字也比得上
  B 认话：自定义「退下」「滚去潜水」→ 安静；「退下 30分钟」→ 安静（时长照旧交给 parse_span）；
    「我也想退下了」「他退下了吗」不算；群友说的 → not_admin；没冲它说 → 不算；问句拿不准；玩笑不算
  C 恢复说法「上班了」能撤；跟内置说法方向相反时以自定义为准（conflicts 列得出来，main.py 日志提醒）
  D 不配自定义时（None / {} / 空的 / 不相干的说法）：把 test_words、test_groupadmin 里的句子再跑一遍，方向结果一个不变
  E when.strip_span：认得出的时长挖掉，parse_span 不当时长的照样留着
  F 走真 main.py：配置里填了就认；没填 → 不比（custom=None）；/说了算 帮助、状态里列着；改了配置跟着变；冲突的日志说一次
  G 配置表：三个列表都在高级里、默认空、hint 不超过 120 字
号码都是编的（5 位以内），名字也是编的。
"""

import ast
import asyncio
import importlib
import json
import re
import shutil
import sys
import tempfile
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
when = importlib.import_module("core.when")
R, CW = rules.recognize, rules.CustomWords
ADM = dict(admin=True, addressed=True, direct=True)
ON = dict(restricted=True, **ADM)
MEM = dict(admin=False, addressed=True, direct=True)
WORDS = {"quiet": ["退下", "滚去潜水"], "mute": ["给我下线"], "restore": ["上班了"]}


def kind(text, custom=None, **kw):
    v = R(text, custom=custom, **kw)
    return v.kind if v.sure else ("?" + str(v.kind))


print("[A CustomWords：整句比]")
cw = CW(WORDS)
for t, want in [("退下", "quiet"), ("退下！", "quiet"), ("退下吧", "quiet"), ("退下了吧～", "quiet"), ("退 下", "quiet"),
                ("滚去潜水😂", "quiet"), ("给我下线", "mute"), ("上班了", "restore"), ("上班", "restore"), ("上班啦！！", "restore"),
                ("我也想退下了", None), ("他退下了吗", None), ("退下吗", None), ("你退下", None), ("退下去", None), ("", None)]:
    check(cw.match(t) == want, f"「{t}」→ {want}", cw.match(t))
for t, want in [("退下 30分钟", "quiet"), ("退下半小时", "quiet"), ("滚去潜水到晚上", "quiet"), ("给我下线一小时", "mute"),
                ("退下到 8 点", "quiet"), ("退下一会儿吧", "quiet"), ("我退下 30分钟", None)]:
    check(cw.match(t) == want, f"「{t}」（自定义说法 + 时长）→ {want}", cw.match(t))
c2 = CW({"quiet": ["滚吧", "x", "  ", "退"], "restore": ["滚吧"], "mute": ["闭麦吧", "下线"]})
check(c2.match("滚吧") is None and ("滚吧", "同时填在了「安静」和「恢复」里，两边都不认") in c2.skipped,
      "同一句填进了「安静」和「恢复」：两边都不认（拿不准就不改），skipped 里写着", c2.skipped)
check(("x", "少于 2 个字") in c2.skipped and ("退", "少于 2 个字") in c2.skipped and c2.match("退") is None,
      "少于 2 个字的不认；空白的直接跳过", c2.skipped)
check(c2.match("闭麦吧") == "mute" and c2.match("闭麦") == "mute" and c2.match("下线了") == "mute",
      "填了「闭麦吧」：说「闭麦」也算（去掉语气字还有 2 个字）；填「下线」，说「下线了」也算", (c2.match("闭麦"), c2.match("下线了")))
c3 = CW({"quiet": ["滚吧"]})
check(c3.match("滚") is None and c3.match("滚吧吧") == "quiet", "填「滚吧」：不会认单个「滚」（去掉语气字只剩 1 个字）", c3.table)
check(not CW({}) and not CW(None) and not CW({"quiet": ["x"]}) and bool(cw), "什么都没填 / 填的都不认 → 当没配（假值）")
check(cw.shown == {"quiet": ["退下", "滚去潜水"], "mute": ["给我下线"], "restore": ["上班了"]}, "shown：生效的说法按方向分（帮助里列）", cw.shown)
check(CW({"quiet": "退下"}).match("退下") == "quiet", "配置里写成一个字符串（不是列表）也认")
long_text = "退下" + "啊" * 6000
check(cw.match(long_text) is None, "几千字的怪话：直接不比（不白算）")

print("\n[B 认话：要群管、冲它说；NOT_ME、转述、问句照旧先挡]")
for t, want in [("退下", "quiet"), ("滚去潜水", "quiet"), ("退下 30分钟", "quiet"), ("给我下线", "mute"), ("退下吧！", "quiet")]:
    check(kind(t, cw, restricted=False, **ADM) == want and kind(t, cw, **ON) == want, f"群管 @ 它「{t}」→ {want}（群正常、在安静都一样）",
          (kind(t, cw, restricted=False, **ADM), kind(t, cw, **ON)))
for t in ["我也想退下了", "他退下了吗", "你们都退下吧", "下班了大家退下"]:
    check(kind(t, cw, **ADM) is None, f"「{t}」不是整句 → 不算", kind(t, cw, **ADM))
check(kind("退下", cw, **MEM) == "not_admin", "普通群友 @ 它「退下」→ not_admin（只给模型一句事实）")
check(kind("上班了", cw, restricted=True, **MEM) == "not_admin" and kind("上班了", cw, restricted=False, **MEM) is None,
      "普通群友「上班了」：群在安静 → not_admin；本来就正常 → 什么都没有")
check(kind("退下", cw, admin=True, addressed=False) is None, "群管没冲它说（没 @、没叫名字）「退下」→ 不算")
check(kind("退下", cw, admin=True, addressed=True, direct=False, at_other=True) is None, "@ 了别人、只顺口叫了它的名字 → 不算")
check(kind("小鱼 退下", cw, admin=True, addressed=True, direct=False, names=["小鱼"]) == "quiet", "叫名字「小鱼 退下」：先拿掉名字再比 → 安静")
check(kind("小鱼退下", cw, admin=True, addressed=True, direct=False, names=["小鱼"]) == "quiet", "名字和说法连着写也一样")
cn = CW({"quiet": ["小鱼下班"]})
check(kind("小鱼下班", cn, admin=True, addressed=True, direct=False, names=["小鱼"]) == "quiet"
      and kind("小鱼下班吧", cn, admin=True, addressed=True, direct=False, names=["小鱼"]) == "quiet",
      "说法里本来就带着它的名字（「小鱼下班」）：拿原句比也认得", kind("小鱼下班", cn, admin=True, addressed=True, names=["小鱼"]))
check(kind("下班", cn, **ADM) is None, "（对照）只说「下班」不算「小鱼下班」")
v = R("退下？", custom=cw, **ADM)
check((v.kind, v.sure, v.words) == ("quiet", False, "quiet"), "「退下？」→ 问句，拿不准（配置开了才问模型）", v)
v = R("退下哈哈哈", custom=cw, **ADM)
check(v.kind is None and v.sure and v.words == "quiet" and "开玩笑" in v.why, "「退下哈哈哈」→ 开玩笑，不改（words 带着：模型知道没当真）", v)
check(kind("不是让你退下", cw, **ADM) is None, "「不是让你退下」（NOT_ME）照旧先挡")
check(kind("退下", cw, restricted=False, admin=False, addressed=True, direct=True) == "not_admin", "群友说的不改状态")

print("\n[C 恢复说法；跟内置说法方向相反时以自定义为准]")
check(kind("上班了", cw, **ON) == "restore" and kind("上班", cw, **ON) == "restore", "群在安静，群管「上班了」/「上班」→ 恢复")
v = R("上班了", custom=cw, restricted=False, **ADM)
check(v.kind is None and v.sure and v.words == "restore" and v.why == "这个群本来就没在安静", "群本来就正常：「上班了」什么都不改（带着原因）", v)
cx = CW({"restore": ["安静点", "下班"], "quiet": ["可以说话了", "别说话"]})
check(kind("安静点", None, **ON) == "quiet" and kind("安静点", cx, **ON) == "restore", "「安静点」填进了恢复说法：以自定义为准 → 恢复（内置是安静）")
check(kind("可以说话了", cx, **ON) == "quiet", "「可以说话了」填进了安静说法 → 安静（内置是恢复）")
conf = sorted(cx.conflicts())
check(conf == [("可以说话了", "quiet", "restore"), ("安静点", "restore", "quiet")],
      "conflicts：方向相反的两条列出来；「别说话」（内置静音、填在安静）同方向不算冲突；「下班」内置不认不算", conf)
check(kind("安静点？", cx, **ON) == "?restore", "自定义说法的问句照样拿不准")
cs = CW({"quiet": ["别理我"]})
check(kind("别理我", cs, **ADM) == "quiet" and kind("别理我", cs, **MEM) == "self_off",
      "说法填成了「别理我」：群管说 → 安静（以自定义为准）；群友说 → 照旧只管他自己（不被盖掉）",
      (kind("别理我", cs, **ADM), kind("别理我", cs, **MEM)))
check(cs.conflicts() == [("别理我", "quiet", "self")], "conflicts 里标成 self（体检提示）", cs.conflicts())

print("\n[D 不配自定义：test_words、test_groupadmin 的句子再跑一遍，方向一个不变]")


def sentences(path):
    """测试文件里的句子：kind("…", …) 的第一个参数、LIFT / HUSH / PLAIN、for 循环里的字面量列表"""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    out = set()
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "kind" and node.args
                and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
            out.add(node.args[0].value)
        lit = None
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id in ("LIFT", "HUSH", "PLAIN") for t in node.targets):
            lit = node.value
        elif isinstance(node, ast.For) and isinstance(node.iter, (ast.List, ast.Tuple)):
            lit = node.iter
        if lit is not None:
            try:
                vals = ast.literal_eval(lit)
            except Exception:  # noqa: BLE001  不是字面量（「好了」* 2000 这种）
                continue
            for x in vals:
                if isinstance(x, str):
                    out.add(x)
                elif isinstance(x, tuple) and x and isinstance(x[0], str):
                    out.add(x[0])
    return out


SENT = sorted(sentences(HERE / "test_words.py") | sentences(HERE / "test_groupadmin.py"))
KWS = [ON, dict(restricted=False, **ADM), MEM, dict(restricted=True, **MEM), dict(admin=True, addressed=True, direct=False),
       dict(admin=True, addressed=False), dict(admin=False, addressed=False, recent=True), dict(hushed=True, **MEM),
       dict(at_other=True, **ADM), dict(admin=True, addressed=True, direct=False, names=["小鱼"])]
UNREL = CW(WORDS)
diff = []
for s in SENT:
    for kw in KWS:
        base = R(s, **kw)
        for c in (None, {}, CW({}), UNREL):
            v = R(s, custom=c, **kw)
            if (v.kind, v.sure) != (base.kind, base.sure):
                diff.append((s, kw, c if not isinstance(c, CW) else "CustomWords", base[:2], v[:2]))
check(len(SENT) >= 230 and not diff,
      f"{len(SENT)} 句 × {len(KWS)} 种情形 × 4 种「没配 / 空的 / 不相干的」：方向结果跟不给 custom 一样", diff[:3])
check(R("安静点", **ADM) == R("安静点", custom=None, **ADM) and R("安静点", **ADM).words == "quiet",
      "custom 默认 None = 老行为（kind / sure / why 不变，多了 words）")

print("\n[E when.strip_span：时长挖掉，不是时长的照留]")
for t, want in [("退下 30分钟", "退下 "), ("滚去潜水到晚上", "滚去潜水"), ("退下一小时", "退下"), ("给我下线到8点", "给我下线"),
                ("退下半天", "退下"), ("退下一会儿", "退下"), ("退下，以后都别出来", "退下，别出来"),
                ("一天到晚就你话多", "一天到晚就你话多"), ("说了半天了", "说了半天了"), ("给你打10分", "给你打10分"),
                ("安静一点再吵就禁言你", "安静一点再吵就禁言你"), ("", ""), ("没有时长", "没有时长")]:
    check(when.strip_span(t) == want, f"strip_span「{t}」→「{want}」", when.strip_span(t))
TZ = timezone(timedelta(hours=8))
now = datetime(2026, 11, 8, 14, 0, tzinfo=TZ).timestamp()
check(when.parse_span("退下 30分钟", now, TZ)[0] == 1800 and when.parse_span("退下", now, TZ)[0] is None,
      "parse_span 本身没动：「退下 30分钟」照旧 30 分钟")


# ───────── F 走真 main.py ─────────
sys.path.insert(0, str(HERE))
import fake_astrbot as fa  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="ga_cw_"))
DATA = [TMP / "a"]
M, LOG, comp = fa.install(lambda: DATA[0])
GID, SELF, OWNER, WANG = "7001", "10000", "10001", "30003"
GK = "napcat:" + GID


def ev(uid, text, at_me=True, role=None, cmd=False):
    return fa.FullEv(comp, uid, text, at_me=at_me, group=GID, role=role or ("owner" if uid == OWNER else "member"),
                     name="阿木" if uid == OWNER else "老王", self_id=SELF, cmd=cmd)


def plugin(cfg=None, d="x"):
    DATA[0] = TMP / d
    return M.FatfishGroupAdmin(fa.FlowCtx(), dict(cfg or {}))


def mode(p):
    m = p.store.mode(GK, M.time.time())
    return (m["mode"], round((m["until"] - M.time.time()) / 60)) if m else None


async def flow():
    print("\n[F 走真 main.py]")
    cfg = {"names": ["小鱼"], "extra_quiet_words": ["退下", "滚去潜水"], "extra_mute_words": ["给我下线"],
           "extra_restore_words": ["上班了"]}
    p = plugin(cfg, d="f")
    await p.on_message(ev(OWNER, "退下"))
    check(mode(p) == ("quiet", 30), "配置里填了「退下」：群主 @ 它「退下」→ 安静（默认 30 分钟）", mode(p))
    e = ev(OWNER, "上班了")
    await p.on_message(e)
    check(mode(p) is None and (e.get_extra(M.EXTRA_ACK) or {}).get("kind") == "restore", "「上班了」→ 恢复（给模型的是「恢复」）", mode(p))
    await p.on_message(ev(OWNER, "退下 30分钟"))
    check(mode(p) == ("quiet", 30), "「退下 30分钟」→ 安静 30 分钟", mode(p))
    p.store.clear_mode(GK, 99, M.time.time())
    await p.on_message(ev(OWNER, "给我下线 2小时"))
    check(mode(p) == ("mute", 120), "「给我下线 2小时」→ 静音 2 小时（时长照 parse_span）", mode(p))
    p.store.clear_mode(GK, 99, M.time.time())
    await p.on_message(ev(OWNER, "小鱼 滚去潜水", at_me=False))
    check(mode(p) == ("quiet", 30), "不 @、叫名字「小鱼 滚去潜水」→ 安静", mode(p))
    p.store.clear_mode(GK, 99, M.time.time())
    for text, at in [("我也想退下了", True), ("退下", False)]:
        await p.on_message(ev(OWNER, text, at_me=at))
        check(mode(p) is None, f"「{text}」（{'@ 了它' if at else '没 @、没叫名字'}）→ 不改")
    e = ev(WANG, "退下")
    await p.on_message(e)
    check(mode(p) is None and (e.get_extra(M.EXTRA_NOT_ADMIN) or {}).get("what") == "安静", "普通群友 @ 它「退下」→ 不改，给模型一句「不算」")
    e = ev(OWNER, "退下？")
    await p.on_message(e)
    nc = e.get_extra(M.EXTRA_NOT_CMD) or {}
    check(mode(p) is None and nc.get("words") == "quiet" and nc.get("sure") is False,
          "群主「退下？」：拿不准、默认不问模型 → 不改，事件上记着「这句没被当成命令」", nc)
    h = p._cmd(ev(WANG, "/说了算 帮助", cmd=True), "帮助")
    check("另认的说法（整句说才算，可以带时长）：安静「退下」「滚去潜水」；静音「给我下线」；恢复「上班了」" in h, "/说了算 帮助 里列出生效的自定义说法", h)
    s = p._cmd(ev(WANG, "/说了算", cmd=True), "")
    check("另认的说法" in s and "「退下」" in s, "/说了算（本群状态）里也列着", s)
    p.config["extra_quiet_words"] = ["收工"]  # WebUI 里改了配置（AstrBotConfig 是同一个对象）
    await p.on_message(ev(OWNER, "退下"))
    check(mode(p) is None, "配置改了（「退下」删了）：跟着变，不再认", mode(p))
    await p.on_message(ev(OWNER, "收工"))
    check(mode(p) == ("quiet", 30), "新填的「收工」→ 安静", mode(p))
    await p.terminate()
    q = plugin({}, d="f2")
    check(q._custom() is None and "另认的说法" not in q._cmd_help(), "没填：不比（recognize 拿到 custom=None），帮助里也不列")
    LOG.clear()
    r = plugin({"extra_restore_words": ["安静点"], "extra_quiet_words": ["安静点", "x"]}, d="f3")
    r._custom()
    r._custom()
    said = LOG.said(("warning",))
    check(sum("两边都不认" in s for s in said) == 1 and sum("少于 2 个字" in s for s in said) == 1,
          "填坏了的（两个方向都有、太短）：日志说一次（第二次不重复说）", said)
    r2 = plugin({"extra_restore_words": ["安静点"]}, d="f4")
    r2._custom()
    said = LOG.said(("warning",))
    check(any("内置规则会把它认成「安静」：以自定义为准" in s for s in said) and r2._cw_report["conflicts"] == [("安静点", "恢复", "安静")],
          "跟内置说法方向相反：日志提醒「以自定义为准」，记下来给体检用", (said, r2._cw_report))
    now = M.time.time()
    r2.store.put_mode(GK, "quiet", now + 600, 2, OWNER, "阿木", "群主", "安静", now)
    await r2.on_message(ev(OWNER, "安静点"))
    check(mode(r2) is None, "「安静点」填在恢复说法里：群在安静时群主说它 → 恢复（以自定义为准）", mode(r2))
    for x in (q, r, r2):
        await x.terminate()


try:
    asyncio.run(flow())
finally:
    shutil.rmtree(TMP, ignore_errors=True)

print("\n[G 配置表]")
sch = json.loads((ROOT / "_conf_schema.json").read_text(encoding="utf-8"))
for k in ("extra_quiet_words", "extra_mute_words", "extra_restore_words"):
    v = sch.get(k) or {}
    check(v.get("type") == "list" and v.get("default") == [] and v.get("condition") == {"show_advanced": True}
          and 0 < len(v.get("hint", "")) <= 120, f"{k}：list、默认空、挂在「显示高级项」下、hint ≤ 120 字", v)
check(list(sch).index("extra_quiet_words") > list(sch).index("show_advanced"), "新键放在「显示高级项」后面（默认露出的还是那 6 项）")
lines = [s for _, s in LOG.lines]
check(not [s for s in lines if re.search(r"\d{5,}", s) or "阿木" in s or "老王" in s], "日志里没有号码、没有群友名字")

ok = sum(1 for c, _ in RES if c)
bad = [m for c, m in RES if not c]
print("\n" + "=" * 60 + f"\n  结果：{ok} 项过了" + (f"，{len(bad)} 项没过" if bad else "，全过"))
for m in bad:
    print("    -", m)
print("=" * 60)
sys.exit(1 if bad else 0)
