#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""体检（groupadmin-10，统一做法三；不用装 AstrBot）：python tests/test_checkup.py [插件目录 默认上一层]

  A 每条规则触发 / 不触发各一例（core/checkup.py 是纯函数：直接喂「事实」）
  B run_all：单项抛异常 → skip「这一项查不了」，不影响别的项；某一样事实读不出（Err）→ 用到它的那几项变 skip
  C to_chat / to_log / summary_line：最多 6 条、错误在前、「还有 N 条」、没有 emoji、没有 5 位以上的数字；to_log 只出问题行 + 一行汇总
  D 每个 plugin: 引用在 _conf_schema.json 里真有、中文名一字不差；指向高级项的写了「先打开「显示高级项」」；astrbot: 引用都有位置
  E 让路表每一行字段齐全；「哪里不对」表第一行「装了没反应」、最后一行指向体检；README 用的两张 Markdown 表
  F 数字配置的范围跟 main.py 里 self._c(键, 默认, 最小, 最大) 夹的一样；enabled 的 hint 指向 /说了算 体检
  G 走真 main.py：/说了算 体检 的权限 —— AstrBot 管理员私聊看全部；群主 / 群管理员只看 global 和本群；普通群友、别家 AI 被拒
  H 同一个群 30 秒只回一次（不回的那次也不让 AstrBot 交给模型）；结果缓存 60 秒；/说了算 头一行有体检汇总
  I 开机只记问题行 + 一行汇总；冷启动时平台还没加载 → 那一项「查不了」，平台加载完再跑一次；让路表从 get_all_stars 认、装卸插件时作废；
    面板 doctor 接口（结构同三.2，带「哪里不对」和让路表，没有内部字段、没有号码）
  J 只读：体检不写盘、不调模型、不发消息；整个文件的日志和回复里没有号码、没有群友名字
号码都是编的（5 位以内），名字也是编的。
"""

import asyncio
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
TMP = Path(tempfile.mkdtemp(prefix="ga_doc_"))
DATA = [TMP / "a"]


def check(cond, msg, why=""):
    RES.append((bool(cond), msg))
    print(("  [过]   " if cond else "  [没过] ") + msg + ("" if cond or not why else f"\n           {str(why)[:900]}"))
    return bool(cond)


class Req:
    query = {}


WEB = types.ModuleType("astrbot.api.web")
WEB.request = Req()
WEB.__spec__ = importlib.machinery.ModuleSpec("astrbot.api.web", None)  # find_spec 认得：面板接口会注册
M, LOG, comp = fa.install(lambda: DATA[0])
sys.modules["astrbot.api.web"] = WEB
sys.modules["astrbot"].__version__ = "4.29.4"
fk, CK, YT = M.fk, M.CK, M.YT
ROOT = Path(M.__file__).resolve().parent
SCHEMA = json.loads((ROOT / "_conf_schema.json").read_text(encoding="utf-8"))
# 版本号不写死（统一做法六.5）：跟 metadata.yaml 走（「v0.2.0」这种带 v 的写法）
META_VER = re.search(r"^version:\s*['\"]?(v?[^'\"\s]+)", (ROOT / "metadata.yaml").read_text(encoding="utf-8"), re.M).group(1)
ALL = []  # 整个文件的日志（J 段查隐私）
REPLIES = []  # 整个文件的指令回复（J 段查隐私）

GID, GID2, SELF = "7001", "7002", "10000"
OWNER, ADMIN, ORANGE, WANG, ASTR, BOTX = "10001", "10002", "20002", "30003", "40004", "50005"
NAMES = {OWNER: "阿木", ADMIN: "阿珍", ORANGE: "小橙", WANG: "老王", ASTR: "大刘", BOTX: "小机"}
ROLES = {OWNER: "owner", ADMIN: "admin", BOTX: "owner"}
GK, GK2 = "napcat:" + GID, "napcat:" + GID2
EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿⬀-⯿️]")
BIG = "8" * 7  # 运行时拼出来的长数字（文件里不写 6 位以上的数）


def clear_log():
    ALL.extend(LOG.lines)
    LOG.clear()


def strings(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for k, v in x.items():
            yield str(k)
            yield from strings(v)
    elif isinstance(x, (list, tuple)):
        for v in x:
            yield from strings(v)


# ════════════════════════════ 纯函数那一半：喂事实 ════════════════════════════
def base(**over):
    """一切正常的那份事实（跑出来没有错误、警告、提示）；over 覆盖某几样"""
    f = {
        "plugin": M.PLUGIN_NAME, "name": M.DISPLAY, "version": f"v{M.VERSION}", "astrbot": "4.29.4", "at": 1000, "booting": False,
        "config": {"enabled": True, "owner_counts": True, "admin_counts": True, "astrbot_admin_counts": True, "names": ["小鱼"]},
        "schema": SCHEMA,
        "platforms": {"qq": [{"connected": True, "n": 1}], "configured": [{"type": "aiocqhttp", "enable": True}]},
        "session": None,
        "caps": {"temp_part": True, "steering": "same_sender", "tool_hook": True, "stop_turns": None, "web": True, "web_why": "",
                 "busy": "n/a", "run_end_reason": False},
        "judge": {"on": False, "today": 0, "max": 100, "max_chat": 30, "decision_api": True, "decision_calls": 0, "off_until_text": "",
                  "decision_off_until_text": "", "pid_exists": None, "decision_ready": True, "providers_loaded": True},
        "store": {"health": "", "last_write_hm": "14:30", "last_write_ago": 120},
        "tz": {"name": "Asia/Shanghai", "zoneinfo_ok": True, "doctor": ""},
        "profiles": [{"name": "默认", "cfg": {"provider_settings": {"streaming_response": False},
                                             "platform_settings": {"unique_session": False}, "admins_id": [ASTR]}}],
        "stream_seen": 0,
        "yields": [],
        "angel": {"words": None},
        "family": {"aiguard": {"installed": True, "api": True}, "alive": {"installed": False}, "catchup": {"installed": False}},
        "custom": {"configured": False, "count": 0, "skipped": [], "conflicts": []},
        "resident": [],
        "tasks": {"let": 0, "blocked": 0},
    }
    for k, v in over.items():
        f[k] = v
    return f


def cfg(**kw):
    c = dict(base()["config"])
    c.update(kw)
    return c


def judge(**kw):
    j = dict(base()["judge"])
    j.update(kw)
    return j


def caps(**kw):
    c = dict(base()["caps"])
    c.update(kw)
    return c


def prof(name="默认", **kw):
    c = {"provider_settings": {"streaming_response": False}, "platform_settings": {"unique_session": False}, "admins_id": [ASTR]}
    c.update(kw)
    return {"name": name, "cfg": c}


def run(**over):
    return CK.run_all(base(**over))


def one(rep, iid):
    return next((x for x in rep["items"] if x["id"] == iid), None)


def st(rep, iid):
    x = one(rep, iid)
    if x is None:
        return None
    return "tip" if x["status"] == "ok" and x.get("tip") else x["status"]


ITEMS = []  # A 段跑出来的每一项（D 段拿去对引用）


def got(rep):
    ITEMS.extend(rep["items"])
    return rep


def row(key):
    return dict(next(r for r in YT.KNOWN if r["key"] == key), found=f"astrbot_plugin_{key}")


def section_a():
    print("[A 每条规则：触发 / 不触发]")
    r = got(run())
    s = r["summary"]
    check(s["error"] == 0 and s["warn"] == 0 and s["tip"] == 0 and s["ok"] > 15,
          f"一切正常的那份：没有错误、警告、提示（{s['ok']} 项正常、{s['skip']} 项查不了）",
          [(x["id"], x["status"], x["title"]) for x in r["items"] if x["status"] != "ok" or x.get("tip")])
    check(all(set(x) >= {"id", "group", "status", "title", "now", "why", "fix", "where", "ref", "scope"} for x in r["items"]),
          "每一项都有三.2 的十个字段", [x for x in r["items"] if len(x) < 10][:2])
    check(set(r) >= {"plugin", "name", "version", "astrbot", "at", "summary", "items"} and r["astrbot"] == "4.29.4",
          "结果有三.2 的顶层字段", list(r))

    # 本插件自己的：三个「谁说了算」
    r = got(run(config=cfg(owner_counts=False, admin_counts=False, astrbot_admin_counts=False)))
    check(st(r, "own.who") == "error" and "没人能让它安静" in one(r, "own.who")["title"], "三个「谁说了算」全关 → 错误「没人能让它安静」")
    r = got(run(config=cfg(owner_counts=False, admin_counts=False)))
    check(st(r, "own.who") == "ok" and one(r, "own.who")["title"] == "谁说了算：AstrBot 管理员", "开着一个 → 正常，写着谁说了算")

    # 平台
    r = got(run(platforms={"qq": [], "configured": []}))
    check(st(r, "core.platform") == "error" and "没有 QQ" in one(r, "core.platform")["title"], "没有 aiocqhttp → 错误")
    r = got(run(platforms={"qq": [], "configured": [{"type": "aiocqhttp", "enable": False}]}))
    check(st(r, "core.platform") == "error" and "关着" in one(r, "core.platform")["title"], "配了 QQ 平台但没启用 → 错误「关着」")
    r = got(run(platforms={"qq": [], "configured": [{"type": "aiocqhttp", "enable": True}]}, booting=True))
    check(st(r, "core.platform") == "skip", "冷启动（平台还没加载）、配了 QQ → 查不了（加载完再查），不报错")
    r = got(run(platforms={"qq": [], "configured": None}, booting=True))
    check(st(r, "core.platform") == "skip", "冷启动、配置读不到 → 也是查不了")
    r = got(run(platforms={"qq": [], "configured": [{"type": "aiocqhttp", "enable": True}]}))
    check(st(r, "core.platform") == "error" and "没跑起来" in one(r, "core.platform")["title"], "平台加载完了还没有 → 错误「没跑起来」")
    r = got(run(platforms={"qq": [{"connected": False, "n": 0}], "configured": None}))
    check(st(r, "core.platform") == "warn" and "没连上" in one(r, "core.platform")["title"], "有 QQ 平台、NapCat 没连上 → 警告")
    r = got(run(platforms={"qq": [{"connected": True, "n": 2}], "configured": None}))
    check(st(r, "core.platform") == "ok" and "连着 2 个号" in one(r, "core.platform")["now"], "连上了 → 正常（连着几个号）")
    r = got(run(platforms={"qq": [{"connected": None, "n": 0}], "configured": None}))
    check(st(r, "core.platform") == "ok" and "还没查" in one(r, "core.platform")["now"], "还没查过连没连上 → 正常（写着还没查）")

    # 总开关
    r = got(run(config=cfg(enabled=False)))
    check(st(r, "core.enabled") == "error" and one(r, "core.enabled")["ref"] == "plugin:enabled", "总开关关着 → 错误，指向「开启 鱼力max · 群管说了算」")

    # 流式输出（每一份配置文件都查）
    r = got(run(profiles=[prof(provider_settings={"streaming_response": True})]))
    x = one(r, "astrbot.streaming")
    check(st(r, "astrbot.streaming") == "warn" and "发送前复查拦不到流式回复" in x["why"] and "「它刚回了谁」" in x["why"],
          "开了流式 → 警告「发送前复查拦不到流式回复；不 @ 的「别接我的话」拿不到「它刚回了谁」」", x)
    r = got(run(profiles=[prof(provider_settings={"streaming_response": True, "unsupported_streaming_strategy": "turn_off"})]))
    check(st(r, "astrbot.streaming") == "ok", "开着但「不支持流式回复的平台」选了关闭 → QQ 上不流式，正常")
    check(st(run(), "astrbot.streaming") == "ok", "关着 → 正常")
    r = got(run(profiles=[prof("默认"), prof("测试群用", provider_settings={"streaming_response": True})]))
    check(st(r, "astrbot.streaming@0") == "ok" and st(r, "astrbot.streaming@1") == "warn"
          and "（配置文件「测试群用」）" in one(r, "astrbot.streaming@1")["title"], "两份配置文件：每份都查，写着是哪份")
    r = got(run(profiles=[prof(provider_settings={"streaming_response": True})], stream_seen=2))
    check("今天 2 个群出现过流式的一轮" in one(r, "astrbot.streaming")["now"], "今天见过流式的一轮：写进「现在」")

    # 隔离对话、admins_id
    r = got(run(profiles=[prof(platform_settings={"unique_session": True})]))
    check(st(r, "astrbot.unique_session") == "tip", "开了隔离对话 → 提示")
    r = got(run(profiles=[prof(admins_id=["astrbot"])]))
    x = one(r, "astrbot.admins")
    check(st(r, "astrbot.admins") == "tip" and "astrbot" in x["now"] and "plugin:astrbot_admin_counts" in x.get("refs", []),
          "admins_id 里没有数字 QQ、「AstrBot 管理员说了算」开着 → 提示", x)
    check(st(run(), "astrbot.admins") == "ok", "admins_id 里有 QQ 号 → 正常（只写几个，不写号码）")
    check(ASTR not in json.dumps(run()["items"], ensure_ascii=False), "admins_id 里的号码不进体检结果")
    r = got(run(profiles=[prof(admins_id=["astrbot"])], config=cfg(astrbot_admin_counts=False)))
    check(one(r, "astrbot.admins") is None, "「AstrBot 管理员说了算」关着 → 不查 admins_id")

    # 让路表
    for key in ("proactive_chat", "shutup"):
        r = got(run(yields=[row(key)]))
        x = one(r, f"yield.{key}")
        check(st(r, f"yield.{key}") == "warn" and x["why"] and x["fix"] and "不替你改" in x["where"],
              f"装了 {key} → 警告（写着会怎样、去它哪项关，只提示不替你改）", x)
    check(st(run(), "yield.none") == "ok" and one(run(), "yield.proactive_chat") is None, "都没装 → 一条正常「没装跟本插件打架的插件」")
    r = got(run(yields=[row("antipromptinjector")]))
    check(st(r, "yield.antipromptinjector") == "ok", "装了通用防注入 → 正常（别的注入交给它）")
    for key in ("qqmind", "self_evolution", "private_companion", "quiet_mode", "spectrecore"):
        got(run(yields=[row(key)]))

    # 天使之心的掌嘴词
    r = got(run(yields=[row("angel_heart")], angel={"words": ["闭嘴", "安静"]}))
    x = one(r, "yield.angel_heart")
    check(st(r, "yield.angel_heart") == "warn" and "任何人都能触发（子串匹配，「不用再闭嘴了」也算）" in x["why"]
          and "想只听群管的就把它清空" in x["fix"] and "「闭嘴」" in x["now"], "装了天使之心、掌嘴词不为空 → 警告（原话照 C1）", x)
    r = got(run(yields=[row("angel_heart")], angel={"words": []}))
    check(st(r, "yield.angel_heart") == "ok", "掌嘴词是空的 → 正常")
    r = got(run(yields=[row("angel_heart")], angel={"words": None}))
    check(st(r, "yield.angel_heart") == "skip", "掌嘴词读不到（它改了结构）→ 查不了")

    # 活人感
    old = {"installed": True, "version": "v0.5.3", "talks": {"probe": True, "exit": False}}
    r = got(run(family=dict(base()["family"], alive=old)))
    x = one(r, "family.alive")
    check(st(r, "family.alive") == "warn" and "冒话之前不会先问群管说了算" in x["why"] and "冷场试探开着" in x["now"],
          "活人感 v0.5.3、冷场试探开着 → 警告「它冒话之前不会先问群管说了算」", x)
    new = dict(old, version="v0.6.0")
    check(st(got(run(family=dict(base()["family"], alive=new))), "family.alive") == "ok", "活人感 v0.6.0 起（先问 may_speak）→ 正常")
    quiet = dict(old, talks={"probe": False, "exit": False})
    check(st(got(run(family=dict(base()["family"], alive=quiet))), "family.alive") == "ok", "老版本但冷场、收尾都关着 → 正常")
    blind = dict(old, talks=None)
    check(st(got(run(family=dict(base()["family"], alive=blind))), "family.alive") == "skip", "活人感的配置读不到 → 查不了")
    t = YT.alive_talks
    check(t({}) == {"probe": True, "exit": True, "preset": "custom"}, "alive_talks：什么都没填（按它的默认值）→ 冷场试探、收尾都开着", t({}))
    check(t({"alive": {"preset": "quiet"}})["probe"] is False and t({"alive": {"preset": "安静"}})["exit"] is True,
          "档位「安静」：冷场试探概率按档位是 0（收尾不归档位管，照旧开）")
    check(t({"alive": {"preset": "default"}, "rhythm": {"probe_prob": 0}})["probe"] is True, "档位不是自定义：填的试探概率不看（档位管）")
    check(t({"alive": {"preset": "custom"}, "rhythm": {"probe_prob": 0}})["probe"] is False, "档位是自定义：按填的（0 → 关）")
    check(t({"rhythm": {"rhythm_enable": False}}) == {"probe": False, "exit": False, "preset": "custom"}, "在线一阵关了 → 都不冒话")
    check(t({"rhythm": {"exit_line": False}})["exit"] is False and t({"alive": {"enabled": False}})["probe"] is False,
          "收尾话关了 / 活人感总开关关了 → 对应的不冒话")
    check(t(None) is None and t("坏的") is None, "配置不是 dict → None（体检那一项查不了）")
    check(YT.version_tuple("v0.5.3") == (0, 5, 3) and YT.version_tuple("Ver 5.4.0") == (5, 4, 0) and YT.version_tuple("") == (),
          "版本号认得出 v0.5.3 / Ver 5.4.0，认不出 → ()")

    # 认 AI、掉线补回
    r = got(run(family=dict(base()["family"], aiguard={"installed": False})))
    check(st(r, "family.aiguard") == "tip", "没装认 AI → 提示（别家 AI 当了群管说了也算）")
    r = got(run(family=dict(base()["family"], aiguard={"installed": True, "api": False})))
    check(st(r, "family.aiguard") == "warn", "认 AI 装了但没有 is_bot → 警告")
    r = got(run(family=dict(base()["family"], catchup={"installed": True})))
    check(st(r, "family.catchup") == "ok" and one(run(), "family.catchup") is None, "装了掉线补回 → 一条正常；没装 → 没这一条")

    # 模型
    r = got(run(config=cfg(use_llm=True), judge=judge(decision_api=False)))
    check(st(r, "model.judge") == "warn" and "对话模型" in one(r, "model.judge")["title"], "use_llm 开着、没有决策模型 → 退到对话模型，标黄")
    r = got(run(config=cfg(use_llm=True), judge=judge(decision_ready=False)))
    check(st(r, "model.judge") == "warn", "use_llm 开着、AstrBot 没配决策模型 → 退到对话模型，标黄")
    check(st(got(run(config=cfg(use_llm=True))), "model.judge") == "ok", "配了决策模型 → 正常")
    check(st(run(), "model.judge") == "ok" and "不额外调模型" in one(run(), "model.judge")["now"], "use_llm 关着 → 正常（不额外调模型）")
    r = got(run(config=cfg(use_llm=True, judge_provider_id="p1"), judge=judge(pid_exists=True)))
    check(st(r, "model.judge") == "ok", "选了模型、找得到 → 正常")
    r = got(run(config=cfg(use_llm=True, judge_provider_id="p1"), judge=judge(pid_exists=False)))
    check(st(r, "model.judge") == "error", "选了模型、找不到 → 错误")
    r = got(run(config=cfg(use_llm=True, judge_provider_id="p1"), judge=judge(pid_exists=False, providers_loaded=False), booting=True))
    check(st(r, "model.judge") == "skip", "冷启动、模型还没加载 → 查不了（不报「找不到」）")
    r = got(run(config=cfg(use_llm=True, judge_provider_id="deepseek-" + BIG), judge=judge(pid_exists=False)))
    check(not re.search(r"\d{5,}", json.dumps(CK.public(r), ensure_ascii=False)), "模型 ID 里带长数字：public() 里打掉")

    # 花费
    r = got(run(config=cfg(use_llm=True), judge=judge(off_until_text="14:40", today=3)))
    check(st(r, "spend.judge") == "warn" and "停到 14:40" in one(r, "spend.judge")["now"], "熔断中 → 警告（停到几点）")
    r = got(run(config=cfg(use_llm=True), judge=judge(decision_off_until_text="14:40")))
    check(st(r, "spend.judge") == "warn", "决策模型那一路熔断中 → 也警告")
    check(st(got(run(config=cfg(use_llm=True), judge=judge(today=3))), "spend.judge") == "ok", "没熔断、没到上限 → 正常（今天 3 / 100 次）")
    check(st(got(run(config=cfg(use_llm=True), judge=judge(today=100))), "spend.judge") == "warn", "到上限了 → 警告")
    check(st(got(run(config=cfg(use_llm=True), judge=judge(max=0))), "spend.judge") == "warn", "开着但每天 0 次 → 警告")
    r = got(run(judge=judge(off_until_text="14:40")))
    check(st(r, "spend.judge") == "ok", "use_llm 关着：熔断记录不算问题（不问模型）")
    r = got(run(config=cfg(use_llm=True), judge=judge(today=3, decision_calls=2)))
    check("只记次数，拿不到 token 数" in one(r, "spend.judge")["now"], "决策模型那一路：写明只记次数")

    # 存档、时区
    r = got(run(store={"health": "存档读不了（被占着），这次运行只读", "last_write_hm": "", "last_write_ago": 0}))
    check(st(r, "store") == "error", "存档 health 不为空 → 错误")
    check(st(run(), "store") == "ok" and "2 分钟前" in one(run(), "store")["now"], "存档正常 → 正常（最近一次写盘几分钟前）")
    r = got(run(tz={"name": "Asia/Beijing", "zoneinfo_ok": False, "doctor": "时区「Asia/Beijing」认不出：本插件按北京时间算"}))
    check(st(r, "tz") == "warn" and one(r, "tz")["ref"] == "astrbot:timezone", "时区解析失败 → 警告，指向 AstrBot 的「时区」")
    r = got(run(tz={"name": "Asia/Tokyo", "zoneinfo_ok": False, "doctor": ""}))
    check(st(r, "tz") == "warn", "fishkit 没说话、但本插件的 ZoneInfo 认不出 → 也警告（「到 8 点」按北京时间）")
    r = got(run(tz={"name": "", "zoneinfo_ok": None, "doctor": "AstrBot 没配时区：按北京时间算"}))
    check(st(r, "tz") == "warn", "AstrBot 没配时区 → 警告")
    check(st(run(), "tz") == "ok", "时区认得 → 正常")

    # 自定义说法（04）
    r = got(run(custom={"configured": True, "count": 2, "skipped": [], "conflicts": [("上班了", "安静", "恢复")]}))
    x = one(r, "own.custom")
    check(st(r, "own.custom") == "warn" and "内置说法会认成「恢复」" in x["now"], "自定义说法跟内置说法方向冲突 → 警告", x)
    r = got(run(custom={"configured": True, "count": 1, "skipped": [("退", "少于 2 个字")], "conflicts": []}))
    check(st(r, "own.custom") == "warn" and "少于 2 个字" in one(r, "own.custom")["now"], "少于 2 个字 → 警告")
    r = got(run(custom={"configured": True, "count": 1, "skipped": [], "conflicts": [("可以理我了", "恢复", "别接我的话")]}))
    check("群友的「别接我的话 / 可以理我了」" in one(r, "own.custom")["now"], "撞上群友的「别接我的话」：写清楚")
    check(st(got(run(custom={"configured": True, "count": 3, "skipped": [], "conflicts": []})), "own.custom") == "ok", "都认 → 正常")

    # 常驻档（06）
    res = [{"show": "群#ab2c", "g": "g:abcdefghijkl", "mode": "quiet", "by": "群主「阿*」", "t_text": "11-27"}]
    r = got(run(resident=res))
    x = one(r, "own.resident@ghijkl")
    check(x and x["status"] == "ok" and x.get("tip") and x["scope"] == "group:群#ab2c" and x["_g"] == "g:abcdefghijkl"
          and x["title"] == "群#ab2c 开着常驻「安静」" and "群主「阿*」 11-27 设的" in x["now"],
          "有常驻档的群 → 提示，列出打码的群号（按群：scope 是那个群）", x)
    check(st(run(), "own.resident") == "ok", "没有常驻档 → 正常")

    # 会话覆盖（4.30）
    check(not [x for x in run()["items"] if x["id"].startswith("core.session")], "4.29（session=None）→ 没有这一项")
    check(st(got(run(session={"checked": 3, "hits": []})), "core.session") == "ok", "4.30、没有群单独关 → 正常")
    r = got(run(session={"checked": 3, "hits": [{"show": "群#xy7z", "g": "g:zyxwvutsrqpo", "plugin_off": True}]}))
    x = one(r, "core.session@tsrqpo")
    check(x and x.get("tip") and x["scope"] == "group:群#xy7z" and "关了本插件" in x["title"], "4.30、有群单独关了本插件 → 提示（按群）", x)
    r = got(run(session={"checked": 2, "via": "sp", "hits": [
        {"show": "群#xy7z", "g": "g:zyxwvutsrqpo", "plugin_off": True, "via": "session_plugin_config"},
        {"show": "群#ab2c", "g": "g:abcdefghijkl", "plugin_off": True, "via": "plugin_set"},
        {"show": "群#cd3e", "g": "g:mnopqrstuvwx", "not_listed": True, "via": "whitelist"}]}))
    x, y, z = one(r, "core.session@tsrqpo"), one(r, "core.session@ghijkl"), one(r, "core.session@stuvwx")
    check(x and "4.29.4：WebUI「自定义规则」（会话管理）里关的" in x["now"] and "关了本插件" in x["title"] and "自定义规则" in x["where"],
          "复查 13：4.29.4 WebUI「自定义规则」（sp）里按会话关了本插件 → 也报（以前 4.29.4 这一项不出）", x)
    check(y and "plugin_set" in y["now"] and "可用插件" in y["where"], "配置文件没勾本插件（plugin_set）→ 写明是哪儿、去哪儿改", y)
    check(z and "不在白名单里" in z["title"] and "白名单" in z["where"] and "AstrBot 不响应" in z["why"], "开着白名单、这个群不在里面 → 提示", z)
    check(st(got(run(session={"checked": 4, "via": "sp", "hits": []})), "core.session") == "ok", "4.29.4、没有群单独关 → 正常（这一项也出）")

    # 能力
    r = got(run(caps=caps(web=False, web_why="这个 AstrBot 没有 astrbot.api.web")))
    check(st(r, "cap.web") == "warn" and "面板不可用" == one(r, "cap.web")["title"], "没有 astrbot.api.web → 警告「面板不可用」")
    check(st(got(run(caps=caps(temp_part=False))), "cap.temp_part") == "warn", "没有本轮临时段 → 警告")
    t1, t2 = one(got(run()), "cap.temp_part"), one(got(run(caps=caps(temp_logged=True))), "cap.temp_part")
    check("不进对话记录" in t1["now"] and "不进对话记录" not in t2["now"] and "4.30 仍会记在对话事件日志里" in t2["now"]
          and t2["status"] == "ok", "复查 15：4.29.4 写「不进对话记录」；4.30 写「下一轮不再喂给模型、仍会记在对话事件日志里」", (t1["now"], t2["now"]))
    check(st(got(run(caps=caps(tool_hook=False))), "cap.tool_hook") == "warn", "没有 on_using_llm_tool → 警告")
    r = got(run(caps=caps(steering="any_sender", busy="runtimes")))
    check(st(r, "cap.steering") == "ok" and "已在入口拦" in one(r, "cap.steering")["title"] and st(r, "cap.busy") == "ok",
          "4.30 追加输入是 any_sender → 写「已在入口拦」；「正在回」读 active_turn")
    check(st(got(run(caps=caps(steering="unknown"))), "cap.steering") == "skip", "认不出追加规则 → 查不了")
    check("agent_stop_requested" in one(r, "cap.steering")["now"] and "主动回复" in one(r, "cap.steering")["now"],
          "复查 12：4.30 那条写清楚入口怎么挡（should_call_llm + agent_stop_requested：主动回复、别的插件 request_llm 的也不被并进去）",
          one(r, "cap.steering")["now"])

    # 贴表情回执（复查 9：体检看得到贴不上）
    check(st(got(run()), "own.react") == "ok", "没给 react（老的事实）→ 当关着，正常")
    r = got(run(react={"on": True, "muted_on": False, "ok": 0, "fail": 3, "last_err": "ActionFailed", "paused": 1}))
    x = one(r, "own.react")
    check(x and x["status"] == "warn" and "贴表情贴不上（ActionFailed）" in x["title"] and "协议端可能不支持" in x["title"]
          and x["ref"] == "plugin:react_on_change" and "先停 30 分钟" in x["now"] and "贴了 3 次" in x["now"],
          "开着、这次运行一次都没贴上 → 警告，写着错误类型、停着没有，指向「改了状态贴个表情」", x)
    r = got(run(react={"on": False, "muted_on": True, "ok": 0, "fail": 2, "last_err": "TimeoutError"}))
    check(one(r, "own.react")["ref"] == "plugin:react_when_muted_at", "只开着「静音中被 @ 贴表情」：指向那一项", one(r, "own.react"))
    x = one(got(run(react={"on": True, "ok": 2, "fail": 1, "last_err": "X"})), "own.react")
    check(x["status"] == "ok" and "贴上 2 次、没贴上 1 次" in x["now"], "贴上过 → 正常，写上次数", x)
    check(st(got(run(react={"on": True})), "own.react") == "ok" and st(got(run(react={"on": False, "fail": 9})), "own.react") == "ok",
          "开着还没贴过 → 正常；关着 → 正常（不管以前贴没贴上）")
    check(st(got(run(caps=caps(busy="none"))), "cap.busy") == "warn", "4.30 拿不到「正在回」的接口 → 警告")
    check("4.30" in one(got(run(caps=caps(run_end_reason=True))), "cap.errors")["title"]
          and "4.29.4" in one(run(), "cap.errors")["title"], "报错识别：写这一版走哪一路")
    check(one(run(), "cap.stop_turns") is None, "「静音时打断」关着 → 不查 active_event_registry")
    r = got(run(config=cfg(stop_inflight_on_mute=True), caps=caps(stop_turns=False)))
    check(st(r, "cap.stop_turns") == "warn", "「静音时打断」开着、没有接口 → 警告")
    check(st(got(run(config=cfg(stop_inflight_on_mute=True), caps=caps(stop_turns=True))), "cap.stop_turns") == "ok", "接口在 → 正常")

    # 版本
    check(st(run(astrbot="4.30.0-beta.2"), "core.version") == "ok" and run(astrbot="4.30.0-beta.2")["astrbot"] == "4.30.0b2",
          "4.30.0-beta.2 → 认成 4.30.0b2（测过）")
    r = got(run(astrbot="4.29.2"))
    check(st(r, "core.version") == "warn" and "没有决策模型：拿不准问模型这一路退回对话模型" in one(r, "core.version")["why"],
          "4.29.0～4.29.3 → 标黄，写「没有决策模型：拿不准问模型这一路退回对话模型」")
    r = got(run(astrbot="4.31.0"))
    check(st(r, "core.version") == "warn" and "没有决策模型" not in one(r, "core.version")["why"], "别的版本（没测过）→ 标黄")
    check(st(got(run(astrbot="")), "core.version") == "skip", "读不到版本 → 查不了")

    # 系统提示、数字配置、定时任务
    r = got(run(config=cfg(notice=True)))
    check(st(r, "own.notice") == "tip" and "刷屏" in one(r, "own.notice")["why"], "notice 开着 → 提示会刷屏")
    check(one(run(), "own.notice") is None, "notice 关着 → 没这一条")
    r = got(run(config=cfg(quiet_default_min=5000, hush_hours="abc")))
    x = one(r, "own.numbers")
    check(st(r, "own.numbers") == "warn" and "按 1440 算" in x["now"] and "写坏了，按默认 24 算" in x["now"]
          and set(x["refs"]) == {"plugin:quiet_default_min", "plugin:hush_hours"}, "数字配置越界 / 写坏了 → 警告（夹回去的值）", x)
    r = got(run(config=cfg(react_emoji_id=0, judge_daily_max=int(BIG))))
    x = one(r, "own.numbers")
    check(st(r, "own.numbers") == "warn" and "按默认的 124 算" in x["now"] and not re.search(r"\d{5,}", x["now"]),
          "表情编号填 0 → 按默认；特别大的数写成「…万」（不出现 5 位以上的数字）", x["now"])
    check(st(run(config=cfg(quiet_default_min=30, max_hours=0.5)), "own.numbers") == "ok", "都在范围里 → 正常")
    r = got(run(tasks={"let": 2, "blocked": 0}))
    check(st(r, "own.tasks") == "tip" and "放行了 2 个" in one(r, "own.tasks")["now"], "静音中放行了定时任务（默认只记不做）→ 提示，写着几个")
    r = got(run(tasks={"let": 0, "blocked": 1}, config=cfg(mute_blocks_tasks=True)))
    check(st(r, "own.tasks") == "ok" and "拦下 1 个" in one(r, "own.tasks")["now"], "开了「静音时也拦」→ 正常，写着拦下几个")


def section_b():
    print("\n[B run_all：单项出错不连累别的]")

    def boom(f):
        raise ValueError("坏了 " + BIG)

    checks = list(CK.CHECKS[:3]) + [("x.boom", "测试", "会炸的那一项", boom)] + list(CK.CHECKS[3:])
    r = CK.run_all(base(), checks=checks)
    x = one(r, "x.boom")
    check(x and x["status"] == "skip" and x["now"].startswith("这一项查不了：") and x["title"] == "会炸的那一项",
          "单项抛异常 → skip「这一项查不了：原因」", x)
    check(not re.search(r"\d{5,}", x["now"]), "原因里的长数字打掉了", x["now"])
    check(len(r["items"]) == len(CK.run_all(base())["items"]) + 1, "别的项照样都在")
    r = CK.run_all(base(store=CK.Err("PermissionError")))
    check(st(r, "store") == "skip" and "store 读不出（PermissionError）" in one(r, "store")["now"] and st(r, "tz") == "ok",
          "某一样事实读不出（Err）→ 用到它的那项变 skip，别的照常")
    r = CK.run_all(base(config=CK.Err("KeyError")))
    check(st(r, "own.who") == "skip" and st(r, "core.enabled") == "skip" and st(r, "store") == "ok", "配置读不出：用到配置的几项变 skip")
    r = CK.run_all(base(yields="不是列表"))
    check(r["summary"]["error"] == 0, "事实格式不对：不当成错误")


def mk(status, n, tip=False, gid=""):
    return [CK.item(f"t.{status}{i}", "测试", status, f"{'提示' if tip else status} 第 {i} 条", why="影响", fix="怎么改",
                    where="本插件配置 →「它的名字 / 外号」", tip=tip, scope=f"group:{gid}" if gid else "global") for i in range(n)]


def section_c():
    print("\n[C to_chat / to_log / summary_line]")
    items = mk("warn", 4) + mk("ok", 2, tip=True) + mk("error", 3) + mk("ok", 5) + mk("skip", 1)
    items[0]["title"] += " " + BIG
    rep = {"name": M.DISPLAY, "version": META_VER, "astrbot": "4.29.4", "items": items}
    text = CK.to_chat(rep)
    lines = text.split("\n")
    ent = [ln for ln in lines if ln.startswith("【")]
    check(lines[0].startswith(f"鱼力max · 群管说了算 {META_VER} 体检（AstrBot 4.29.4）：3 项错误、4 项警告、7 项正常、1 项查不了"),
          "头一行：名字、版本、AstrBot 版本、几项错误 / 警告 / 正常 / 查不了", lines[0])
    check(len(ent) == 6, "最多列 6 条", ent)
    check([e[1:3] for e in ent] == ["错误"] * 3 + ["警告"] * 3 and [int(re.search(r"】(\d+)\.", e).group(1)) for e in ent] == list(range(1, 7)),
          "错误在前、警告其次，编号 1～6", ent)
    check(any(ln.startswith("还有 3 条，去面板看") for ln in lines), "多的写「还有 N 条，去面板看」（4 条警告 + 2 条提示 - 3 条已列）", lines)
    check(any(ln.startswith("正常：") and "（共 5 项）" in ln for ln in lines), "正常的只列名字（共几项）")
    check(lines[-1].startswith("只读，没改任何设置"), "末行「只读，没改任何设置」", lines[-1])
    check(not EMOJI.search(text), "没有 emoji")
    check(not re.search(r"\d{5,}", text), "没有 5 位以上的数字（标题里的长数字打掉了）", text[:200])
    check("  影响：影响" in lines and "  改：本插件配置 →「它的名字 / 外号」→ 怎么改" in lines, "每条三行：标题、影响、改（去哪 → 怎么改）", lines[:4])
    t2 = CK.to_chat(dict(rep, items=mk("ok", 3, tip=True) + mk("ok", 2)))
    check(t2.count("【提示】") == 3 and "没发现问题" not in t2, "只有提示：列成【提示】")
    t3 = CK.to_chat(dict(rep, items=mk("ok", 4)), panel=False)
    check("没发现问题。" in t3 and t3.split("\n")[-1] == "只读，没改任何设置。", "全正常：写「没发现问题」；没有面板就不提面板", t3)
    t4 = CK.to_chat(dict(rep, items=mk("error", 8)), panel=False)
    check("还有 2 条，没列出来" in t4 and "面板" in t4, "没有面板时多的那几条：写清楚为什么没列", t4)
    log = CK.to_log(rep, why="开机")
    check(len(log) == 3 + 4 + 1, f"to_log：只有问题行（3 错误 + 4 警告）+ 一行汇总，共 {len(log)} 行", log)
    check(all(ln.startswith("体检【错误】") for ln in log[:3]) and all(ln.startswith("体检【警告】") for ln in log[3:7]), "错误在前")
    check(log[-1].startswith("体检（开机）：3 项错误、4 项警告") and "（其中 2 项提示）" in log[-1] and "只读" in log[-1], "最后一行是汇总", log[-1])
    check(all("\n" not in ln for ln in log) and not any(re.search(r"\d{5,}", ln) for ln in log) and not any("提示 第" in ln for ln in log),
          "一条一行、没有长数字、提示和正常的不进日志")
    check(CK.to_log({"items": mk("ok", 3)})[0].startswith("体检：0 项错误、0 项警告、3 项正常"), "没有问题：只有一行汇总")
    sl = CK.summary_line
    check(sl(mk("error", 1) + mk("warn", 2)) == "体检：1 项错误、2 项警告（发 /说了算 体检 看）", "summary_line：「体检：1 项错误、2 项警告（发 /说了算 体检 看）」")
    check(sl(mk("warn", 2) + mk("ok", 1, tip=True)) == "体检：2 项警告、1 项提示（发 /说了算 体检 看）"
          and sl(mk("ok", 2, tip=True)) == "体检：没有错误和警告，2 项提示（发 /说了算 体检 看）"
          and sl(mk("ok", 3)) == "体检：没发现问题（发 /说了算 体检 看）", "只有警告 / 只有提示 / 全正常各一种说法")
    pub = CK.public({"items": mk("ok", 1, tip=True, gid="群#ab2c") + [dict(mk("warn", 1)[0], _g="g:abcdefghijkl", now=BIG)]})
    check(not any(k.startswith("_") for x in pub["items"] for k in x) and pub["summary"]["warn"] == 1
          and not re.search(r"\d{5,}", json.dumps(pub, ensure_ascii=False)), "public()：去掉内部字段（_g），长数字打掉，汇总重算")


def refs_of(x):
    return list(x.get("refs") or ([x["ref"]] if x.get("ref") else []))


def section_d():
    print("\n[D 配置项引用：plugin: 真有、中文名一字不差、高级项写了先打开]")
    bad, adv_bad, astr_bad, n = [], [], [], 0
    seen_refs = set()
    for x in ITEMS:
        text = str(x.get("where") or "") + str(x.get("fix") or "")
        for ref in refs_of(x):
            n += 1
            seen_refs.add(ref)
            kind, _, key = ref.partition(":")
            if kind == "plugin":
                node = SCHEMA.get(key)
                if node is None or f"「{node.get('description')}」" not in text:
                    bad.append((x["id"], ref, text[:80]))
                elif "show_advanced" in (node.get("condition") or {}) and "（先打开「显示高级项」）" not in text:
                    adv_bad.append((x["id"], ref))
            elif kind == "astrbot":
                if key not in CK.ASTR_WHERE or CK.ASTR_WHERE[key] not in text:
                    astr_bad.append((x["id"], ref))
            else:
                bad.append((x["id"], ref, "不认识的引用"))
    check(n > 20 and not bad, f"体检里 {n} 处配置项引用：plugin: 的键都在 _conf_schema.json 里、中文名一字不差", bad[:5])
    check(not adv_bad, "指向高级项的都写了「（先打开「显示高级项」）」", adv_bad[:5])
    check(not astr_bad, "astrbot: 的引用都写了 WebUI 位置和键名", astr_bad[:5])
    want = {"plugin:enabled", "plugin:owner_counts", "plugin:judge_provider_id", "plugin:judge_daily_max", "plugin:stop_inflight_on_mute",
            "plugin:extra_quiet_words", "plugin:astrbot_admin_counts", "plugin:notice", "astrbot:timezone", "astrbot:admins_id",
            "astrbot:provider_settings.streaming_response"}
    check(want <= seen_refs, "主要的那几项都被 A 段跑到了（引用真的被查过）", sorted(want - seen_refs))
    bad = []
    for e in CK.faq_rows(SCHEMA):
        for fx in e["fix"]:
            kind, _, key = fx["ref"].partition(":")
            if kind == "plugin":
                node = SCHEMA.get(key)
                if node is None or f"「{node.get('description')}」" not in fx["where"]:
                    bad.append(fx)
                elif "show_advanced" in (node.get("condition") or {}) and "（先打开「显示高级项」）" not in fx["where"]:
                    bad.append(fx)
            elif kind == "astrbot" and key not in CK.ASTR_WHERE:
                bad.append(fx)
            elif kind not in ("plugin", "astrbot") and fx["ref"]:
                bad.append(fx)
    check(CK.faq_refs() and not bad, f"「哪里不对」表里 {len(CK.faq_refs())} 处配置项：都在、中文名对、高级项写了先打开", bad[:3])
    check(CK.where_of("plugin:names", SCHEMA) == "本插件配置 →「它的名字 / 外号」", "默认露出来的项：不带「先打开」")
    check(CK.where_of("plugin:use_llm", SCHEMA).endswith("（先打开「显示高级项」）"), "高级项：带「先打开」")


def section_e():
    print("\n[E 让路表、「哪里不对」表]")
    keys = [r["key"] for r in YT.KNOWN]
    check(len(keys) == len(set(keys)) == 9, "让路表 9 行、key 不重复", keys)
    miss = [r["key"] for r in YT.KNOWN if not all(r.get(k) for k in YT.FIELDS) or r["kind"] not in YT.KINDS]
    check(not miss, "每一行字段齐全（key、name、needles、kind、title、what、off），类别是那三种之一", miss)
    norm = [re.sub(r"[^a-z0-9]", "", n.lower()) for r in YT.KNOWN for n in r["needles"]]
    check(all(len(n) >= 3 for n in norm), "关键字去掉符号以后至少 3 个字母（fk.find_installed 只认 3 个以上的）", norm)
    want = {"proactive_chat": YT.DIRECT, "qqmind": YT.DIRECT, "self_evolution": YT.DIRECT, "private_companion": YT.DIRECT,
            "shutup": YT.OVERLAP, "quiet_mode": YT.OVERLAP, "spectrecore": YT.OVERLAP, "angel_heart": YT.OVERLAP,
            "antipromptinjector": YT.GUARD}
    check({r["key"]: r["kind"] for r in YT.KNOWN} == want, "清单照 groupadmin-10：4 个直接发消息的、4 个各管各的、1 个通用防注入")
    blob = json.dumps(YT.KNOWN, ensure_ascii=False)
    check(not re.search(r"\d{5,}", blob) and not EMOJI.search(blob), "表里没有长数字、没有 emoji")
    found = YT.detect(lambda needles: ["astrbot_plugin_shutup"] if "shutup" in needles else [])
    check([r["key"] for r in found] == ["shutup"] and found[0]["found"] == "astrbot_plugin_shutup", "detect：只报 find 找到的那几行，带上插件名")

    def flaky(needles):
        if "qqmind" in needles:
            raise RuntimeError("坏了")
        return ["x"] if "quiet_mode" in needles else []

    check([r["key"] for r in YT.detect(flaky)] == ["quiet_mode"], "find 出错的那一行当没装，不连累别的行")
    md = YT.md()
    check(md.startswith("| 插件 | 一起装会怎样 | 去它哪项关 |") and all(r["name"] in md for r in YT.KNOWN), "README 那张表：每个插件一行")
    check([set(x) for x in YT.rows()] == [{"key", "name", "kind", "what", "off"}] * 9, "面板那张表：不带关键字")
    faq = CK.FAQ
    check(faq[0]["symptom"] == "装了没反应", "「哪里不对」第一行是「装了没反应」")
    check("体检" in faq[-1]["look"] and "/说了算 体检" in faq[-1]["look"], "最后一行指向体检", faq[-1])
    check(4 <= len(faq) <= 8 and all(e["symptom"] and e["look"] for e in faq), f"一共 {len(faq)} 行（README 第一屏 4～8 行），每行有症状、先看什么")
    fm = CK.faq_md(SCHEMA)
    check(fm.startswith("| 症状 | 先看什么 | 改哪项 |") and all(e["symptom"] in fm for e in faq) and "（先打开「显示高级项」）" in fm,
          "README「常见问题」那张表：每个症状都在，高级项写了先打开")


def section_f():
    print("\n[F 数字配置的范围、enabled 的 hint]")
    src = (ROOT / "main.py").read_text(encoding="utf-8")
    calls = re.findall(r"""self\._c\(\s*["'](\w+)["']\s*,\s*([^,]+?)\s*,\s*([^,]+?)\s*,\s*([^)]+?)\s*\)""", src)

    def val(s):
        s = s.strip()
        try:
            return float(eval(s, {"__builtins__": {}}, dict(vars(M))))  # noqa: S307  只算常量（10 ** 7、JUDGE_DAILY_MAX）
        except Exception:  # noqa: BLE001
            return None

    found = {}
    for key, d, lo, hi in calls:
        found.setdefault(key, set()).add((val(lo), val(hi), val(d)))
    lo, d, hi = M.JUDGE_TIMEOUT
    found["judge_timeout_sec"] = {(float(lo), float(hi), float(d))}  # main.py 里拆成了变量
    mine = {k: (float(a), float(b), float(c)) for k, a, b, c in CK.NUMS}
    bad = {k: (mine[k], found.get(k)) for k in mine if found.get(k) != {mine[k]}}
    check(len(mine) == 11 and not bad, f"checkup.NUMS 的 {len(mine)} 项：范围、默认值跟 main.py 夹的一样", bad)
    check(all(SCHEMA[k]["default"] == v[2] for k, v in mine.items()), "默认值也跟 _conf_schema.json 一样",
          {k: (SCHEMA[k]["default"], v[2]) for k, v in mine.items() if SCHEMA[k]["default"] != v[2]})
    h = SCHEMA["enabled"]["hint"]
    check(h.startswith("第一次用：填「它的名字」，再发 /说了算 体检") and len(h) <= 120 and SCHEMA["enabled"].get("obvious_hint"),
          "enabled 的 hint：「第一次用：填「它的名字」，再发 /说了算 体检…」（≤ 120 字，‼️ 还在）", h)


# ════════════════════════════ 走真 main.py ════════════════════════════
class Bot:
    def __init__(self, connected=True):
        self._wsr_api_clients = {SELF: object()} if connected else {}
        self.calls = []

    async def call_action(self, action, **k):
        self.calls.append(action)
        raise RuntimeError("还没连上")


class Plat:
    def __init__(self, pid="napcat", connected=True):
        self._pid, self.bot = pid, Bot(connected)

    def meta(self):
        return types.SimpleNamespace(name="aiocqhttp", id=self._pid)


def star(name, activated=True, **kw):
    return types.SimpleNamespace(name=name, root_dir_name=name, display_name=name, activated=activated, **kw)


class DocCtx(fa.FlowCtx):
    """假 Context 多几样：platform_manager（平台）、get_all_stars（让路表）、配置里的 platform / timezone"""

    def __init__(self, *a, plats=None, all_stars=None, conf=None, **k):
        k.setdefault("admins", [ASTR])
        super().__init__(*a, **k)
        self.platform_manager = types.SimpleNamespace(platform_insts=list(plats if plats is not None else [Plat()]))
        self.all_stars = list(all_stars or [])
        self.conf = {"timezone": "Asia/Shanghai", "platform": [{"type": "aiocqhttp", "enable": True, "id": "napcat"}]}
        self.conf.update(conf or {})

    def get_all_stars(self):
        return self.all_stars

    def get_config(self, **k):
        d = super().get_config(**k)
        d.update(self.conf)
        return d


def aiguard(bots=()):
    return types.SimpleNamespace(activated=True, star_cls=types.SimpleNamespace(is_bot=lambda uid: str(uid) in bots))


def ev(uid, text="/说了算 体检", group=GID, admin=False, role=None, cmd=True):
    e = fa.FullEv(comp, uid, text, at_me=False, group=group, role=ROLES.get(uid, "member") if role is None else role,
                  name=NAMES.get(uid, "某人"), admin=admin, self_id=SELF, cmd=cmd)
    e.is_at_or_wake_command = True
    return e


def plugin(cfg_=None, ctx=None, d="x"):
    DATA[0] = TMP / d
    return M.FatfishGroupAdmin(ctx or DocCtx(stars={M.AIGUARD: aiguard()}), dict({"names": ["小鱼"]}, **(cfg_ or {})))


async def doc(p, e):
    r = await p._cmd_run(e, "体检")
    if r is not None:
        REPLIES.append(r)
    return r


async def section_g():
    print("\n[G /说了算 体检 的权限]")
    p = plugin(d="g")
    now = M.time.time()
    p.store.put_base(GK, "quiet", 2, OWNER, "阿木", "群主", "/说了算 常驻 安静", now)
    p.store.put_base(GK2, "mute", 2, OWNER, "阿木", "群主", "/说了算 常驻 静音", now)
    g1, g2 = p.masker.gid(GID), p.masker.gid(GID2)
    r = await doc(p, ev(OWNER))
    check(r and r.startswith(f"鱼力max · 群管说了算 v{M.VERSION} 体检（AstrBot 4.29.4）："), "群主在群里发 → 回体检（头一行：名字、版本、AstrBot 版本）", r)
    check(f"{g1} 开着常驻「安静」" in r and g2 not in r, "群主只看全局项和本群的（别的群的常驻档看不到）", r)
    r = await doc(p, ev(ADMIN, group=GID2))
    check(r and f"{g2} 开着常驻「静音」" in r and g1 not in r, "群管理员在他的群发 → 只看他那个群的", r)
    r = await doc(p, ev(WANG, group="7003"))
    check(r == "体检只给群主、群管理员和 AstrBot 管理员看。", "普通群友 → 被拒", r)
    r = await doc(p, ev(ORANGE, group=""))
    check(r == "体检只给群主、群管理员和 AstrBot 管理员看。", "普通人私聊 → 被拒（私聊里没有群身份）", r)
    r = await doc(p, ev(ASTR, group="", admin=True))
    check(r and g1 in r and g2 in r, "AstrBot 管理员私聊 → 看全部（两个群的常驻档都在）", r)
    rep = await p._doctor()
    check({x["scope"] for x in p._doc_items(rep, all_=True)} >= {"global", f"group:{g1}", f"group:{g2}"}
          and {x["scope"] for x in p._doc_items(rep, GK)} == {"global", f"group:{g1}"}
          and {x["scope"] for x in p._doc_items(rep)} == {"global"}, "按 scope 过滤：全部 / global + 本群 / 只有 global")
    r = await doc(p, ev(ASTR, group="7004", admin=True))
    check(r and g1 not in r and g2 not in r and "体检（AstrBot" in r, "AstrBot 管理员在群里发 → 能看，但也只给全局项和本群的（跨群的只在私聊给）", r)
    q = plugin(ctx=DocCtx(stars={M.AIGUARD: aiguard(bots=(BOTX,))}), d="g2")
    r = await doc(q, ev(BOTX))
    check(r == "体检只给群主、群管理员和 AstrBot 管理员看。", "认 AI 认出来的别家 AI（QQ 上是群主）→ 被拒", r)
    fake = ev(WANG)
    fake.message_obj.raw_message = {"sender": {"role": "owner"}}  # 别的插件拼的假事件写着 owner：不算
    r = await doc(q, fake)
    check(r == "体检只给群主、群管理员和 AstrBot 管理员看。", "假事件写着 owner（没有 post_type）→ 不算群主，被拒", r)
    card = ev(ORANGE)
    card.message_obj.raw_message["sender"]["card"] = "群主"
    r = await doc(q, card)
    check(r == "体检只给群主、群管理员和 AstrBot 管理员看。", "名片改成「群主」的普通群友 → 被拒", r)
    for x in (p, q):
        await x.terminate()


async def section_h():
    print("\n[H 30 秒只回一次、缓存 60 秒、/说了算 头一行]")
    real, shift = M.time.time, [0.0]
    M.time.time = lambda: real() + shift[0]
    try:
        p = plugin(d="h")
        calls = [0]
        orig = p._doctor_now

        def counting(*a, **k):
            calls[0] += 1
            return orig(*a, **k)

        p._doctor_now = counting
        r1 = await doc(p, ev(OWNER))
        r2 = await doc(p, ev(ADMIN))
        check(r1 and r2 is None, "同一个群 30 秒内第二次（换个群管也一样）→ 不回", (r1 and r1[:30], r2))
        r3 = await doc(p, ev(OWNER, group=GID2))
        check(r3, "别的群照常回")
        e = ev(OWNER)
        out = [x async for x in p.cmd(e, "体检")]
        check(out == [] and e.llm_calls == [True], "不回的那次：什么都不发，也不让 AstrBot 把这句交给模型（should_call_llm(True)）", (out, e.llm_calls))
        d1 = await doc(p, ev(WANG))
        d2 = await doc(p, ev(WANG))
        check(d1 and d1.startswith("体检只给") and d2 is None, "被拒的那句也 30 秒只回一次（按人）")
        shift[0] += 31
        r4 = await doc(p, ev(OWNER))
        check(r4, "过了 30 秒 → 又回了")
        check(calls[0] == 1, f"60 秒内回了 3 次，体检只真跑了 {calls[0]} 次（缓存）", calls[0])
        shift[0] += 31
        await doc(p, ev(ADMIN))
        check(calls[0] == 2, "过了 60 秒 → 重新查", calls[0])
        p._doc = None
        s = p._cmd(ev(WANG, "/说了算"), "")
        first = s.split("\n")[0]
        check(first.startswith(f"鱼力max · 群管说了算 v{M.VERSION} · 本群 · 体检：") and first.endswith("（发 /说了算 体检 看）"),
              "/说了算 第一行有体检汇总「体检：…（发 /说了算 体检 看）」", first)
        q = plugin({"owner_counts": False, "admin_counts": False, "astrbot_admin_counts": False}, d="h2")
        first = q._cmd(ev(WANG, "/说了算"), "").split("\n")[0]
        check("体检：1 项错误" in first, "三个开关全关：头一行写着「1 项错误」", first)
        pm = q._cmd(ev(ASTR, "/说了算", group="", admin=True), "").split("\n")[0]
        check(pm.startswith(f"鱼力max · 群管说了算 v{M.VERSION} · 体检："), "私聊 /说了算 头一行也有", pm)
        h = q._cmd(ev(WANG, "/说了算 帮助"), "帮助")
        check("/说了算 体检" in h, "用法说明里有 /说了算 体检", h)
        REPLIES.extend([s, first, pm, h])
        q.store.put_base(GK2, "quiet", 2, OWNER, "阿木", "群主", "常驻", M.time.time())
        q._doc = None
        here = q._cmd(ev(WANG, "/说了算"), "").split("\n")[0]
        there = q._cmd(ev(WANG, "/说了算", group=GID2), "").split("\n")[0]
        REPLIES.extend([here, there])
        check("提示" not in here and "1 项提示" in there, "汇总只算全局项和本群的：别的群的常驻档不算进本群（那个群自己算进去）", (here, there))
        await p.terminate()
        await q.terminate()
    finally:
        M.time.time = real


async def section_i():
    print("\n[I 开机日志、平台加载完、让路表、面板接口]")
    stars = [star("astrbot_plugin_proactive_chat"), star("astrbot_plugin_shutup", activated=False),
             star("astrbot_plugin_fatfish_catchup"), star("astrbot_plugin_angel_heart_x", activated=False)]
    ctx = DocCtx(stars={M.AIGUARD: aiguard()}, plats=[], all_stars=stars,
                 provider_settings={"streaming_response": True})
    p = plugin(d="i", ctx=ctx)
    clear_log()
    await p.initialize()
    rep = await p._boot_task
    said = LOG.said()
    warn = LOG.said(("warning",))
    check(rep is not None and st(rep, "core.platform") == "skip", "冷启动（平台还没加载）：QQ 那一项先算「查不了」，不报错", rep and one(rep, "core.platform"))
    check(any("体检【警告】「流式输出」开着" in s for s in warn) and any("体检【警告】装了「主动消息」" in s for s in warn),
          "开机日志：问题行（warning，一条一行）", warn[-4:])
    tail = [s for s in said if "体检（开机）：" in s]
    check(len(tail) == 1 and "只读" in tail[0], "开机日志：一行汇总", tail)
    check(not any(("体检【" + x) in s for s in said for x in ("正常", "提示", "查不了")) and not any("总开关开着" in s for s in said),
          "正常的、提示的、查不了的不进日志", said[-6:])
    check(st(rep, "yield.proactive_chat") == "warn" and one(rep, "yield.shutup") is None, "让路表：装了并启用的才算（shutup 没启用）")
    check(not any(x["id"].startswith("yield.") and "fatfish" in x["now"] for x in rep["items"]), "鱼力max 自家的不算同类插件")
    ctx.platform_manager.platform_insts.append(Plat())
    real_delay = M.DOC_BOOT_DELAY
    M.DOC_BOOT_DELAY = 0.05
    try:
        clear_log()
        await p.on_platform_loaded()
        first = p._boot_later
        await p.on_platform_loaded()  # 几个平台连着加载：前一次排上的取消，只跑最后那次
        rep2 = await p._boot_later
        await asyncio.sleep(0)
    finally:
        M.DOC_BOOT_DELAY = real_delay
    check(first.cancelled() and rep2 is not None and st(rep2, "core.platform") == "ok", "平台加载完再跑一次（连着两次只跑最后那次）：QQ 连上了 → 正常")
    said = LOG.said()
    check(any("体检（平台加载完）：" in s for s in said), "平台加载完那次：也写一行汇总", said[-3:])
    check(not any("体检【警告】「流式输出」开着" in s for s in said), "跟开机那次一样的问题行：10 分钟内不重复记", said)
    check(p._yields is not None, "让路表算过一次就缓存着")
    ctx.all_stars.append(star("astrbot_plugin_quiet_mode"))
    check(one(await p._doctor(force=True), "yield.quiet_mode") is None, "新装的插件：钩子没来之前用缓存（不每次都扫）")
    await p.on_plugin_loaded(types.SimpleNamespace(name="astrbot_plugin_quiet_mode"))
    check(p._yields is None and st(await p._doctor(), "yield.quiet_mode") == "warn", "on_plugin_loaded → 让路表作废，下次体检重算 → 认出来了")
    ctx.all_stars.pop()
    await p.on_plugin_unloaded(types.SimpleNamespace(name="astrbot_plugin_quiet_mode"))
    check(one(await p._doctor(), "yield.quiet_mode") is None, "on_plugin_unloaded → 也作废重算")
    Req.query = {}
    out = await p.web_doctor()
    data = out.get("data") or {}
    check(out.get("status") == "ok" and set(data) >= {"plugin", "name", "version", "astrbot", "at", "summary", "items", "faq", "yields"},
          "面板 doctor 接口：结构同三.2，另带 faq（哪里不对）、yields（让路表）", list(data))
    texts = list(strings(data))  # 字（键和值）；at 这种时间戳是数字，不扫
    check(not any(str(k).startswith("_") for x in data["items"] for k in x)
          and not [s for s in texts if re.search(r"\d{5,}", s) or GID in s or any(n in s for n in NAMES.values())],
          "面板 doctor：没有内部字段；字里没有号码、群号、名字",
          [s for s in texts if re.search(r"\d{5,}", s) or GID in s or any(n in s for n in NAMES.values())][:3])
    at1 = data["at"]
    Req.query = {"refresh": "1"}
    p._doc = (M.time.time() - 10, p._doc[1], True)
    out = await p.web_doctor()
    check(out["data"]["at"] >= at1 and p._doc[0] > M.time.time() - 2, "「重新检查」（refresh=1）：不用 60 秒的缓存")
    Req.query = {}
    snap = p.snapshot()
    check(set(snap.get("doctor") or {}) >= {"error", "warn", "ok", "skip", "tip", "at"}, "面板 state 带体检条（只有几项错误 / 警告）", snap.get("doctor"))
    await p.terminate()

    q = plugin(d="i2", ctx=DocCtx(stars={M.AIGUARD: aiguard()}, plats=[Plat(connected=False)]))
    rep = await q._doctor(force=True)
    check(st(rep, "core.platform") == "warn" and q.context.platform_manager.platform_insts[0].bot.calls == ["get_login_info"],
          "连接表里没有号：再问一次本机协议端 get_login_info（带超时），没连上 → 警告")
    calls = q.context.platform_manager.platform_insts[0].bot.calls
    await q._doctor()
    check(len(calls) == 1, "60 秒内不再问协议端（缓存）")
    await q.terminate()
    r = plugin(d="i3", ctx=DocCtx(stars={M.AIGUARD: aiguard()}, plats=[], conf={"platform": [{"type": "webchat", "enable": True}]}))
    clear_log()
    await r.initialize()
    rep = await r._boot_task
    check(st(rep, "core.platform") == "error" and any("体检【错误】没有 QQ（aiocqhttp）平台" in s for s in LOG.said(("warning",))),
          "配置里根本没有 QQ 平台 → 开机就报错误（不是「查不了」）")
    await r.terminate()


async def section_j():
    print("\n[J 只读；日志和回复里没有号码、名字]")
    ctx = DocCtx(stars={M.AIGUARD: aiguard()})
    p = plugin({"use_llm": True}, d="j", ctx=ctx)
    p.store.put_mode(GK, "quiet", M.time.time() + 600, 2, OWNER, "阿木", "群主", "安静点", M.time.time())
    p._save(force=True)
    f = TMP / "j" / M.PLUGIN_NAME / "state.json"
    before = f.read_bytes()
    dirty = p._js.dirty
    for _ in range(3):
        await p._doctor(force=True)
    p._doctor_sync()
    await doc(p, ev(OWNER))
    check(f.read_bytes() == before and p._js.dirty == dirty, "体检不写存档、不把存档标脏")
    check(ctx.llm_calls == 0 and not ctx.sent, "不调模型、不发消息（use_llm 开着也不问）")
    await p.terminate()
    lines = [s for _, s in ALL + LOG.lines]
    bad = [s for s in lines + REPLIES if re.search(r"\d{5,}", s) or any(n in s for n in NAMES.values())]
    check(len(lines) >= 6 and len(REPLIES) > 8 and not bad, f"整个文件的 {len(lines)} 行日志、{len(REPLIES)} 段回复：没有 5 位以上的数字、没有群友名字",
          (bad[:3], lines))
    check(not [s for s in REPLIES if EMOJI.search(s)], "回复里没有 emoji")


async def section_k():
    print("\n[K 复查 9、13：走真 main.py —— 4.29.4 按会话关了本插件也报；贴表情贴不上看得到]")
    api = sys.modules["astrbot.api"]
    umo = f"napcat:GroupMessage:{GID}"
    api.sp = fa.Sp(off={umo: [M.PLUGIN_NAME]})
    fk._HOOK_CACHE.clear()
    try:
        p = plugin(d="k")
        p._saw(GK, WANG, "老王")  # 这次运行见过这个群
        rep = await p._doctor(force=True)
        x = one(rep, "core.session@" + p._log_key(GK)[-6:])
        check(x and "关了本插件" in x["title"] and "4.29.4：WebUI「自定义规则」（会话管理）里关的" in x["now"]
              and x["scope"] == f"group:{p.masker.gid(GID)}" and api.sp.reads >= 1,
              "4.29.4（没有 context.agent）：WebUI「自定义规则」里按会话关了本插件的群 → 体检报出来（读 sp；以前这一项直接不出）", x)
        p._sess = None
        p._doc = None
        sync_items = p._doc_items(p._doctor_sync(), GK)
        check(not any(i["id"].startswith("core.session@") for i in sync_items),
              "（对照）还没等到异步体检时，同步那一路在 4.29.4 上读不了 sp：这一项先不出（不瞎报）")
        await p._doctor(force=True)
        items = p._doc_items(p._doctor_sync(), GK)
        check(any(i["id"].startswith("core.session@") for i in items), "异步体检查过以后：/说了算 头一行的汇总（同步那一路）也算上它", items[:3])
        await p.terminate()
    finally:
        del api.sp
        fk._HOOK_CACHE.clear()

    class PsCtx(DocCtx):
        def get_config(self, **k):
            d = super().get_config(**k)
            if k.get("umo"):
                d["plugin_set"] = ["astrbot_plugin_other"]
            return d

    q = plugin(ctx=PsCtx(stars={M.AIGUARD: aiguard()}), d="k2")
    q._saw(GK, WANG, "老王")
    rep = await q._doctor(force=True)
    x = one(rep, "core.session@" + q._log_key(GK)[-6:])
    check(x and "关了本插件" in x["title"] and "plugin_set" in x["now"] and "可用插件" in x["where"],
          "这个群走的那份配置文件没勾本插件（plugin_set）→ 也报（两版都查）", x)
    await q.terminate()

    print("  —— 贴表情贴不上（协议端不支持 set_msg_emoji_like）")
    r = plugin(d="k3")
    r._react_stat.update(fail=3, last_err="ActionFailed")
    r._react_fail["napcat:10000"] = [3, M.time.time() + 1800]
    rep = await r._doctor(force=True)
    x = one(rep, "own.react")
    check(x and x["status"] == "warn" and "贴表情贴不上（ActionFailed）" in x["title"] and "先停 30 分钟" in x["now"]
          and x["ref"] == "plugin:react_on_change", "这次运行一次都没贴上 → 体检警告（以前只记 debug，体检、面板、开机日志都看不到）", x)
    r._react_stat.update(ok=1)
    rep = await r._doctor(force=True)
    check(one(rep, "own.react")["status"] == "ok" and "贴上 1 次" in one(rep, "own.react")["now"], "贴上过一次 → 正常，写上次数",
          one(rep, "own.react"))
    await r.terminate()


async def main():
    section_a()
    section_b()
    section_c()
    section_d()
    section_e()
    section_f()
    await section_g()
    await section_h()
    await section_i()
    await section_k()
    await section_j()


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
