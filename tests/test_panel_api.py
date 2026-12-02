#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""面板接口（groupadmin-11，统一做法四；不用装 AstrBot）：python tests/test_panel_api.py [插件目录 默认上一层]

  A core/panel 纯函数：群名打码（前 2 个字 + …，不超过 2 个字的只留第 1 个字）、钱和 token 的写法（没有 5 位以上的数字）、
    日期往前数、群列表排序（有状态的 > 今天拦过的 > 其他）、花费表（决策模型那一路「—（只记次数）」，price_* 折算的钱对）
  B 四个接口都注册了；state 默认打码：字符串字段里没有 5 位以上的数字、没有测试名字和完整群名，没有 raw_ 开头的键；
    群列表带打码的群名、今天拦了几条、最近 10 条原因、它在群里的身份（有 _cards 缓存才有）；顶栏的版本、AstrBot 版本、总开关；
    今天的数字卡片；体检条
  C full=1 才有原号和完整群名；打开那一下记一行「面板打开了完整号码显示」（不带号码），开着的 5 分钟里轮询不再记
  D reveal 只认发出去过的 ref
  E action op=set：按 AstrBot 管理员 rank 3 记、谁设的写「面板」、时长按 max_hours 截、没给用默认；参数不对返回 error
  F op=resident（quiet / mute / off）、unresident 照旧；op=unignore / unhush / clear / unban；不认识的 op、过期的 ref → error
  G 每次写操作都记一条打码的审计（「最近发生的」+ 日志）；面板不改配置
  H known_groups：get_group_list 缓存 10 分钟，打开面板（open=1）才取、轮询不打 QQ、期间不重复调；refresh_groups 才刷新
  I spend 接口：表头、「默认不额外调模型」那句、每行「到上限以后」、7 天 / 30 天、连续失败先停；面板外壳要的 brief / money / notes / paused
  J 页面（v0.3.0 起用共用的面板外壳 fishkit_panel.js，统一做法十.2）：index.html 只引同目录的 fishkit_panel.js（相对路径）、
    调 FishPanel.mount；不引外网、不用浏览器存储；没有「体检 / 花费 / 哪里不对」页签；「最有用的那一块」只列有状态的群；
    外壳里有顶栏、页脚那句、黄条、显示完整号码、x 秒前更新、轮询 10～20 秒、等桥 5 秒
  N 统一做法十一：「这一阵」（所有群 / 单个群 / 别理他：设、真生效、群主撤不掉、撤销、到点恢复、重启还在）、面板改配置
    （set_conf：白名单、按 schema 校验、save_config 不重载、审计、被配置弹窗盖回去时提示）、体检每一条的「去改」（go）
  K 整个文件：日志和默认（不带 full=1）的接口返回里没有号码、没有名字和完整群名
号码都是编的（5 位以内），名字、群名也是编的。
"""

import asyncio
import copy
import importlib
import importlib.machinery
import json
import re
import shutil
import sys
import tempfile
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fake_astrbot as fa  # noqa: E402

RES = []
TMP = Path(tempfile.mkdtemp(prefix="ga_panel_"))
DATA = [TMP / "a"]


def check(cond, msg, why=""):
    RES.append((bool(cond), msg))
    print(("  [过]   " if cond else "  [没过] ") + msg + ("" if cond or not why else f"\n           {str(why)[:900]}"))
    return bool(cond)


class Req:
    """假的 astrbot.api.web.request：query（GET 的参数）、json()（POST 的 body）"""

    def __init__(self):
        self.query, self.body = {}, {}

    async def json(self, default=None):
        return self.body


REQ = Req()
WEB = types.ModuleType("astrbot.api.web")
WEB.request = REQ
WEB.__spec__ = importlib.machinery.ModuleSpec("astrbot.api.web", None)  # find_spec 认得：面板接口会注册
M, LOG, comp = fa.install(lambda: DATA[0])
sys.modules["astrbot.api.web"] = WEB
for name, attrs in (("astrbot.core.config", {}), ("astrbot.core.config.default", {"VERSION": "4.29.4"})):
    m = types.ModuleType(name)
    m.__dict__.update(attrs)
    sys.modules[name] = m
fk = M.fk
P = importlib.import_module(Path(M.__file__).resolve().parent.name + ".core.panel")
C = importlib.import_module(Path(M.__file__).resolve().parent.name + ".core.counts")
ROOT = Path(M.__file__).resolve().parent

# 编的号码、名字、群名
G1, G2, G3, G4, G9 = "70001", "70002", "70003", "70004", "70009"
SELF, OWNER, ORANGE, WANG, LIU = "10000", "10001", "20002", "30003", "40004"
GK1, GK2, GK3, GK4, GK9 = (f"napcat:{g}" for g in (G1, G2, G3, G4, G9))
GNAMES = {G1: "高三二班家长群", G2: "鱼塘", G3: "猫猫", G4: "一二三"}
NAMES = ["阿木", "小橙", "老王", "大刘"]
SECRET = NAMES + [G1, G2, G3, G4, G9, OWNER, ORANGE, WANG, LIU, "高三二班家长群", "鱼塘", "猫猫", "一二三"]
RESP = []  # 整个文件的接口返回：(接口, 参数, 返回)；K 段查隐私（带 full=1 的那几次、reveal 除外）
ALL = []  # 整个文件的日志


class Bot:
    """假的 aiocqhttp：get_group_list 回 groups；fail=True → 取群列表报错；calls 记下每次调用"""

    def __init__(self, groups=None, fail=False):
        self.groups = dict(GNAMES if groups is None else groups)
        self.fail, self.calls = fail, []

    def n(self, action):
        return sum(1 for a, _ in self.calls if a == action)

    async def call_action(self, action, **kw):
        self.calls.append((action, kw))
        if action == "get_group_list":
            if self.fail:
                raise RuntimeError("napcat down")
            return [{"group_id": int(g), "group_name": n, "member_count": 20} for g, n in self.groups.items()]
        if action == "get_login_info":
            return {"user_id": int(SELF), "nickname": "小鱼"}
        if action == "get_group_member_info":
            return {"user_id": int(kw.get("user_id") or 0), "role": "member", "card": ""}
        return {}


class Plat:
    def __init__(self, bot, pid="napcat"):
        self.bot, self._pid = bot, pid

    def meta(self):
        return types.SimpleNamespace(name="aiocqhttp", id=self._pid)


class PanelCtx(fa.Ctx):
    """假 Context 多两样：routes（register_web_api 注册了什么）、platform_manager（群列表从这里的 bot 取）"""

    def __init__(self, *a, plats=None, **k):
        self.routes = []
        super().__init__(*a, **k)
        self.platform_manager = types.SimpleNamespace(platform_insts=list(plats or []))

    def register_web_api(self, route, fn, methods, desc):
        self.routes.append((route, tuple(methods), desc))


def plugin(conf=None, d="x", bot=None, plats=None):
    DATA[0] = TMP / d
    ctx = PanelCtx(plats=plats if plats is not None else ([Plat(bot)] if bot is not None else []))
    return M.FatfishGroupAdmin(ctx, dict(conf or {}))


async def get(p, endpoint, **q):
    REQ.query = {k: str(v) for k, v in q.items()}
    out = await {"state": p.web_state, "doctor": p.web_doctor, "spend": p.web_spend}[endpoint]()
    RESP.append((endpoint, dict(q), out))
    REQ.query = {}
    return out


async def post(p, body):
    REQ.body = dict(body)
    out = await p.web_action()
    RESP.append(("action", dict(body), out))
    return out


def strings(x):
    """一个结构里所有的字符串值（键不算；时间戳这些数字不扫）"""
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for v in x.values():
            yield from strings(v)
    elif isinstance(x, (list, tuple)):
        for v in x:
            yield from strings(v)


def keys_of(x):
    if isinstance(x, dict):
        for k, v in x.items():
            yield str(k)
            yield from keys_of(v)
    elif isinstance(x, (list, tuple)):
        for v in x:
            yield from keys_of(v)


def leaks(texts, words=SECRET):
    out = []
    for t in texts:
        if re.search(r"\d{5,}", t):
            out.append(("5 位以上的数字", t))
        for w in words:
            if w and w in t:
                out.append((w, t))
    return out


def row_of(data, gid, p):
    return next((g for g in data.get("groups") or [] if g.get("show") == p.masker.gid(gid, remember=False)), None)


def setup_state(p, now):
    """G1：群主安静一小时、小橙说了别接他、群主让它别理老王；G2：它被 QQ 禁言；G3：今天拦下 3 条（没状态）"""
    p.store.put_mode(GK1, "quiet", now + 3600, 2, OWNER, "阿木", "群主", "安静一小时", now)
    p.store.set_hush(GK1, ORANGE, now + 3600, "小橙", "别理我", now)
    p.store.set_ignore(GK1, WANG, now + 1800, 2, OWNER, "阿木", "群主", "老王", "别理他 @老王", now)
    p.store.set_ban(GK2, False, now + 600, "", now)
    day, key = p._clock.day(now), p._log_key(GK3)
    for i in range(3):
        p._counts.add(key, "安静", day, now - 60 + i, p._mv.g(GK3), p._mv.who("小橙", ORANGE), f"今天吃什么 {i}", "person")


def clear_log():
    ALL.extend(LOG.lines)
    LOG.clear()


# ════════════════════════════ A 纯函数 ════════════════════════════
def section_a():
    print("[A core/panel 纯函数]")
    mg = P.mask_group_name
    check(mg("高三二班家长群") == "高三…" and mg("鱼塘") == "鱼…" and mg("猫") == "猫…" and mg("") == "" and mg(None) == "",
          "群名打码：前 2 个字 + …；不超过 2 个字的只留第 1 个字；没有群名 → ''",
          [mg("高三二班家长群"), mg("鱼塘"), mg("猫"), mg("")])
    check(mg(" 高 三\n二班 ") == "高三…" and mg("高‮三二班") == "高三…", "空白、换行、方向控制字符先去掉再截", mg(" 高 三\n二班 "))
    check(P.full_group_name("高三\n二班" + "家" * 80) == "高三 二班" + "家" * 55, "完整群名：压成一行、最多 60 个字")
    fu = P.fmt_usd
    got = [fu(0), fu(3e-5), fu(0.0012), fu(0.035), fu(12.5), fu(1234.4), fu(12345.6 * 10), fu(None)]
    check(got == ["$0", "<$0.0001", "$0.0012", "$0.035", "$12.50", "$1234", "$12.3万", "?"], "钱的写法（不出现 5 位以上的数字）", got)
    check(not any(re.search(r"\d{5,}", s) for s in got + [P.fmt_count(int("1" * 7)), P.fmt_count(2 * 10 ** 9)]),
          "钱、次数、token 的写法里都没有 5 位以上的数字", [P.fmt_count(int("1" * 7))])
    prices = {"miss": 0.15, "hit": 0.003, "out": 0.6}
    check(abs(P.usd_of({"in": 120, "hit": 0, "out": 20}, prices) - 3e-5) < 1e-12
          and abs(P.usd_of({"in": 1000, "hit": 2000, "out": 500}, prices) - (150 + 6 + 300) / 1e6) < 1e-12,
          "price_* 折算：token × 美元 / 百万 token")
    k = P.day_keys("2026-12-01", 3)
    check(k == ["2026-12-01", "2026-11-30", "2026-11-29"] and len(P.day_keys("2026-11-27", 30)) == 30
          and P.day_keys("坏的", 7) == ["坏的"], "往前数几天（跨月也对；看不懂的日期只给它自己）", k)
    rows = [{"show": "群#aaaa", "name": ""}, {"show": "群#bbbb", "blocked_n": 2}, {"show": "群#cccc", "state": True},
            {"show": "群#dddd", "name": "乙…"}, {"show": "群#eeee", "blocked_n": 5}, {"show": "群#ffff", "state": True},
            {"show": "群#gggg", "let": 1}, {"show": "群#hhhh", "name": "甲…"}]
    order = [r["show"][-1] for r in P.sort_groups(rows)]
    check(order == list("cfebgdha"), "排序：有状态的（原来的顺序）> 今天拦过的（条数多的在前，放行的也算）> 其他（有群名的在前、按群名）", order)
    rr = P.recent_rows([{"t": 1700, "why": "安静", "who": "「小*」(人#abcd)", "said": "今天吃什么", "from": "person", "g": "g:x"}])
    check(rr and set(rr[0]) == {"t", "t_text", "why", "who", "said", "from"} and rr[0]["why"] == "安静",
          "最近拦下的那几条：时间、原因、人（打过码的）、原话（打过码的）、来源；不带群键", rr)

    print("  —— core/counts：每个群自己的最近 10 条")
    d1, d2 = "2026-11-26", "2026-11-27"
    c = C.BlockCounts()
    for i in range(12):
        c.add("g:aaaa", "安静", d1, 100 + i, "群#k3fa", "「小*」(人#abcd)", f"说了第 {i} 句")
    c.add("g:bbbb", "别接他", d1, 200, "群#m2kq", "「老*」(人#efgh)", "随便聊聊")
    ga = c.group_recent("g:aaaa")
    check(len(ga) == 10 and ga[0]["said"] == "说了第 11 句" and ga[-1]["said"] == "说了第 2 句" and len(c.recent) == 10
          and c.group_recent("g:bbbb")[0]["why"] == "别接他" and len(c.recent_of("g:aaaa")) == 9,
          "每个群自己留最近 10 条（新的在前）；全局那份还是只留 10 条（别的群挤掉了 aaaa 的一条，它自己那份不受影响）",
          ([x["said"] for x in ga], len(c.recent_of("g:aaaa"))))
    c2 = C.BlockCounts(json.loads(json.dumps(c.dump(), ensure_ascii=False)))
    c2.roll(d2)
    check(c2.group_recent("g:aaaa") == ga and c2.today("g:aaaa", d2) == {}, "存成 JSON 再读回来一样；跨天：今天的数清零，最近 10 条照留")
    old = C.BlockCounts({"day": d1, "by": {}, "recent": [{"t": 5, "g": "g:cccc", "show": "群#?", "why": "安静", "who": "某人", "said": "x"}]})
    check(old.group_recent("g:cccc") and old.group_recent("g:cccc")[0]["why"] == "安静" and not old.grp,
          "老存档没有每个群自己的那份：从全局的最近 10 条里挑")
    c3 = C.BlockCounts()
    for i in range(C.GRP_MAX + 5):
        c3.add(f"g:x{i:03d}", "安静", d1, 1000 + i, "群#?")
    check(len(c3.grp) == C.GRP_MAX and "g:x000" not in c3.grp and f"g:x{C.GRP_MAX + 4:03d}" in c3.grp,
          f"每个群自己的那份最多记 {C.GRP_MAX} 个群（超了删最久没动的）", len(c3.grp))
    check(C.BlockCounts({"grp": {"g:a": "坏", "g:b": [{"t": 1, "why": "安静"}, "坏"]}}).group_recent("g:b")[0]["why"] == "安静",
          "存档里写坏了的那几条：跳过，不报错")

    print("  —— 花费表")
    today = "2026-11-27"
    ks = P.day_keys(today, 41)
    days = {
        ks[0]: {"by": {"judge": {"calls": 5}}, "models": {
            "decision": {"calls": 4, "fail": 1, "in": 0, "hit": 0, "out": 0},
            "p1": {"calls": 2, "fail": 0, "in": 240, "hit": 0, "out": 40}}},
        ks[3]: {"by": {"judge": {"calls": 3}}, "models": {
            "decision": {"calls": 2, "fail": 0, "in": 0, "hit": 0, "out": 0},
            "p1": {"calls": 1, "fail": 0, "in": 100, "hit": 0, "out": 10}}},
        ks[20]: {"by": {"judge": {"calls": 1}}, "models": {"p1": {"calls": 1, "fail": 0, "in": 1000, "hit": 0, "out": 100}}},
        ks[33]: {"by": {"judge": {"calls": 9}}, "models": {"p1": {"calls": 9, "fail": 0, "in": 9000, "hit": 0, "out": 900}}},
        ks[40]: {"by": {"judge": {"calls": 7}}, "models": {"p1": {"calls": 7, "fail": 0, "in": 7000, "hit": 0, "out": 700}}},
    }
    t = P.spend_table(days, today, prices=prices, cap=100, cap_chat=30, on=True,
                      breakers={"llm": {"fails": 5, "until_text": "14:30"}, "decision": {"fails": 0, "until_text": ""}})
    dec, llm = t["rows"][0], t["rows"][1]
    check(t["note"] == "默认不额外调模型；只有「规则拿不准时问一次模型（默认关）」开了才会调。" and t["cols"] == list(P.COLS)
          and P.COLS == ("用途", "用哪个模型", "今天 次数 / 上限", "今天 token（输入 / 命中缓存 / 输出）", "估算 $", "7 天", "30 天", "失败 / 连续失败先停"),
          "表头八列（老字段留着）、表上面那句「默认不额外调模型；只有……会调」", t["cols"])
    check(t["brief"] == {"calls": 5, "cap": 100, "money": "", "off": False} and t["money"] == ""
          and t["notes"] == ["现在：开着（每天最多 100 次）", t["cap_note"]] and llm["paused"] == "14:30" and dec["paused"] == ""
          and P.USE == "拿不准时问一次模型",
          "面板外壳要的：brief（今天几次 / 上限，钱 main.py 按 ¥ 填）、notes、每行 paused（连续失败停到几点）；用途不带英文键名",
          (t["brief"], t["notes"], llm["paused"]))
    check(dec["key"] == "decision" and dec["count_only"] and dec["tokens_text"] == "—（只记次数）" and dec["usd_text"] == "—（只记次数）"
          and dec["tokens"] is None and dec["usd"] is None and dec["today"] == {"calls": 3, "fail": 1} and dec["today_text"] == "3 / 100",
          "决策模型那一路：token 和钱写「—（只记次数）」；次数 = 成功的（失败那次不占名额，另记失败）", dec)
    check(llm["tokens"] == {"in": 240, "hit": 0, "out": 40} and abs(llm["usd"] - 6e-5) < 1e-12 and llm["usd_text"] == "<$0.0001"
          and llm["today_text"] == "2 / 30", "对话模型那一路：今天 token、按 price_* 折的钱、上限按「退到对话模型」那个数", llm)
    check(dec["d7"]["calls"] == 5 and dec["d30"]["calls"] == 5 and llm["d7"]["calls"] == 3 and llm["d30"]["calls"] == 4
          and abs(llm["d30"]["usd"] - (1340 * 0.15 + 150 * 0.6) / 1e6) < 1e-12 and dec["d7_text"] == "5 次",
          "7 天 / 30 天：按天加起来（30 天以前的不算）", (dec["d7"], llm["d7"], llm["d30"]))
    check(all(r["after_cap"] == "到上限以后：不再问，规则拿不准的照旧不改" for r in t["rows"]), "每行都写「到上限以后：不再问，规则拿不准的照旧不改」")
    check("停到 14:30" in llm["fail_text"] and "连续失败 5 次" in llm["fail_text"] and dec["fail_text"] == "失败 1 次 · 没停",
          "失败 / 连续失败先停：今天失败几次、停没停", (llm["fail_text"], dec["fail_text"]))
    check(t["summary"].startswith("今天额外花了约 <$0.0001（只算本插件自己调的模型，不含正常回话）") and "判断模型那 3 次拿不到 token 数" in t["summary"]
          and t["today_calls"] == 5 and t["on"] and t["on_text"].startswith("现在：开着"), "表上面一句：今天额外花了多少（决策模型那几次没算进去）", t["summary"])
    t2 = P.spend_table(days, today, prices={"miss": 1, "hit": 0.5, "out": 2}, cap=100, cap_chat=30)
    check(abs(t2["rows"][1]["usd"] - (240 * 1 + 40 * 2) / 1e6) < 1e-12 and t2["rows"][1]["usd_text"] == "$0.0003",
          "改了价格：按新的价格折", t2["rows"][1]["usd"])
    t3 = P.spend_table(days, today, prices={"miss": 0, "hit": 0, "out": 0}, cap=100, cap_chat=30)
    check(t3["rows"][1]["usd_text"] == "没填价格" and t3["summary"] == "没填价格：只显示 token。", "三个价格都是 0：只显示 token", t3["summary"])
    t4 = P.spend_table(days, today, prices=prices, cap=100, cap_chat=100, provider="cheap")
    check([r["key"] for r in t4["rows"]] == ["decision", "llm", "other"] and t4["rows"][1]["model"] == "指定的模型「cheap」"
          and t4["rows"][0]["model"].endswith("（以前用过）") and t4["rows"][2]["model"] == "以前用过：p1" and t4["rows"][1]["today_text"] == "0 / 100",
          "配了指定的模型：那一行用全部名额；30 天里用过的别的模型另起一行「以前用过」", [(r["key"], r["model"]) for r in t4["rows"]])
    t5 = P.spend_table({}, today, prices=prices, cap=100, cap_chat=30)
    check(t5["summary"] == "今天没额外调模型。" and not t5["on"] and t5["on_text"] == "现在：关着（默认）—— 不额外调模型"
          and [r["key"] for r in t5["rows"]] == ["decision", "llm"], "没调过：两行都在（都是 0），写「今天没额外调模型」", t5["summary"])
    check(t5["brief"] == {"calls": 0, "cap": 100, "money": "", "off": True}, "默认关着：brief.off（状态块写「默认不额外调模型」）", t5["brief"])
    big = int("1" * 6) + 23455  # 运行时拼出来的大数（文件里不写 6 位以上的数）
    t6 = P.spend_table({today: {"by": {"judge": {"calls": 1}}, "models": {"p" + "9" * 6: {"calls": 1, "in": big, "hit": big, "out": big}}}},
                       today, prices={"miss": 100, "hit": 100, "out": 100}, cap=100, cap_chat=30)
    check(not [s for s in strings(t6) if re.search(r"\d{5,}", s)], "token、钱、模型名再大，字里也没有 5 位以上的数字",
          [s for s in strings(t6) if re.search(r"\d{5,}", s)][:3])


# ════════════════════════════ B 默认打码的 state ════════════════════════════
async def section_b():
    print("\n[B 四个接口都注册了；state 默认打码]")
    bot = Bot()
    p = plugin({"max_hours": 24}, d="b", bot=bot)
    routes = {(r, m) for r, m, _ in p.context.routes}
    check(routes == {(f"/{M.PLUGIN_NAME}/{x}", ("GET",)) for x in ("state", "doctor", "spend")} | {(f"/{M.PLUGIN_NAME}/action", ("POST",))},
          "注册了四个：state / doctor / spend（GET）、action（POST）", routes)
    now = M.time.time()
    setup_state(p, now)
    out = await get(p, "state")
    d = out.get("data") or {}
    r3 = row_of(d, G3, p)
    check(out.get("status") == "ok" and r3 is not None and r3.get("lost") and r3.get("ref") == "" and r3.get("blocked_n") == 3,
          "群列表还没取、这次运行也没见过这个群：今天拦过的照样列出来（只给编号和数，没有按钮）", r3)
    p._saw(GK3, ORANGE, "小橙")  # 这次运行里有人在这个群说过话：认得出是哪个群了
    r3b = row_of((await get(p, "state"))["data"], G3, p)
    check(r3b and not r3b.get("lost") and re.fullmatch(r"k:[a-z]{12}", r3b.get("ref") or "") and r3b["blocked_n"] == 3,
          "这次运行见过的群（有人说过话）：按群键对回是哪个群，有按钮了", r3b)
    check(bot.n("get_group_list") == 0, "轮询（不带 open=1）不打 QQ", bot.calls)
    out = await get(p, "state", open=1)
    d = out.get("data") or {}
    check(out.get("status") == "ok" and bot.n("get_group_list") == 1 and d["known"]["n"] == 4 and not d["known"]["busy"],
          "打开面板（open=1）：去 QQ 取了一次群列表（4 个群）", (bot.calls, d.get("known")))
    texts = list(strings(d))
    check(not leaks(texts), "state 的字符串字段：没有 5 位以上的数字、没有测试名字、没有完整群名", leaks(texts)[:3])
    check(not [k for k in keys_of(d) if k.startswith("raw_") or k == "platform"] and d["full"] is False,
          "默认没有 raw_ 开头的键（原号、原名、完整群名只在 full=1 时给）", [k for k in keys_of(d) if k.startswith("raw_")][:3])
    shows = [g["show"] for g in d["groups"]]
    want = [p.masker.gid(x, remember=False) for x in (G1, G2, G3, G4)]
    check(shows == want, "排序：有状态的（安静的 G1、被禁言的 G2）> 今天拦过的（G3）> 其他（G4）", (shows, want))
    r1, r2, r3, r4 = (row_of(d, g, p) for g in (G1, G2, G3, G4))
    check(r1["name"] == "高三…" and r2["name"] == "鱼…" and r3["name"] == "猫…" and r4["name"] == "一二…",
          "群名打码：前 2 个字 + …（不超过 2 个字的只留第 1 个字）", [r["name"] for r in (r1, r2, r3, r4)])
    check(all(re.fullmatch(r"k:[a-z]{12}", r["ref"]) for r in (r1, r2, r3, r4)) and all(r["known"] for r in (r1, r2, r3, r4))
          and not r3.get("lost") and r1["members"] == 20, "每一行都有 ref（k: + 12 个字母，按钮用）、在不在群列表里、人数", [r["ref"] for r in (r1, r3)])
    check(r1["state"] and r1["mode"] == "quiet" and r1["by"] == "群主「阿*」" and r1["said"] == "安静一小时" and r1["left"] > 3500
          and r1["hush"][0]["name"] == "小*" and r1["hush"][0]["show"] == p.masker.uid(ORANGE, remember=False)
          and re.fullmatch(r"h:[a-z]{12}", r1["hush"][0]["ref"]) and r1["ignore"][0]["name"] == "老*"
          and re.fullmatch(r"i:[a-z]{12}", r1["ignore"][0]["ref"]) and r1["ignore"][0]["by"] == "群主「阿*」",
          "有状态的群：状态、谁设的（打码）、还剩多久、说了别接他的人、被群管别理的人（名字首字 + 人#xxxx + 撤用的 ref）", r1)
    check(r2["ban"] and not r2["ban"]["whole"] and r2["until_text"] == "" and r2["mode"] is None, "被 QQ 禁言的群：ban 有、没有安静", r2.get("ban"))
    check(r3["blocked"] == {"安静": 3} and r3["blocked_n"] == 3 and len(r3["recent"]) == 3 and r3["recent"][0]["said"] == "今天吃什么 2"
          and r3["recent"][0]["who"] == "「小*」(" + p.masker.uid(ORANGE, remember=False) + ")" and r3["recent"][0]["t_text"],
          "今天拦了几条（按原因）+ 最近几条原因（新的在前；人、原话打码）", r3.get("recent"))
    check(r4["bot_role"] == "" and r4["blocked_n"] == 0 and not r4["state"], "没状态、没拦过的群：只有群名和按钮")
    p._put_card(p._card_key(GK4, SELF), "小鱼", "admin")
    d = (await get(p, "state"))["data"]
    check(row_of(d, G4, p)["bot_role"] == "admin" and row_of(d, G4, p)["bot_role_name"] == "管理员" and bot.n("get_group_list") == 1,
          "它在群里的身份：有 _cards 缓存就用（不另外去查）", row_of(d, G4, p).get("bot_role"))
    c = d["cards"]
    check(c["blocked"] == {"安静": 3} and c["blocked_n"] == 3 and c["groups_state"] == 2 and c["quiet"] == 1 and c["banned"] == 1
          and c["hushed"] == 1 and c["ignored"] == 1 and c["judge_today"] == 0 and c["judge_max"] == 100 and c["judge_on"] is False,
          "今天的数字卡片：各原因拦了几条、问模型 次数 / 上限、有状态的群、说了别接他的人、被群管别理的人", c)
    p._counts.add_let(p._log_key(GK3), p._clock.day(now), now, p._mv.g(GK3), "定时任务", "提醒喝水", "cron")
    d = (await get(p, "state"))["data"]
    c, r3 = d["cards"], row_of(d, G3, p)
    check(c["blocked_n"] == 3 and c["let"] == 1 and c["blocked"] == {"安静": 3} and r3["let"] == 1 and r3["blocked_n"] == 3,
          "静音中放行的定时任务：另算「放行」，不算进拦下的条数", (c, r3.get("let")))
    check(d["version"] == M.VERSION and d["name"] == "鱼力max · 群管说了算" and d["astrbot"] == "4.29.4" and d["enabled"] is True,
          "顶栏：插件版本、AstrBot 版本（astrbot.core.config.default.VERSION）、总开关", (d["version"], d["astrbot"]))
    doc = d.get("doctor") or {}
    check(set(doc) == {"error", "warn", "info", "ok", "skip", "at", "headline"} and isinstance(doc["headline"], str) and doc["headline"],
          "state 顺带体检汇总：四级各几项 + 一句话状态（面板外壳的状态块读 doctor 接口）", doc)
    old = (await get(p, "state"))["data"]
    check(old["groups"][0]["ref"] == d["groups"][0]["ref"] and "msg" not in old, "同一个群每次给的 ref 一样（页面上的按钮一直认得）")
    p2 = plugin({"enabled": False}, d="b2")
    d2 = (await get(p2, "state"))["data"]
    check(d2["enabled"] is False and d2["groups"] == [] and d2["known"]["n"] == 0 and d2["known"]["age_text"] == "还没取过",
          "总开关关着、什么都没有：空列表、总开关：关", d2.get("known"))
    await p2.terminate()
    await p.terminate()


# ════════════════════════════ C full=1 ════════════════════════════
async def section_c():
    print("\n[C 只有带 full=1 才有原号和完整群名]")
    bot = Bot()
    p = plugin({}, d="c", bot=bot)
    now = M.time.time()
    setup_state(p, now)
    await get(p, "state", open=1)
    clear_log()
    out = await get(p, "state", full=1, fresh=1)
    d = out["data"]
    r1, r3 = row_of(d, G1, p), row_of(d, G3, p)
    check(d["full"] is True and 290 < d["full_left"] <= M.FULL_SEC and r1["raw_id"] == G1 and r1["platform"] == "napcat"
          and r1["raw_name"] == "高三二班家长群" and r1["name"] == "高三…" and r3["raw_name"] == "猫猫",
          "full=1：同一条里另加群号、完整群名（打码的那份照给）", {k: r1.get(k) for k in ("raw_id", "raw_name", "name")})
    check(r1["raw_by"] == "阿木" and r1["raw_by_id"] == OWNER and r1["hush"][0]["raw_name"] == "小橙" and r1["hush"][0]["raw_id"] == ORANGE
          and r1["ignore"][0]["raw_name"] == "老王" and r1["ignore"][0]["raw_id"] == WANG and r1["ignore"][0]["raw_by"] == "阿木",
          "full=1：谁设的、说了别接他的人、被别理的人也带原名和 QQ 号", (r1.get("raw_by"), r1["hush"][0], r1["ignore"][0]))
    said = LOG.said()
    opened = [s for s in said if "面板打开了完整号码显示" in s]
    check(len(opened) == 1 and not leaks(opened), "打开那一下：日志记一行「面板打开了完整号码显示」（不带号码）", said)
    await get(p, "state", full=1)
    await get(p, "state", full=1)
    check(len([s for s in LOG.said() if "面板打开了完整号码显示" in s]) == 1, "开着的这 5 分钟里轮询（不带 fresh）：不再记")
    await get(p, "state", full=1, fresh=1)
    check(len([s for s in LOG.said() if "面板打开了完整号码显示" in s]) == 2, "关了又开（fresh=1）：再记一行")
    d0 = (await get(p, "state"))["data"]
    check(d0["full"] is False and not [k for k in keys_of(d0) if k.startswith("raw_")], "不带 full：又回到打码")
    real, shift = M.time.time, [0.0]
    M.time.time = lambda: real() + shift[0]
    try:
        shift[0] = M.FULL_SEC + 5
        await get(p, "state", full=1)
        check(len([s for s in LOG.said() if "面板打开了完整号码显示" in s]) == 3, "过了 5 分钟还带 full=1（页面没关成）：当又开了一回，再记一行")
    finally:
        M.time.time = real
    out = await post(p, {"op": "clear", "ref": r1["ref"], "full": 1})
    check(out["status"] == "ok" and out["data"]["full"] is True and row_of(out["data"], G1, p).get("raw_id") == G1,
          "按钮带 full=1：回来的数据也带原号（页面开着开关时不闪回打码）")
    clear_log()
    await p.terminate()


# ════════════════════════════ D reveal ════════════════════════════
async def section_d():
    print("\n[D reveal 只认发出去过的 ref]")
    p = plugin({}, d="d", bot=Bot())
    now = M.time.time()
    setup_state(p, now)
    d = (await get(p, "state", open=1))["data"]
    r1 = row_of(d, G1, p)
    never = p.masker.key("k", GK9)  # 写法一样、但这次运行没发出去过的群
    out = await post(p, {"op": "reveal", "refs": [r1["ref"], r1["hush"][0]["ref"], r1["ignore"][0]["ref"], never, "k:" + "z" * 12]})
    ids = (out.get("data") or {}).get("ids") or {}
    check(out["status"] == "ok" and ids == {r1["ref"]: GK1, r1["hush"][0]["ref"]: f"{GK1}|{ORANGE}", r1["ignore"][0]["ref"]: f"{GK1}|{WANG}"},
          "reveal：发出去过的 ref → 原来的（群 →「平台:群号」，人 →「平台:群号|QQ」）；没发过的、编的都不给", ids)
    out = await post(p, {"op": "reveal", "refs": "k:abc"})
    check(out["status"] == "ok" and out["data"]["ids"] == {}, "refs 给成一个字符串也认（认不出 → 空）")
    out = await post(p, {"op": "reveal", "refs": {"x": 1}})
    check(out == {"status": "error", "message": "refs 要是一串 ref（列表）"}, "refs 不是列表 → error（一句人话）", out)
    out = await post(p, {"op": "reveal", "refs": [r1["ref"]] * 80})
    check(out["status"] == "ok" and len(out["data"]["ids"]) == 1, "一次最多看 50 个（多的不管）")
    clear_log()
    await p.terminate()


# ════════════════════════════ E op=set ════════════════════════════
async def section_e():
    print("\n[E action op=set：按 AstrBot 管理员 rank 3 记、谁设的写「面板」、时长按 max_hours 截]")
    p = plugin({"max_hours": 2, "quiet_default_min": 20, "stop_inflight_on_mute": True}, d="e", bot=Bot())
    now = M.time.time()
    setup_state(p, now)
    d = (await get(p, "state", open=1))["data"]
    r3, r1 = row_of(d, G3, p), row_of(d, G1, p)
    n0 = len(p.store.log)
    out = await post(p, {"op": "set", "ref": r3["ref"], "mode": "quiet", "minutes": 30})
    m = p.store.mode(GK3)
    check(out["status"] == "ok" and m and m["mode"] == "quiet" and m["rank"] == 3 and m["by"] == "面板" and m["name"] == "面板"
          and m["role"] == "AstrBot 管理员" and 1790 < m["until"] - M.time.time() <= 1800,
          "op=set quiet 30 分钟：rank 3、by「面板」、AstrBot 管理员、到点时间对", m)
    g3 = row_of(out["data"], G3, p)
    check(g3["by"] == "AstrBot 管理员「面板」" and g3["state"] and out["data"]["groups"][2]["show"] == g3["show"]
          and out["data"]["msg"].startswith("设好了：") and out.get("message") == out["data"]["msg"],
          "面板上显示「AstrBot 管理员「面板」」（不打成「面*」）；回的数据重新排了序；页面那句放在 data.msg", (g3["by"], out["data"].get("msg")))
    new = [e["text"] for e in list(p.store.log)[n0:]]
    check(len(new) == 1 and new[0].startswith(f"{p.masker.gid(G3, remember=False)} 面板里设了「安静」30 分钟（到 ") and not leaks(new),
          "审计：「群#xxxx 面板里设了「安静」30 分钟（到 …）」（打码）", new)
    out = await post(p, {"op": "set", "ref": r3["ref"], "mode": "mute", "minutes": 600})
    m = p.store.mode(GK3)
    check(out["status"] == "ok" and m["mode"] == "mute" and 7190 < m["until"] - M.time.time() <= 7200 and "按「安静 / 静音最长几小时」截了" in out["message"]
          and "原来是AstrBot 管理员「面板」设的「安静」" in p.store.log[-1]["text"], "600 分钟超过 max_hours（2 小时）→ 按 2 小时截，回的那句写明；审计写原来是什么",
          (m, out.get("message"), p.store.log[-1]["text"]))
    out = await post(p, {"op": "set", "ref": r3["ref"], "mode": "quiet"})
    m = p.store.mode(GK3)
    check(out["status"] == "ok" and 1190 < m["until"] - M.time.time() <= 1200, "没给时长 → 默认时长（quiet_default_min = 20 分钟）", m)
    out = await post(p, {"op": "set", "ref": r1["ref"], "mode": "mute", "minutes": "45"})
    m = p.store.mode(GK1)
    check(out["status"] == "ok" and m["mode"] == "mute" and m["rank"] == 3 and "prev" not in m and "原来是群主「阿*」设的「安静」" in p.store.log[-1]["text"],
          "群主设过安静的群：面板（AstrBot 管理员）设的换掉它；分钟写成字符串也认", (m, p.store.log[-1]["text"]))
    check(p.store.clear_mode(GK1, 2)["how"] == "denied" and p.store.mode(GK1)["mode"] == "mute", "面板设的（rank 3）：群主（rank 2）撤不掉")
    for body, why in [
        ({"op": "set", "ref": r3["ref"], "mode": "loud"}, "mode 不认识"),
        ({"op": "set", "ref": r3["ref"]}, "没给 mode"),
        ({"op": "set", "ref": r3["ref"], "mode": "quiet", "minutes": "半天"}, "时长看不懂"),
        ({"op": "set", "ref": r3["ref"], "mode": "quiet", "minutes": 0}, "时长是 0"),
        ({"op": "set", "ref": r3["ref"], "mode": "quiet", "minutes": -5}, "时长是负的"),
        ({"op": "set", "ref": r3["ref"], "mode": "quiet", "minutes": True}, "时长是 true"),
    ]:
        out = await post(p, body)
        check(out.get("status") == "error" and set(out) == {"status", "message"} and out["message"], f"{why} → error（一句人话：{out.get('message')}）")
    check(p.store.mode(GK3)["mode"] == "quiet", "参数不对的那几次：状态没动")
    p.store.put_base(GK4, "quiet", 2, OWNER, "阿木", "群主", "/说了算 常驻 安静", now)
    r4 = row_of((await get(p, "state"))["data"], G4, p)
    out = await post(p, {"op": "set", "ref": r4["ref"], "mode": "mute", "minutes": 10})
    check(out["status"] == "ok" and "到点回到群主「阿*」设的常驻「安静」" in out["message"] and p.store.resident(GK4)["mode"] == "quiet"
          and p.store.mode(GK4)["mode"] == "mute", "常驻档上面临时加一层：常驻档不动，回的那句写明到点回到它", out.get("message"))
    out = await post(p, {"op": "set", "ref": "k:" + "z" * 12, "mode": "quiet", "minutes": 5})
    check(out == {"status": "error", "message": M.STALE}, "认不出的 ref → 「页面过期了，刷新一下」")
    out = await post(p, {"op": "set", "gk": GK3, "mode": "quiet", "minutes": 5})
    check(out == {"status": "error", "message": M.STALE}, "老页面带原群号（gk）→ 不认")
    q = plugin({"enabled": False}, d="e2", bot=Bot())
    q.store.put_mode(GK1, "quiet", now + 600, 2, OWNER, "阿木", "群主", "安静", now)
    g = row_of((await get(q, "state"))["data"], G1, q)
    out = await post(q, {"op": "set", "ref": g["ref"], "mode": "mute", "minutes": 5})
    check(out["status"] == "error" and "「开启 鱼力max · 群管说了算」关着" in out["message"] and q.store.mode(GK1)["mode"] == "quiet", "总开关关着：不让设（设了也不生效）", out)
    out = await post(q, {"op": "clear", "ref": g["ref"]})
    check(out["status"] == "ok" and q.store.mode(GK1) is None, "总开关关着也能解除（清掉以前设的）")
    await q.terminate()
    clear_log()
    await p.terminate()


# ════════════════════════════ F resident / unignore / unhush / clear / unban ════════════════════════════
async def section_f():
    print("\n[F op=resident、unresident、unignore、unhush、clear、unban；不认识的 op]")
    p = plugin({}, d="f", bot=Bot())
    now = M.time.time()
    setup_state(p, now)
    d = (await get(p, "state", open=1))["data"]
    r1, r2, r3 = row_of(d, G1, p), row_of(d, G2, p), row_of(d, G3, p)
    out = await post(p, {"op": "resident", "ref": r3["ref"], "mode": "quiet"})
    res = p.store.resident(GK3)
    check(out["status"] == "ok" and res and res["mode"] == "quiet" and res["rank"] == 3 and res["by"] == "面板"
          and out["message"].startswith("设好了：") and "不会自己到点" in out["message"],
          "op=resident quiet：设常驻档（rank 3、by「面板」）", (res, out.get("message")))
    g3 = row_of(out["data"], G3, p)
    check(g3["resident"] == {"mode": "quiet", "mode_name": "安静", "by": "AstrBot 管理员「面板」", "t_text": g3["resident"]["t_text"]}
          and g3["resident_only"] and g3["until_text"] == "常驻", "面板上：常驻「安静」、谁设的「AstrBot 管理员「面板」」", g3.get("resident"))
    out = await post(p, {"op": "resident", "ref": r3["ref"], "mode": "quiet"})
    check(out["status"] == "ok" and out["message"].startswith("没改："), "再设一遍一样的：没改", out.get("message"))
    out = await post(p, {"op": "resident", "ref": r3["ref"], "mode": "mute"})
    check(out["status"] == "ok" and p.store.resident(GK3)["mode"] == "mute" and "原来是AstrBot 管理员「面板」设的常驻「安静」" in p.store.log[-1]["text"],
          "改成常驻静音：换掉，审计写原来是什么", p.store.log[-1]["text"])
    out = await post(p, {"op": "resident", "ref": r3["ref"], "mode": "off"})
    check(out["status"] == "ok" and p.store.resident(GK3) is None and p.store.log[-1]["text"].startswith(
        f"{p.masker.gid(G3, remember=False)} 面板里撤了常驻档（原来是AstrBot 管理员「面板」设的常驻「静音」）"), "op=resident off：撤了", p.store.log[-1]["text"])
    out = await post(p, {"op": "resident", "ref": r3["ref"], "mode": "off"})
    check(out["status"] == "ok" and out["data"]["msg"] == "这个群没有常驻档" and "message" not in out, "本来就没有常驻档：说一声，不记审计")
    out = await post(p, {"op": "resident", "ref": r3["ref"], "mode": "forever"})
    check(out["status"] == "error" and "quiet" in out["message"], "mode 不认识 → error", out)
    p.store.put_base(GK3, "quiet", 2, OWNER, "阿木", "群主", "/说了算 常驻 安静", now)
    out = await post(p, {"op": "unresident", "ref": r3["ref"]})
    check(out["status"] == "ok" and p.store.resident(GK3) is None, "老的 op=unresident 照旧能撤（群主设的也撤得掉）")
    out = await post(p, {"op": "unignore", "ref": r1["ignore"][0]["ref"]})
    check(out["status"] == "ok" and p.store.ignored(GK1, WANG) is None and out["data"]["msg"].startswith("又会接「老*」"), "op=unignore：撤了「别理他」",
          out["data"].get("msg"))
    out = await post(p, {"op": "unhush", "ref": r1["hush"][0]["ref"]})
    check(out["status"] == "ok" and p.store.hushed(GK1, ORANGE) is None and out["data"]["msg"].startswith("撤了「小*」"), "op=unhush：撤了「别接我的话」")
    out = await post(p, {"op": "unhush", "ref": r1["hush"][0]["ref"]})
    check(out["status"] == "ok" and "已经没了" in out["data"]["msg"], "撤过的再点一次：说一声已经没了", out["data"].get("msg"))
    out = await post(p, {"op": "clear", "ref": r1["ref"]})
    check(out["status"] == "ok" and p.store.mode(GK1) is None and out["data"]["msg"] == "解除了「安静」" and "message" not in out,
          "op=clear：解除了（老的那几种没有 message 的照旧没有）", out)
    out = await post(p, {"op": "clear", "ref": r1["ref"]})
    check(out["status"] == "ok" and out["data"]["msg"] == "这个群本来就是正常的", "本来就正常：说一声")
    M.WEB_RECHECK_WAIT, keep = 0.3, M.WEB_RECHECK_WAIT
    try:
        out = await post(p, {"op": "unban", "ref": r2["ref"]})
    finally:
        M.WEB_RECHECK_WAIT = keep
    check(out["status"] == "ok" and out.get("message") and out["data"]["msg"] == out["message"], "op=unban：清掉禁言记录（复查的结果同时放进 data.msg）",
          out.get("message"))
    for body, why in [({"op": "boom", "ref": r1["ref"]}, "不认识的 op"), ({}, "没给 op"), ({"op": "delete_all"}, "白名单外的 op")]:
        out = await post(p, body)
        check(out == {"status": "error", "message": "不认识的操作"}, f"{why} → {{status: error, message: 不认识的操作}}", out)
    for op in ("clear", "unban", "unhush", "unignore", "set", "resident"):
        out = await post(p, {"op": op, "ref": "k:" + "q" * 12, "mode": "quiet"})
        check(out == {"status": "error", "message": M.STALE}, f"op={op} 带认不出的 ref → 页面过期了")
    clear_log()
    await p.terminate()


# ════════════════════════════ G 审计、不改配置 ════════════════════════════
async def section_g():
    print("\n[G 每次写操作都记一条打码的审计；面板不改配置]")
    conf = {"max_hours": 24, "names": ["小鱼"], "use_llm": False}
    p = plugin(conf, d="g", bot=Bot())
    before = copy.deepcopy(p.config)
    now = M.time.time()
    setup_state(p, now)
    d = (await get(p, "state", open=1))["data"]
    r1, r2, r3, r4 = (row_of(d, g, p) for g in (G1, G2, G3, G4))
    ops = [
        {"op": "set", "ref": r4["ref"], "mode": "quiet", "minutes": 30},
        {"op": "set", "ref": r4["ref"], "mode": "mute", "minutes": 10},
        {"op": "clear", "ref": r4["ref"]},
        {"op": "resident", "ref": r4["ref"], "mode": "quiet"},
        {"op": "resident", "ref": r4["ref"], "mode": "off"},
        {"op": "unignore", "ref": r1["ignore"][0]["ref"]},
        {"op": "unhush", "ref": r1["hush"][0]["ref"]},
        {"op": "clear", "ref": r1["ref"]},
        {"op": "unban", "ref": r2["ref"]},
    ]
    M.WEB_RECHECK_WAIT, keep = 0.3, M.WEB_RECHECK_WAIT
    try:
        for body in ops:
            n0 = len(p.store.log)
            clear_log()
            out = await post(p, body)
            new = [e["text"] for e in list(p.store.log)[n0:]]
            said = LOG.said()
            check(out["status"] == "ok" and new and all("面板里" in t for t in new[:1]) and not leaks(new)
                  and any(new[0] in s for s in said), f"op={body['op']}{'/' + body.get('mode', '') if body.get('mode') else ''}：记了一条打码的审计（「最近发生的」+ 日志）",
                  (new, said[-2:]))
    finally:
        M.WEB_RECHECK_WAIT = keep
    await asyncio.sleep(0.05)
    check(p.config == before, "面板做完这些：插件配置一个字没改（四.6）", (p.config, before))
    out = await get(p, "state")
    log_texts = [e["text"] for e in out["data"]["log"]]
    check(any("面板里设了「安静」30 分钟" in t for t in log_texts) and not leaks(log_texts), "面板「最近发生的」里看得到这些（打码）", log_texts[:4])
    clear_log()
    await p.terminate()


# ════════════════════════════ H known_groups 缓存 ════════════════════════════
async def section_h():
    print("\n[H known_groups：缓存 10 分钟，只在打开面板 / 点刷新时取]")
    real, shift = M.time.time, [0.0]
    M.time.time = lambda: real() + shift[0]
    try:
        bot = Bot()
        p = plugin({}, d="h", bot=bot)
        for _ in range(3):
            await get(p, "state")
        check(bot.n("get_group_list") == 0, "轮询（不带 open）：一次都没去 QQ 取")
        await get(p, "state", open=1)
        await get(p, "state", open=1)
        check(bot.n("get_group_list") == 1, "打开面板两次（10 分钟内）：只取了一次", bot.calls)
        shift[0] = 5 * 60
        await get(p, "state", open=1)
        check(bot.n("get_group_list") == 1, "5 分钟后再打开：还用缓存")
        out = await post(p, {"op": "refresh_groups"})
        check(out["status"] == "ok" and bot.n("get_group_list") == 2 and out["data"]["msg"].startswith("群列表刷新了：4 个群")
              and out["data"]["known"]["n"] == 4, "点「刷新群列表」（refresh_groups）：马上重取", (bot.calls, out["data"].get("msg")))
        out = await post(p, {"op": "refresh_groups"})
        check(bot.n("get_group_list") == 2 and out["data"]["msg"].startswith("刚取过"), "连着点：几秒内不再取（用刚才那份）", out["data"].get("msg"))
        shift[0] += 11 * 60
        await get(p, "state")
        check(bot.n("get_group_list") == 2, "过了 10 分钟，只是轮询：照样不取")
        await get(p, "state", open=1)
        check(bot.n("get_group_list") == 3, "过了 10 分钟再打开面板：重取一次")
        bot.groups.pop(G4)
        shift[0] += 11 * 60
        d = (await get(p, "state", open=1))["data"]
        check(row_of(d, G4, p) is None and d["known"]["n"] == 3, "群列表里没了的群（退了 / 被踢了）：下次取完就不列了")
        out = p._web_action({"op": "refresh_groups"})
        msg = (out.get("data") or {}).get("msg") or ""
        check(out["status"] == "ok" and msg.startswith("刚取过"), "直接调 _web_action 的 refresh_groups：只排上、不等（刚取过就不排）", msg)
        await asyncio.sleep(0.05)
        await p.terminate()

        slow = Bot()

        async def hang(action, **kw):
            slow.calls.append((action, kw))
            await asyncio.sleep(30)

        slow.call_action = hang
        q = plugin({}, d="h2", bot=slow)
        M.KNOWN_WAIT, keep = 0.2, M.KNOWN_WAIT
        try:
            out = await get(q, "state", open=1)
            check(out["status"] == "ok" and out["data"]["known"]["busy"] and out["data"]["known"]["n"] == 0,
                  "QQ 那边卡着：最多等一会儿，先回已有的（正在取）", out["data"].get("known"))
            await get(q, "state", open=1)
            check(slow.n("get_group_list") == 1, "正在取的时候再打开：不另外再取")
            out = await post(q, {"op": "refresh_groups"})
            check(out["status"] == "ok" and "还在取" in out["data"]["msg"], "正在取的时候点刷新：说一声还在取", out["data"].get("msg"))
        finally:
            M.KNOWN_WAIT = keep
        await q.terminate()

        bad = Bot(fail=True)
        r = plugin({}, d="h3", bot=bad)
        out = await get(r, "state", open=1)
        check(out["status"] == "ok" and "取群列表出错（RuntimeError）" in out["data"]["known"]["why"] and out["data"]["groups"] == [],
              "取群列表出错：照样回状态，写明原因", out["data"].get("known"))
        await r.terminate()
        none = plugin({}, d="h4", plats=[])
        out = await get(none, "state", open=1)
        check(out["status"] == "ok" and out["data"]["known"]["why"].startswith("没有 QQ（aiocqhttp）平台") and "WebUI 左侧「机器人」" in out["data"]["known"]["why"], "没有 QQ 平台：写明（还写了去哪加）", out["data"].get("known"))
        await none.terminate()
    finally:
        M.time.time = real
    clear_log()


# ════════════════════════════ I spend 接口 ════════════════════════════
async def section_i():
    print("\n[I spend 接口]")
    p = plugin({}, d="i")
    out = await get(p, "spend")
    d = out.get("data") or {}
    check(out["status"] == "ok" and d["note"] == P.NOTE and d["on"] is False and [r["key"] for r in d["rows"]] == ["decision", "llm"]
          and d["rows"][0]["tokens_text"] == "—（只记次数）" and d["rows"][0]["usd_text"] == "—（只记次数）" and d["summary"] == "今天没额外调模型。",
          "默认（没开问模型）：两行都是 0，决策模型那一路写「—（只记次数）」", d)
    now = M.time.time()
    p.ledger.reserve(M.JUDGE, daily_max=100)
    p.ledger.record(M.JUDGE, model="decision", usage=dict(M.NO_TOKENS))
    p.ledger.reserve(M.JUDGE, daily_max=100)
    p.ledger.record(M.JUDGE, model="p", usage={"prompt_tokens": 120, "completion_tokens": 20})
    for _ in range(M.BRK_FAILS):
        p._brk.fail("llm", now)
    d = (await get(p, "spend"))["data"]
    dec, llm = d["rows"][0], d["rows"][1]
    check(dec["today"]["calls"] == 1 and dec["tokens_text"] == "—（只记次数）" and llm["tokens"] == {"in": 120, "hit": 0, "out": 20}
          and abs(llm["usd"] - 3e-5) < 1e-12 and d["today_calls"] == 2 and "停到" in llm["fail_text"],
          "记了一次决策模型、一次对话模型：决策那行只记次数；对话那行 token 和钱（默认价格折）；熔断写停到几点", (dec, llm))
    q = plugin({"use_llm": True, "judge_provider_id": "cheap", "price_miss": 1.0, "price_hit": 0.5, "price_out": 2.0, "judge_daily_max": 50}, d="i2")
    q.ledger.reserve(M.JUDGE, daily_max=50)
    q.ledger.record(M.JUDGE, model="cheap", usage={"prompt_tokens": 240, "completion_tokens": 40})
    d = (await get(q, "spend"))["data"]
    llm = next(r for r in d["rows"] if r["key"] == "llm")
    check(d["on"] and d["on_text"] == "现在：开着（每天最多 50 次）" and llm["model"] == "指定的模型「cheap」" and llm["today_text"] == "1 / 50"
          and abs(llm["usd"] - 3.2e-4) < 1e-12 and llm["usd_text"] == "$0.0003" and "没命中缓存 1 · 命中缓存 0.5 · 输出 2" in d["price_text"],
          "配了模型和价格：用配置里的价格折（price_miss / price_hit / price_out）、上限按 judge_daily_max", (d["on_text"], llm, d["price_text"]))
    texts = list(strings(d))
    check(not leaks(texts) and isinstance(d["at"], int), "spend 的字里没有 5 位以上的数字", leaks(texts)[:3])
    await p.terminate()
    await q.terminate()
    r = plugin({}, d="i3")
    out = await get(r, "doctor")
    dd = out.get("data") or {}
    check(out["status"] == "ok" and dd.get("items") and set(dd.get("summary") or {}) == {"error", "warn", "info", "ok", "skip"}
          and isinstance(dd.get("headline"), str) and dd["headline"] and isinstance(dd.get("peers"), dict)
          and len(dd["peers"].get("known") or []) == len(M.YT.KNOWN) and "faq" not in dd and "yields" not in dd
          and not leaks(list(strings(dd))),
          "doctor 接口（十.2）：三.2 的结构 + headline + peers（认得 / 装了的同类插件）；不再带整张「哪里不对」表和让路表",
          {k: dd.get(k) for k in ("summary", "headline")})
    await r.terminate()
    clear_log()


# ════════════════════════════ L 真流程：入口闸门拦下一条 → 面板那一行 ════════════════════════════
async def section_l():
    print("\n[L 真流程：入口闸门拦下的那条，出现在那个群的「今天拦下」和最近原因里，也落了盘]")
    p = plugin({}, d="l", bot=Bot())
    await p.initialize()
    now = M.time.time()
    p.store.put_mode(GK1, "quiet", now + 3600, 2, OWNER, "阿木", "群主", "安静一小时", now)
    e = fa.FullEv(comp, LIU, f"今天吃什么 @老王 {G2}", at_me=False, group=G1, role="member", name="大刘", self_id=SELF)
    await p.on_message(e)
    check(e.call_llm is True and not e.stopped, "在安静、没 @ 它：入口闸门只挡了默认的模型请求（不 stop_event）", (e.llm_calls, e.stopped))
    d0 = (await get(p, "state"))["data"]
    r0 = row_of(d0, G1, p) or {}
    check(not r0.get("blocked") and d0["cards"]["blocked_n"] == 0 and not r0.get("recent"),
          "没找它的闲聊：不算「今天拦下」、不进最近原因（AstrBot 本来就不叫模型；复查 1）", (r0.get("blocked"), r0.get("recent")))
    p._gate(e)  # AstrBot 自带的主动回复替这条 request_llm：要叫模型之前那一道拦下 → 这才记
    d = (await get(p, "state"))["data"]
    r1 = row_of(d, G1, p)
    rec = (r1 or {}).get("recent") or [{}]
    check(r1 and r1["blocked"] == {"安静": 1} and rec[0]["why"] == "安静" and rec[0]["who"] == "「大*」(" + p.masker.uid(LIU, remember=False) + ")"
          and "大刘" not in json.dumps(r1, ensure_ascii=False) and not re.search(r"\d{5,}", rec[0]["said"]) and rec[0]["said"].startswith("今天吃什么"),
          "面板那一行：今天拦下 1 条（安静），最近原因里人和原话打过码（号码打掉）", rec)
    check(d["cards"]["blocked"] == {"安静": 1} and d["cards"]["blocked_n"] == 1, "数字卡片跟着加一", d["cards"])
    await p.terminate()
    disk = json.loads((TMP / "l" / M.PLUGIN_NAME / "state.json").read_text(encoding="utf-8"))
    grp = ((disk.get("counts") or {}).get("grp") or {}).get(p._log_key(GK1)) or []
    check(grp and grp[-1]["why"] == "安静" and "大刘" not in json.dumps(disk, ensure_ascii=False), "落盘：state.json 的 counts.grp（只有打过码的）", grp)
    q = plugin({}, d="l", bot=Bot())
    r1 = row_of((await get(q, "state"))["data"], G1, q)
    check(r1 and (r1.get("recent") or [{}])[0].get("why") == "安静", "重启以后：那个群的最近原因还在")
    await q.terminate()
    clear_log()


# ════════════════════════════ M 最多列多少个群 ════════════════════════════
async def section_m():
    print("\n[M state 最多列 PANEL_GROUPS_MAX 个群：有状态的、今天拦过的排在前面，多的只给个数]")
    p = plugin({}, d="m", bot=Bot())
    now = M.time.time()
    setup_state(p, now)
    keep = M.PANEL_GROUPS_MAX
    M.PANEL_GROUPS_MAX = 2
    try:
        d = (await get(p, "state", open=1))["data"]
    finally:
        M.PANEL_GROUPS_MAX = keep
    shows = [g["show"] for g in d["groups"]]
    check(shows == [p.masker.gid(G1, remember=False), p.masker.gid(G2, remember=False)] and d["groups_more"] == 2,
          "只列前 2 个（有状态的两个），另给「还有 2 个」", (shows, d.get("groups_more")))
    check(p.masker.reveal(p.masker.key("k", GK4)) is None and p.masker.reveal(p.masker.key("k", GK1)) == GK1,
          "没列出来的群不登记 ref（不挤掉 Masker 的 ref 表；reveal 也不认）")
    d = (await get(p, "state"))["data"]
    g4 = row_of(d, G4, p)
    check(g4 and re.fullmatch(r"k:[a-z]{12}", g4["ref"]) and p.masker.reveal(g4["ref"]) == GK4, "列出来了就有 ref，按钮认得")
    await p.terminate()
    clear_log()


# ════════════════════════════ N 统一做法十一：这一阵、面板改配置、体检的「去改」════════════════════════════
class SaveConf(dict):
    """假的 AstrBotConfig：save_config 记次数（面板改配置走它；两版都不重载插件）"""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.saves = 0

    def save_config(self, replace_config=None):
        self.saves += 1


def plugin_conf(conf, d, bot=None, admins=()):
    DATA[0] = TMP / d
    ctx = PanelCtx(plats=[Plat(bot)] if bot is not None else [], admins=admins)
    return M.FatfishGroupAdmin(ctx, conf)


async def section_n():
    print("\n[N 统一做法十一：「这一阵」（所有群 / 单个群 / 别理他：到点恢复、撤销、重启还在）、面板改配置（白名单、save_config 不重载）、体检的「去改」]")
    conf = SaveConf({"max_hours": 24, "quiet_default_min": 30, "names": ["小鱼"], "use_llm": False, "judge_daily_max": 100})
    p = plugin_conf(conf, "n", bot=Bot(), admins=[LIU])
    now = M.time.time()
    d = (await get(p, "state", open=1))["data"]
    check(d["holds"] == {"rows": [], "n": 0} and d["all"] is None and d["conf_overridden"] == []
          and d["hold_cfg"]["hours"] == [0.5, 1, 2, 4, 8, 24, "morning"] and d["hold_cfg"]["default"] == 0.5,
          "state 带「这一阵」要的：现在没有临时设置；时长档 = 没说多久时的默认时长（30 分钟）+ 1/2/4/8/24 小时 + 到明早 8 点（跟配置走）",
          {k: d.get(k) for k in ("holds", "all", "hold_cfg", "conf_overridden")})
    r4 = row_of(d, G4, p)
    check(r4 and any(g["ref"] == r4["ref"] for g in d["seen"]), "选群下拉（seen）：群列表里的群也在，ref 跟按钮用的一样", d["seen"][:2])

    print("  —— 所有群安静 2 小时（fk.Holds，*）")
    n0 = len(p.store.log)
    clear_log()
    out = await post(p, {"op": "hold", "kind": "quiet", "scope": "*", "hours": 2})
    dd = out["data"]
    check(out["status"] == "ok" and dd["msg"].startswith("好了：所有群安静，到 ") and "（2 小时）自己恢复。" in dd["msg"]
          and dd["msg"].endswith("群主、群管理员在群里撤不掉；要撤点「这一阵」里的「撤销」。") and dd["undo"] == {"op": "unhold", "id": "quiet|*"},
          "设好了：回执写到几点、谁撤不掉、怎么撤；带撤销", dd.get("msg"))
    rows = dd["holds"]["rows"]
    check(len(rows) == 1 and rows[0]["where"] == "所有群" and rows[0]["what"] == "安静" and 7100 < rows[0]["left"] <= 7200
          and rows[0]["undo"] == {"op": "unhold", "id": "quiet|*"} and dd["all"]["mode"] == "quiet",
          "「现在临时生效的」列出来（所有群 · 安静 · 到几点 · 还剩多久 · 撤销）；state.all 给「有状态的群」那一块第一行", rows)
    new = [e["text"] for e in list(p.store.log)[n0:]]
    check(new and new[0].startswith("所有群：面板设了「安静」，到 ") and not leaks(new) and any(new[0] in s for s in LOG.said()),
          "设：记一笔「最近发生的」+ 一行日志（打码，只有「所有群」）", new)
    m4 = p.store.mode(GK4)
    check(m4 and m4["mode"] == "quiet" and m4.get("all") and p.group_state(G4)["mode"] == "quiet"
          and p.may_speak(G4, WANG, addressed=False) == (False, "群管让它安静着") and p.may_speak(G4, WANG, addressed=True) == (True, ""),
          "所有群那层真的生效：没记录的群也在安静（只回 @）；group_state / may_speak（兄弟插件问的）也认", (m4, p.group_state(G4)))
    check(p.store.groups_with_state() == [] or GK4 not in p.store.groups_with_state(), "「有状态的群」不把所有群都列一遍（那层单独一行）")
    t = M.time.time()
    check(p.store.clear_mode(GK4, 2, t)["how"] == "denied" and p.store.put_mode(GK4, "quiet", t + 600, 2, OWNER, "阿木", "群主", "安静", t)["how"] == "kept",
          "按 AstrBot 管理员算：群主在群里说「可以说话了」撤不掉、「安静 10 分钟」本来就管得更久（kept）")
    r = p.store.put_mode(GK4, "mute", t + 600, 2, OWNER, "阿木", "群主", "闭嘴", t)
    check(r["how"] == "set" and p.store.mode(GK4)["mode"] == "mute", "往严了加照样行：群主让它静音 → 静音（更严的那层赢）")
    r = p.store.clear_mode(GK4, 2, t)
    check(r["how"] == "partial" and (r.get("now") or {}).get("all") and p.store.mode(GK4)["mode"] == "quiet",
          "群主撤了自己的静音 → 回到所有群那层的安静（partial）", r)
    check(p.holds.text(t).startswith("临时 1 条：所有群安静（到 "), "/说了算 第一行下面那句：「临时 1 条：所有群安静（到 …）」", p.holds.text(t))
    p._save(force=True)
    p2 = plugin_conf(SaveConf(conf), "n", bot=Bot())
    m = p2.store.mode(GK4)
    check(m and m["mode"] == "quiet" and m.get("all"), "重启（新的插件实例读同一个数据目录）：所有群那层还在（存在 state.json 的 holds 一节）", m)
    await p2.terminate()
    n0 = len(p.store.log)
    out = await post(p, {"op": "unhold", "id": "quiet|*"})
    new = [e["text"] for e in list(p.store.log)[n0:]]
    check(out["status"] == "ok" and out["data"]["msg"].startswith("撤销了：所有群安静（原来到 ") and p.store.mode(GK4) is None
          and out["data"]["holds"]["n"] == 0 and new and new[0].startswith("所有群：面板撤销了「安静」"),
          "撤销：恢复、回执、审计", (out["data"].get("msg"), new))
    p.holds.add("mute", "*", hours=1, now=M.time.time() - 7200)
    n0 = len(p.store.log)
    check(p.store.mode(GK4) is None and any("到点了" in e["text"] for e in list(p.store.log)[n0:]),
          "到点懒失效：读的时候清掉、记一笔「到点了，恢复」（重启以后照算）")

    print("  —— 单个群 N 小时（跟按钮 set 一样，按 AstrBot 管理员记）、别理他 N 小时（人只传 ref）")
    out = await post(p, {"op": "hold", "kind": "mute", "scope": r4["ref"], "hours": 2})
    m = p.store.mode(GK4)
    rows = out["data"]["holds"]["rows"]
    check(out["status"] == "ok" and m and m["mode"] == "mute" and m["by"] == "面板" and 7100 < m["until"] - M.time.time() <= 7200
          and out["data"]["undo"] == {"op": "clear", "ref": r4["ref"]} and [x["id"] for x in rows] == [r4["ref"]],
          "单个群静音 2 小时：设上、带撤销、列进「现在临时生效的」", (m, rows))
    out = await post(p, {"op": "unhold", "id": r4["ref"]})
    check(out["status"] == "ok" and p.store.mode(GK4) is None, "撤销（单个群）= 解除", out["data"].get("msg"))
    out = await post(p, {"op": "hold", "kind": "quiet", "scope": r4["ref"], "hours": 99})
    check(out["status"] == "ok" and "按「安静 / 静音最长几小时」截了" in out["data"]["msg"], "超过「最长几小时」：截了、照实说", out["data"].get("msg"))
    await post(p, {"op": "clear", "ref": r4["ref"]})
    p._saw(GK1, WANG, "老王")
    p._saw(GK1, LIU, "大刘")
    d = (await get(p, "state"))["data"]
    ppl = d["people"]
    wang = next((x for x in ppl if p.masker.uid(WANG, remember=False) in x["show"]), None)
    liu = next((x for x in ppl if p.masker.uid(LIU, remember=False) in x["show"]), None)
    check(wang and liu and all(re.fullmatch(r"i:[a-z]{12}", x["ref"]) for x in ppl) and not leaks(list(strings(ppl))),
          "「别理谁」下拉：这次运行在群里说过话的人，只有 ref（「i:…」）和打码的名字、编号", ppl)
    out = await post(p, {"op": "hold", "kind": "ignore", "who": wang["ref"], "hours": 2})
    ig = p.store.ignored(GK1, WANG)
    check(out["status"] == "ok" and ig and ig["by"] == "面板" and out["data"]["msg"].startswith("好了：") and "先不理" in out["data"]["msg"]
          and out["data"]["undo"]["op"] == "unignore" and any(x["kind"] == "ignore" for x in out["data"]["holds"]["rows"]),
          "别理他 2 小时：查过身份（群员）才设，按面板记，带撤销、列进「现在临时生效的」", (ig, out["data"].get("msg")))
    out = await post(p, {"op": "unhold", "id": out["data"]["undo"]["ref"]})
    check(out["status"] == "ok" and not p.store.ignored(GK1, WANG), "撤销（别理他）")
    out = await post(p, {"op": "hold", "kind": "ignore", "who": liu["ref"], "hours": 2})
    check(out["status"] == "error" and "是AstrBot 管理员" in out["message"] and not p.store.ignored(GK1, LIU),
          "别理他：不对 AstrBot 管理员 / 群主 / 群管理员用", out)
    out = await post(p, {"op": "hold", "kind": "ignore", "who": "i:nopenopenope", "hours": 2})
    check(out["status"] == "error" and out["message"] == M.STALE, "认不出的 ref：页面过期了", out)
    check((await post(p, {"op": "hold", "kind": "zz", "scope": "*", "hours": 1}))["status"] == "error"
          and (await post(p, {"op": "hold", "kind": "quiet", "scope": "*", "hours": "两小时"}))["message"] == "时长看不懂：写小时数（比如 2）"
          and (await post(p, {"op": "unhold", "id": "x"}))["status"] == "error", "看不懂的 kind / 时长 / id：error、一句人话")

    print("  —— 面板改配置（set_conf：白名单 + 按 schema 校验 + save_config，不重载插件）")
    n0 = len(p.store.log)
    out = await post(p, {"op": "set_conf", "key": "judge_daily_max", "value": 50})
    dd = out["data"]
    check(out["status"] == "ok" and conf["judge_daily_max"] == 50 and p.config is conf and conf.saves == 1
          and dd["msg"].startswith("改好了：「拿不准时问模型：每天最多几次」100 → 50，马上生效（不用重载插件）。")
          and dd["undo"] == {"op": "set_conf", "key": "judge_daily_max", "value": 100},
          "改每日上限：改的是插件手上那同一个配置对象、save_config 一次；回执逐字对、带撤销", dd.get("msg"))
    new = [e["text"] for e in list(p.store.log)[n0:]]
    check(new and new[0] == "面板里改了配置「拿不准时问模型：每天最多几次」：100 → 50（save_config，不用重载插件）", "审计：改了什么、原来是什么", new)
    errs = [(await post(p, b))["message"] for b in (
        {"op": "set_conf", "key": "names", "value": ["x"]}, {"op": "set_conf", "key": "use_llm", "value": True},
        {"op": "set_conf", "key": "judge_daily_max", "value": 10 ** 6}, {"op": "set_conf", "key": "judge_provider_id", "value": "nope"},
        {"op": "set_conf", "key": "enabled", "value": "off"})]
    check(errs == ["这一项不能在面板里改：去插件配置里改（插件卡片上的齿轮）"] * 2 + ["要在 0～9999 之间", "找不到模型「nope」：刷新一下页面再选", "要选开或关"]
          and conf.saves == 1 and "use_llm" not in [k for k, v in conf.items() if v is True],
          "白名单外的（名单、花钱的开关）不改；越界、找不到的模型、类型不对的不改、不写盘", errs)
    out = await post(p, {"op": "set_conf", "key": "enabled", "value": False})
    check(out["status"] == "ok" and conf["enabled"] is False and (await post(p, {"op": "hold", "kind": "quiet", "scope": "*", "hours": 1}))["status"] == "error",
          "改开关：体检指着的「开启」能在面板关；关着时「这一阵」不让设（设了也不生效）")
    doc = (await get(p, "doctor"))["data"]
    en = next((x for x in doc["items"] if x["id"] == "core.enabled"), {})
    check(en.get("go", {}).get("kind") == "conf" and en["go"]["key"] == "enabled" and en["go"]["value"] is False and en["go"]["type"] == "bool"
          and en["go"]["hash"] == "/extension?open_config=astrbot_plugin_fatfish_groupadmin",
          "体检的「去改」：「开启」关着那一条带 kind=conf 的控件（面板就地打开），也给配置页的直达地址", en.get("go"))
    await post(p, {"op": "set_conf", "key": "enabled", "value": True})
    conf["judge_daily_max"] = 100  # 配置弹窗先开着、后点了保存：整份旧值盖回去
    d = (await get(p, "state"))["data"]
    check([x["key"] for x in d["conf_overridden"]] == ["judge_daily_max"] and d["conf_overridden"][0]["want"] == 50,
          "被配置弹窗盖回去：state.conf_overridden 列出来（面板顶上挂一条「再改一次」「知道了」）", d["conf_overridden"])
    out = await post(p, {"op": "conf_ack", "key": "judge_daily_max"})
    check(out["status"] == "ok" and out["data"]["conf_overridden"] == [], "「知道了」以后不再提示")
    links = [x for x in doc["items"] if (x.get("go") or {}).get("kind") == "link"]
    check(all(x.get("ref") for x in links) and all(x["go"]["hash"].startswith("/") or not x["go"]["hash"] for x in links)
          and not [x["id"] for x in doc["items"] if x.get("ref") and not x.get("go")],
          f"体检每一条有 ref 的都带「去改」（{len(links)} 条是复制直达地址 + 点法）", [x["id"] for x in doc["items"] if x.get("ref") and not x.get("go")])
    await p.terminate()
    q = plugin_conf(SaveConf({"use_llm": True, "judge_provider_id": "gone"}), "n2", bot=Bot())
    doc = (await get(q, "doctor"))["data"]
    mj = next((x for x in doc["items"] if x["id"] == "model.judge"), {})
    check(mj.get("status") == "error" and mj["go"]["kind"] == "conf" and mj["go"]["special"] == "select_provider" and "models" in doc
          and any(m["id"] == "gone" and m["missing"] for m in doc["models"]),
          "选的模型找不到 → 体检那条带选模型的下拉（models 里标着「现在找不到」）", (mj.get("go"), doc.get("models")))
    await q.terminate()
    clear_log()


# ════════════════════════════ J 页面 ════════════════════════════
def section_j():
    print("\n[J 页面：共用的面板外壳 fishkit_panel.js + 本插件的几块（统一做法十.2）；不引外网、不用浏览器存储]")
    html = (ROOT / "views" / "panel" / "index.html").read_text(encoding="utf-8")
    shell_p = ROOT / "views" / "panel" / "fishkit_panel.js"
    shell = shell_p.read_text(encoding="utf-8") if shell_p.is_file() else ""
    both = html + shell
    ext = re.findall(r"<(?:script|link|img|iframe|source|video|audio|embed|object)\b[^>]*\b(?:src|href|data)\s*=\s*[\"']?(?:https?:)?//", both, re.I)
    check(not ext, "没有外网的脚本 / 样式 / 图片 / iframe（离线用不了，还会把管理员的 IP 发出去）", ext[:3])
    srcs = re.findall(r"<script\b[^>]*\bsrc\s*=\s*[\"']([^\"']+)[\"']", html, re.I)
    check(srcs == ["fishkit_panel.js"] and shell, "index.html 只引同目录的 fishkit_panel.js（相对路径：两个版本都按带 token 的路径发页面）", srcs)
    master = ROOT.parent / "_fishkit" / "panel_shell.js"
    if master.is_file():
        check(master.read_bytes() == shell_p.read_bytes(), "fishkit_panel.js 跟 _fishkit/panel_shell.js 逐字节一样（插件里不改它）")
    else:
        print("  [没测] 旁边没有 _fishkit 主副本（单独的插件仓库里正常）")
    check(not re.search(r"url\(\s*[\"']?(?:https?:)?//|@import|<link\b", both, re.I), "没有外链的字体 / 样式（url(//…)、@import、<link>）")
    check(not re.search(r"\bfetch\s*\(|XMLHttpRequest|WebSocket|EventSource|navigator\.sendBeacon", both), "不自己发网络请求（只走 AstrBot 的桥）")
    check(not re.search(r"localStorage|sessionStorage|indexedDB|document\.cookie", both),
          "不用 localStorage / sessionStorage / IndexedDB / cookie（插件页在 sandbox iframe 里，一碰就抛 SecurityError）")
    check("AstrBotPluginView" in shell and all(f'apiGet("{e}"' in shell for e in ("state", "doctor", "spend")) and 'apiPost("action"' in shell,
          "外壳只用两个版本都有的桥 AstrBotPluginView（apiGet / apiPost），state / doctor / spend / action 四个接口都用到")
    check("FishPanel.mount(" in html and 'name: "群管说了算"' in html and 'repo: "github.com/Vegra85/astrbot_plugin_fatfish_groupadmin"' in html
          and "openParams: { open: 1 }" in html and re.search(r"poll:\s*15\b", html) and "isState" in html,
          "index.html 调 FishPanel.mount：中文名、仓库地址、打开时带 open=1（取群列表）、15 秒轮询、action 回的是新 state")
    check(not re.search(r"data-tab=|哪里不对|>体检<|>花费<", html) and 'main: { title: "有状态的群"' in html
          and 'key: "groups"' in html and 'key: "blocked"' in html and "debug:" in html,
          "没有「体检 / 花费 / 哪里不对」页签；「最有用的那一块」= 有状态的群；各个群、今天拦下的是折叠块；排查用放最近发生的")
    check("g.state" in html and "现在没有哪个群在安静、静音或被 QQ 禁言" in html, "「有状态的群」只列 state 的群；空的时候一句话，不画一屏的「正常」")
    check("号码和群名默认打码；面板只给 AstrBot 管理员看" in shell and "正在显示完整号码和群名，截图前记得关" in shell and "显示完整号码" in shell
          and "秒前更新" in shell and "配置：左侧「插件」→「鱼力max · " in shell and "卡片底部的齿轮（插件配置）" in shell
          and "常见问题：README「常见问题」" in shell,
          "外壳：页脚那几句、黄条那句、顶栏「显示完整号码」开关和「x 秒前更新」")
    check('html[data-theme=\\"dark\\"]' in shell and "overflow-x:auto" in shell.replace(" ", ""),  # 外壳的 CSS 写在 JS 字符串里（引号转义了）
          "颜色跟 html[data-theme=\"dark\"] 走；表格外面套横向滚动")
    check("visibilityState" in shell and re.search(r"FULL_SEC\s*=\s*5\s*\*\s*60", shell) and re.search(r"i\s*<\s*50", shell)
          and re.search(r"Math\.min\(20,\s*Math\.max\(10,", shell),
          "外壳：轮询夹到 10～20 秒、标签页不在前台时暂停、5 分钟自动关、等桥最多 5 秒（50 × 100 毫秒）")
    check(re.search(r"\{\s*full:\s*1\s*\}", shell) and re.search(r"\{\s*fresh:\s*1\s*\}", shell) and "refresh_groups" in html,
          "开关打开那一下带 full=1 + fresh=1、开着时轮询和按钮都带 full=1；有「刷新群列表」")
    check(re.search(r"ref:\s*g\.ref", html) and re.search(r"ref:\s*h\.ref", html) and re.search(r"ref:\s*x\.ref", html) and "g.show" in html
          and not re.search(r"\bg\.(gk|gid)\b|\bh\.uid\b|data-gk|data-uid", html), "按钮只带 ref，显示用 show")
    ops = set(re.findall(r'op:\s*"([a-z_]+)"', html))
    check({"set", "clear", "resident", "unhush", "unignore", "unban", "refresh_groups"} <= ops and ops <= set(M.WEB_OPS),
          "页面用到的 op 都在后端的白名单里（安静 / 静音、解除、常驻、撤、清禁言记录、刷新群列表）", sorted(ops))
    check("ask: residentAsk(" in html, "「常驻安静 / 常驻静音」先在页面里问一句（插件页没有弹窗权限，用外壳的 ask）")
    check(not re.search(r"\d{6,}", both), "页面里没有 6 位以上的连续数字")
    check(html.count("<script") == 2 and "</html>" in html.strip()[-10:], "两段 <script>：一段引外壳、一段内联的本插件部分")


# ════════════════════════════ K 整个文件的隐私 ════════════════════════════
def section_k():
    print("\n[K 整个文件：日志、默认的接口返回里没有号码和名字]")
    clear_log()
    lines = [s for _, s in ALL]
    bad = [s for s in lines if re.search(r"\d{5,}", s) or any(w in s for w in SECRET)]
    check(len(lines) >= 10 and not bad, f"整个文件的 {len(lines)} 行日志：没有 5 位以上的数字、没有测试名字和群名", bad[:3])
    bad_json = []
    for e, q, o in RESP:
        try:
            json.loads(json.dumps(o, ensure_ascii=False, allow_nan=False))
        except (TypeError, ValueError) as ex:
            bad_json.append((e, q, repr(ex)))
    check(not bad_json and len(RESP) >= 60, f"{len(RESP)} 次接口返回都能按严格 JSON 写出去（没有无穷大、NaN，没有 set）", bad_json[:3])
    plain = [(e, q, o) for e, q, o in RESP if not str(q.get("full") or "") and q.get("op") != "reveal"]
    bad = [(e, s) for e, q, o in plain for s in strings(o) if leaks([s])]
    check(len(plain) >= 40 and not bad, f"{len(plain)} 次不带 full=1 的接口返回：字符串里没有号码、名字、完整群名", bad[:3])


async def main():
    section_a()
    await section_b()
    await section_c()
    await section_d()
    await section_e()
    await section_f()
    await section_g()
    await section_h()
    await section_i()
    await section_l()
    await section_m()
    await section_n()
    section_j()
    section_k()


try:
    asyncio.run(main())
finally:
    shutil.rmtree(TMP, ignore_errors=True)

ok = sum(1 for c, _ in RES if c)
bad = [m for c, m in RES if not c]
print("\n" + "=" * 60 + f"\n  结果：{ok} 项过了" + (f"，{len(bad)} 项没过" if bad else "，全过"))
for m in bad:
    print("    -", m)
print("=" * 60)
sys.exit(1 if bad else 0)
