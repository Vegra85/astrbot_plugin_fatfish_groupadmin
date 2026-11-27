# -*- coding: utf-8 -*-
"""体检（groupadmin-10，统一做法三）：纯函数，不 import astrbot、也不 import fishkit —— 单测直接喂「事实」。

main.py 收集事实（_doctor_facts）→ run_all(事实) → 三.2 的结构（面板 doctor 接口、/说了算 体检、开机日志用同一份）：
  {"plugin", "name", "version", "astrbot", "at", "summary": {"error", "warn", "ok", "skip", "tip"}, "items": [...]}
每一项：{"id", "group", "status", "title", "now", "why", "fix", "where", "ref", "scope"}
  status：error 错误（不工作、会出错）/ warn 警告（能用，但会多花钱、会被别的东西盖住）/ ok 正常 / skip 查不了（灰，不算问题）
  scope：global 或 group:群#xxxx（群里发指令只给 global 和本群的：main.py 按 _g 过滤）
  可选字段：tip=True —— 「提示」：status 还是 ok（不算问题），聊天里跟在警告后面列出来；refs —— 这一条提到的所有配置项
  （单测拿去对中文名）；_g —— 按群的那几条记着群的键（masker.key，12 个字母），出去之前 public() 去掉。
  ref：plugin:键（本插件是平铺的，没有分组）或 astrbot:键；where 里写 WebUI 位置和键名，本插件的高级项带「（先打开「显示高级项」）」。
run_all：一项一项跑，单项抛异常 → skip「这一项查不了：原因」，不影响别的项。
to_chat：群里最多列 6 条（错误 → 警告 → 提示），多的写「还有 N 条，去面板看」；不用 emoji；末行「只读，没改任何设置」。
to_log：只把错误 / 警告写成一条一行，再加一行汇总。summary_line：/说了算 头一行那句「体检：1 项错误、2 项警告（发 /说了算 体检 看）」。
FAQ（「哪里不对」：症状 → 先看什么 → 改哪项）：README「常见问题」、面板「哪里不对」、体检的 fix 用同一份数据；
  第一行「装了没反应」，最后一行指向体检。
fishkit 1.1.1 还没有体检框架（统一做法第八节说该有），先放在插件里。

事实（f）的键 —— main.py 填；某一样读不出来就给 Err(原因)，用到它的那几项变 skip：
  plugin / name / version / astrbot / at；booting（开机时平台、模型可能还没加载：查不到的那几样变 skip，加载完会再查一遍）
  config（本插件配置）/ schema（_conf_schema.json）
  platforms {"configured": [{"type", "enable"}] 或 None（读不到）, "qq": [{"connected": True / False / None（没查）, "n": 连着几个号}]}
  session   None（还没查过 / 读不到）/ {"checked": 查了几个群, "via": "override"（4.30）/ "sp"（4.29.4）,
            "hits": [{"show", "g", "plugin_off", "llm_off", "blacklisted", "not_listed", "via": fishkit.session_allows 给的依据}]}
  caps      {"temp_part", "temp_logged"（4.30：临时段照样写进对话事件日志）, "steering", "tool_hook", "stop_turns", "web",
            "web_why", "busy", "run_end_reason"}
  judge     main.py 的 _judge_view() + {"pid_exists", "decision_ready", "providers_loaded"}
  store     {"health", "last_write_hm", "last_write_ago"}；tz {"name", "zoneinfo_ok", "doctor"}
  profiles  [{"name", "cfg"}]（AstrBot 的每一份配置文件）；stream_seen（今天几个群出现过流式的一轮）
  yields    core/yields.detect 的结果；angel {"words": [...] / None}；family {"aiguard", "alive", "catchup"}
  custom    {"configured", "count", "skipped", "conflicts"}；resident [{"show", "g", "mode", "by", "t_text"}]
  tasks     {"let": 今天静音中放行了几个, "blocked": 拦下几个}
  react     {"on", "muted_on", "ok", "fail", "last_err", "paused"}（贴表情回执：这次运行贴上 / 没贴上几次）
"""

import re

from . import yields as Y
from .conf import truthy

STATUS = ("error", "warn", "ok", "skip")
STATUS_NAME = {"error": "错误", "warn": "警告", "ok": "正常", "skip": "查不了"}
TIP = "提示"
TESTED = ("4.29.4", "4.30.0b2")
NO_DECISION = ((4, 29, 0), (4, 29, 3))  # 这几版没有 context.decision（4.29.4 才加）
ADV = "（先打开「显示高级项」）"
CHAT_MAX = 6
OK_SHOWN = 3
PLUGIN_FILE = "data/plugin_data/astrbot_plugin_fatfish_groupadmin/state.json"
MODE = {"quiet": "安静", "mute": "静音"}

G_VER, G_PLAT, G_SW, G_CAP = "版本", "平台", "开关", "能力"
G_MODEL, G_COST, G_STORE, G_TZ = "模型", "花费", "存档", "时区"
G_ASTR, G_PEER, G_OWN = "AstrBot 设置", "和别的插件", "本插件设置"

# AstrBot 自己的设置在 WebUI 哪里（两版菜单一样；键名照两版 core/config/default.py，能搜到）
ASTR_WHERE = {
    "provider_settings.streaming_response": "AstrBot 配置 → AI → 其他配置 →「流式输出」（provider_settings.streaming_response）",
    "platform_settings.unique_session": "AstrBot 配置 → 平台与消息 → 基本 →「隔离对话」（platform_settings.unique_session）",
    "admins_id": "AstrBot 配置 → 访问控制 → 管理员 →「管理员 ID」（admins_id）",
    "timezone": "AstrBot 配置 → 系统配置 →「时区」（timezone）",
    "platform": "AstrBot 面板 →「机器人」",
    "session": "AstrBot 面板 →「自定义规则」（会话覆盖）",
    "plugin_set": "AstrBot 配置 → 插件 →「可用插件」（plugin_set）",
    "whitelist": "AstrBot 配置 → 访问控制 → 白名单（platform_settings.enable_id_white_list / id_whitelist）",
}
ASTR_SELF = "AstrBot 本体（不是本插件的配置）"

# 数字配置的范围（跟 main.py 里 self._c(键, 默认, 最小, 最大) 夹的一样；单测会对）：超出的按最近的上 / 下限算，写坏的按默认
NUMS = (
    ("quiet_default_min", 1, 1440, 30),
    ("max_hours", 0.1, 720, 24),
    ("hush_hours", 0.1, 168, 24),
    ("hush_other_min", 1, 10080, 30),
    ("judge_daily_max", 0, 9999, 100),
    ("judge_timeout_sec", 3, 20, 8),
    ("price_miss", 0, 1000, 0.15),
    ("price_hit", 0, 1000, 0.003),
    ("price_out", 0, 1000, 0.6),
    ("react_emoji_id", 0, 10 ** 7, 124),  # 0 和负数 = 按默认的编号
    ("react_muted_emoji_id", 0, 10 ** 7, 33),
)
EMOJI_KEYS = ("react_emoji_id", "react_muted_emoji_id")


class Err:
    """main.py 收集事实时这一样读不出来：用到它的那几项变 skip（原因写进「现在」）"""

    def __init__(self, why=""):
        self.why = str(why or "读不出")

    def __repr__(self):
        return f"Err({self.why})"


def need(f, key):
    """取一样事实；是 Err → 抛 LookupError（run_all 把这一项变成 skip）"""
    v = (f or {}).get(key)
    if isinstance(v, Err):
        raise LookupError(f"{key} 读不出（{v.why}）")
    return v


_LONG = re.compile(r"\d{5,}")


def scrub(s):
    """5 位以上的数字 →「[号]」（模型名、报错里可能带着号码；跟日志兜底的写法一样）"""
    return _LONG.sub("[号]", str(s if s is not None else ""))


def clip(s, n=40):
    s = re.sub(r"\s+", " ", str(s if s is not None else "")).strip()
    return s if len(s) <= n else s[: max(1, n - 1)] + "…"


def _get(cfg, path, default=None):
    cur = cfg
    for p in str(path).split("."):
        try:
            cur = cur.get(p) if callable(getattr(cur, "get", None)) else None
        except Exception:  # noqa: BLE001  配置不是 dict / 读出错：当没有
            cur = None
        if cur is None:
            return default
    return cur


def fmt_num(x):
    """数字 → 字（1 万以上写成「1000万」，不出现 5 位以上的数字）"""
    try:
        x = float(x)
    except (TypeError, ValueError):
        return str(x)
    if abs(x) >= 10000:
        return f"{x / 10000:.4g}万"
    return f"{x:g}"


def ago_text(sec):
    try:
        s = max(0, int(sec))
    except (TypeError, ValueError):
        return ""
    if s < 60:
        return "刚刚"
    if s < 3600:
        return f"{s // 60} 分钟前"
    if s < 86400:
        return f"{s // 3600} 小时前"
    return f"{s // 86400} 天前"


def norm_version(v):
    """「4.30.0-beta.2」→「4.30.0b2」（PyPI 的写法），「v4.29.4」→「4.29.4」"""
    s = str(v or "").strip().lower()
    s = re.sub(r"^v", "", s)
    s = re.sub(r"[-_.]?beta[-_.]?", "b", s)
    s = re.sub(r"[-_.]?alpha[-_.]?", "a", s)
    return re.sub(r"[-_.]?rc[-_.]?", "rc", s)


# ───────── 配置项的中文名、在哪改 ─────────
def is_adv(node):
    """这一项是高级项（挂着 show_advanced）"""
    return isinstance(node, dict) and "show_advanced" in (node.get("condition") or {})


def name_of(key, schema=None):
    node = (schema or {}).get(key)
    return str(node.get("description") or key) if isinstance(node, dict) else str(key)


def where_of(ref, schema=None):
    """plugin:键 →「本插件配置 →「中文名」」（高级项带「（先打开「显示高级项」）」）；astrbot:键 → WebUI 位置 + 键名"""
    kind, _, key = str(ref or "").partition(":")
    if kind == "plugin":
        return f"本插件配置 →「{name_of(key, schema)}」" + (ADV if is_adv((schema or {}).get(key)) else "")
    if kind == "astrbot":
        return ASTR_WHERE.get(key, f"AstrBot 配置（{key}）")
    return ""


def where_many(keys, schema=None):
    """几项本插件配置一起：「本插件配置 →「A」「B」」（有高级项就带一句先打开）"""
    keys = list(keys)
    adv = any(is_adv((schema or {}).get(k)) for k in keys)
    return "本插件配置 →" + "".join(f"「{name_of(k, schema)}」" for k in keys) + (ADV if adv else "")


def item(id_, group, status, title, *, now="", why="", fix="", where="", ref="", refs=None, scope="global", tip=False, g=""):
    d = {"id": id_, "group": group, "status": status, "title": title, "now": now, "why": why, "fix": fix,
         "where": where, "ref": ref, "scope": scope}
    if tip:
        d["tip"] = True
    if refs:
        d["refs"] = list(refs)
    if g:
        d["_g"] = str(g)
    return d


# ════════════════════════════ 通用的十项（三.4）════════════════════════════
def chk_version(f):
    plugin = str(f.get("version") or "")
    v = norm_version(need(f, "astrbot"))
    if not v:
        return item("core.version", G_VER, "skip", "AstrBot 版本读不到", now=f"插件 {plugin}", why="测过的是 4.29.4 和 4.30.0b2。")
    now = f"插件 {plugin} · AstrBot {v}"
    if v in TESTED:
        return item("core.version", G_VER, "ok", f"AstrBot {v}（测过）", now=now)
    t = Y.version_tuple(v)
    if t and NO_DECISION[0] <= t <= NO_DECISION[1]:
        return item("core.version", G_VER, "warn", f"AstrBot {v} 没测过", now=now,
                    why="测过的是 4.29.4 和 4.30.0b2。这一版没有决策模型：拿不准问模型这一路退回对话模型（往往最贵）。",
                    fix="升级到 4.29.4 或更新的版本。", where=ASTR_SELF)
    return item("core.version", G_VER, "warn", f"AstrBot {v} 没测过", now=now,
                why="测过的是 4.29.4 和 4.30.0b2；别的版本多半也能用，遇到问题先看日志。", fix="遇到问题时换回测过的版本。", where=ASTR_SELF)


def chk_platform(f):
    p = need(f, "platforms") or {}
    qq = [x for x in (p.get("qq") or []) if isinstance(x, dict)]
    where = ASTR_WHERE["platform"]
    why = "本插件只管 QQ 群（NapCat 给的群身份、禁言通知）：没有 QQ 平台就什么都不管。"
    if qq:
        on = [x for x in qq if x.get("connected")]
        if on:
            n = sum(max(1, int(x.get("n") or 0)) for x in on)
            return item("core.platform", G_PLAT, "ok", "QQ（aiocqhttp）已连上", now=f"{len(qq)} 个 QQ 平台，连着 {n} 个号")
        if all(x.get("connected") is None for x in qq):
            return item("core.platform", G_PLAT, "ok", "QQ（aiocqhttp）平台在", now="连没连上还没查（发 /说了算 体检 会查一次）")
        return item("core.platform", G_PLAT, "warn", "QQ 还没连上", now=f"{len(qq)} 个 QQ 平台，NapCat 没连上来（刚开机的话再等一会儿）",
                    why="连上之前收不到群消息、查不了禁言。", fix="看 NapCat 那边反向 WebSocket 的地址、端口、token 跟 AstrBot 里填的一不一样。",
                    where=where)
    conf = p.get("configured")
    cq = [c for c in conf if isinstance(c, dict) and str(c.get("type") or "") == "aiocqhttp"] if isinstance(conf, list) else None
    if cq is not None and not cq:
        return item("core.platform", G_PLAT, "error", "没有 QQ（aiocqhttp）平台", now="AstrBot 里没配 QQ 平台", why=why,
                    fix="加一个 OneBot v11（aiocqhttp）平台，再让 NapCat 连上来。", where=where)
    if cq and not any(truthy(c.get("enable"), True) for c in cq):
        return item("core.platform", G_PLAT, "error", "QQ（aiocqhttp）平台关着", now="配了，但没启用", why=why, fix="把它打开。", where=where)
    if f.get("booting"):
        return item("core.platform", G_PLAT, "skip", "QQ（aiocqhttp）平台", now="开机时平台还没加载完：加载完会再查一遍")
    if cq:
        return item("core.platform", G_PLAT, "error", "QQ（aiocqhttp）平台没跑起来", now="配了、也启用了，但没加载起来", why=why,
                    fix="看 AstrBot 日志里这个平台为什么没起来（多半是端口被占了）。", where=where)
    return item("core.platform", G_PLAT, "error", "没有 QQ（aiocqhttp）平台", now="没找到加载着的 QQ 平台", why=why,
                fix="加一个 OneBot v11（aiocqhttp）平台，再让 NapCat 连上来。", where=where)


def chk_enabled(f):
    cfg = need(f, "config") or {}
    if truthy(cfg.get("enabled"), True):
        return item("core.enabled", G_SW, "ok", "总开关开着")
    return item("core.enabled", G_SW, "error", "总开关关着：什么都不管", now="关",
                why="群管说「安静点」不算，被 QQ 禁言了也照常叫模型。", fix="打开。",
                where=where_of("plugin:enabled", f.get("schema")), ref="plugin:enabled")


SESSION_NOW = {  # 这个群是在哪儿关的（session 事实里每一条的 via，fishkit.session_allows 给的依据）
    "disabled_plugins": "4.30 的会话覆盖",
    "blacklist": "4.30 的会话覆盖（id_blacklist）",
    "provider_settings.enable": "这个群生效的配置关了 AI",
    "session_plugin_config": "4.29.4：WebUI「自定义规则」（会话管理）里关的",
    "session_service_config": "4.29.4：WebUI「自定义规则」（会话管理）里关的",
    "plugin_set": "这个群走的那份配置文件没启用本插件（plugin_set）",
    "whitelist": "开着 ID 白名单，这个群不在里面",
}
SESSION_WHERE = {"plugin_set": "plugin_set", "whitelist": "whitelist"}  # 别的都在 ASTR_WHERE["session"]


def chk_session(f):
    """按会话关了本插件 / AI（groupadmin-13 复查，两版都查：4.30 的会话覆盖；4.29.4 WebUI「自定义规则」写进 sp 的；两版都看
    配置文件的 plugin_set 和白名单）：这次运行见过的群里有就按群提示。session 是 None（还没查过、读不到）→ 不出这一项"""
    s = need(f, "session")
    if s is None:
        return []
    hits = [h for h in (s.get("hits") or []) if isinstance(h, dict)]
    if not hits:
        return item("core.session", G_SW, "ok", "没有群单独关了本插件或 AI", now=f"查了这次运行见过的 {int(s.get('checked') or 0)} 个群")
    out = []
    for h in hits:
        show = str(h.get("show") or "群#?")
        how = str(h.get("via") or "disabled_plugins")
        what = [x for x, y in (("关了本插件", h.get("plugin_off")), ("关了 AI", h.get("llm_off")),
                               ("停用了这个会话", h.get("blacklisted")), ("不在白名单里", h.get("not_listed"))) if y]
        if h.get("plugin_off"):
            why = "这个群里本插件不跑：群管说「安静点」不算，被禁言了也照常叫模型。"
        elif h.get("not_listed"):
            why = "AstrBot 不响应这个群的消息：本插件拦不拦都一样。"
        else:
            why = "这个群本来就不叫模型：本插件拦不拦都一样。"
        out.append(item(f"core.session@{str(h.get('g') or '')[-6:]}", G_SW, "ok", f"{show} 单独{'、'.join(what) or '改了设置'}",
                        tip=True, now=SESSION_NOW.get(how, "4.30 的会话覆盖"), why=why, fix="是故意关的就不用管；不是就去改回来。",
                        where=ASTR_WHERE[SESSION_WHERE.get(how, "session")], scope=f"group:{show}", g=h.get("g")))
    return out


def _caps(f):
    return need(f, "caps") or {}


def chk_temp_part(f):
    c = _caps(f)
    if c.get("temp_part"):
        if c.get("temp_logged"):  # 4.30：下一轮不再喂给模型，但带着 _no_save 照样写进对话事件日志（history.py 的 include_temporary）
            return item("cap.temp_part", G_CAP, "ok", "给模型的状态放本轮临时段",
                        now="有（下一轮不再喂给模型、不改系统提示；4.30 仍会记在对话事件日志里：只有名字和打掉号码的原话）")
        return item("cap.temp_part", G_CAP, "ok", "给模型的状态放本轮临时段", now="有（不进对话记录、不改系统提示）")
    return item("cap.temp_part", G_CAP, "warn", "没有本轮临时段：这一轮不给模型写状态", now="拿不到 TextPart(...).mark_as_temp()",
                why="照样拦（不该回的不回），但模型不知道群里让它安静了、谁说过别接他：回 @ 的那句可能不认账。",
                fix="升级 AstrBot 到 4.29.4 或更新。", where=ASTR_SELF)


def chk_steering(f):
    s = str(_caps(f).get("steering") or "")
    if s == "any_sender":
        return item("cap.steering", G_CAP, "ok", "运行中追加：已在入口拦",
                    now="4.30：同一个群里谁的话都会被并进正在跑的那一轮 → 本插件在消息入口就挡：默认链路 should_call_llm，"
                        "另设 agent_stop_requested（自带的主动回复、别的插件 request_llm 的那条也不被并进去，照常到「要叫模型之前」再拦）")
    if s == "same_sender":
        return item("cap.steering", G_CAP, "ok", "运行中追加：只并同一个人的", now="4.29：只有同一个人的话会被并进他那一轮；入口闸门照样先挡")
    return item("cap.steering", G_CAP, "skip", "运行中追加", now="认不出这一版的规则（入口闸门照样挡）")


def chk_tool_hook(f):
    if _caps(f).get("tool_hook"):
        return item("cap.tool_hook", G_CAP, "ok", "模型用工具直接发也拦得住", now="有 on_using_llm_tool：send_message_to_user 按目标群的状态再判")
    return item("cap.tool_hook", G_CAP, "warn", "模型用工具直接发的拦不住", now="这个 AstrBot 没有 on_using_llm_tool",
                why="模型调 send_message_to_user 直接发到群里，不经过发送前那一步。", fix="升级 AstrBot 到 4.29.4 或更新。", where=ASTR_SELF)


def chk_stop_turns(f):
    """active_event_registry：只在「静音时打断正在生成的回复」开着时查"""
    cfg = need(f, "config") or {}
    if not truthy(cfg.get("stop_inflight_on_mute"), False):
        return []
    ref = "plugin:stop_inflight_on_mute"
    if _caps(f).get("stop_turns"):
        return item("cap.stop_turns", G_CAP, "ok", "静音时打断正在生成的回复：接口在",
                    now="静音那一刻叫停这个群正在生成的回复（也会取消这个群正在跑的后台工具任务）")
    return item("cap.stop_turns", G_CAP, "warn", "「静音时打断正在生成的回复」开着，但叫停不了", now="这个 AstrBot 拿不到 active_event_registry",
                why="只在发送前、工具直发时按状态拦：正在生成的那条照样生成完、花完 token。",
                fix="升级 AstrBot；或者关掉这一项（关着也是在发送前拦）。", where=where_of(ref, f.get("schema")), ref=ref)


def chk_web(f):
    c = _caps(f)
    if c.get("web"):
        return item("cap.web", G_CAP, "ok", "面板能用", now="AstrBot 面板 → 插件 → 鱼力max · 群管说了算")
    return item("cap.web", G_CAP, "warn", "面板不可用", now=clip(c.get("web_why") or "这个 AstrBot 没有 astrbot.api.web", 60),
                why="看不到面板（各群状态、体检、花费）；指令照常能用。", fix="升级 AstrBot 到 4.29 以后的版本。", where=ASTR_SELF)


def chk_busy(f):
    """「这个会话是不是正在回」走哪一路：只给 4.30 上改状态那句等上一轮收尾用（B3）"""
    b = str(_caps(f).get("busy") or "")
    if b == "n/a":
        return item("cap.busy", G_CAP, "ok", "「正在回」探测：不用", now="4.29 只并同一个人的话：改状态那句不用等上一轮")
    if b == "runtimes":
        return item("cap.busy", G_CAP, "ok", "「正在回」探测：读 active_turn",
                    now="4.30：读 context.agent 里各个 runtime 的 active_turn，只给改状态那句最多等 3 秒用")
    if b == "none":
        return item("cap.busy", G_CAP, "warn", "4.30 上拿不到「正在回」的接口", now="context.agent 里没有 _runtimes",
                    why="改状态的那句不等上一轮收尾：可能被并进上一轮，模型看不到「刚改了什么」（状态照改）。",
                    fix="换用更新的 AstrBot；不用改配置。", where=ASTR_SELF)
    return item("cap.busy", G_CAP, "skip", "「正在回」探测", now="认不出这一版走哪一路")


def chk_errors(f):
    if _caps(f).get("run_end_reason"):
        return item("cap.errors", G_CAP, "ok", "报错识别：4.30 那一路", now="认 _llm_error_code 和报错开头；AstrBot 的报错文案在发送前也按状态拦")
    return item("cap.errors", G_CAP, "ok", "报错识别：4.29.4 那一路", now="认人格自定义的报错文案和「LLM 响应错误」开头；发送前也按状态拦")


def chk_model(f):
    cfg = need(f, "config") or {}
    j = need(f, "judge") or {}
    schema = f.get("schema")
    pref = "plugin:judge_provider_id"
    if not truthy(cfg.get("use_llm"), False):
        return item("model.judge", G_MODEL, "ok", "拿不准时不问模型（默认）", now="「规则拿不准时问一次模型」关着：不额外调模型")
    pid = str(cfg.get("judge_provider_id") or "").strip()
    booting_unknown = bool(f.get("booting")) and not j.get("providers_loaded")
    chat_why = f"对话模型往往最贵，还常开着思考；这一路每天最多 {int(j.get('max_chat') or 0)} 次（「每天最多几次」没改过时按这个）。"
    if pid:
        if j.get("pid_exists"):
            return item("model.judge", G_MODEL, "ok", "拿不准时问指定的模型", now=f"问「{clip(pid, 24)}」")
        if booting_unknown:
            return item("model.judge", G_MODEL, "skip", "拿不准时问指定的模型", now="开机时模型还没加载完：加载完会再查一遍")
        return item("model.judge", G_MODEL, "error", "拿不准时问的模型找不到", now=f"填的「{clip(pid, 24)}」找不到",
                    why="拿不准的那几句问不成，一律不改。", fix="重新选一个（选个便宜的）。", where=where_of(pref, schema), ref=pref)
    if not j.get("decision_api"):
        return item("model.judge", G_MODEL, "warn", "拿不准时问的是这个群的对话模型", now="这个 AstrBot 没有决策模型（4.29.4 起才有）",
                    why=chat_why, fix="选个便宜的。", where=where_of(pref, schema), ref=pref)
    ready = j.get("decision_ready")
    if ready:
        return item("model.judge", G_MODEL, "ok", "拿不准时先问 AstrBot 的决策模型", now="决策模型配了（没答上来再问这个群的对话模型）")
    if ready is None or booting_unknown:
        return item("model.judge", G_MODEL, "skip", "拿不准时问哪个模型",
                    now="查不到 AstrBot 配没配决策模型（开机时可能还没加载完）：没配会退到这个群的对话模型")
    return item("model.judge", G_MODEL, "warn", "拿不准时问的是这个群的对话模型", now="AstrBot 没配决策模型，本插件也没选模型",
                why=chat_why, fix="选个便宜的；或者在 AstrBot 里配一个决策模型。", where=where_of(pref, schema), ref=pref)


def chk_spend(f):
    cfg = need(f, "config") or {}
    j = need(f, "judge") or {}
    schema = f.get("schema")
    today, cap = int(j.get("today") or 0), int(j.get("max") or 0)
    dec = int(j.get("decision_calls") or 0)
    now = f"今天问了 {fmt_num(today)} / {fmt_num(cap)} 次" + (f"（决策模型 {fmt_num(dec)} 次：只记次数，拿不到 token 数）" if dec else "")
    if not truthy(cfg.get("use_llm"), False):
        return item("spend.judge", G_COST, "ok", "默认不额外调模型", now=now if today else "今天 0 次（「规则拿不准时问一次模型」关着）")
    off, doff = str(j.get("off_until_text") or ""), str(j.get("decision_off_until_text") or "")
    if off or doff:
        what = "、".join(x for x in ((f"问模型停到 {off}" if off else ""), (f"决策模型停到 {doff}" if doff else "")) if x)
        return item("spend.judge", G_COST, "warn", "问模型连续失败，先停着", now=f"{what}；{now}",
                    why="连续 5 次没问成就先停 10 分钟：这期间拿不准的都不改（没问成的不占每天的名额）。",
                    fix="看日志里问模型为什么失败（超时、报错、模型挂了）；到点会自己再试。",
                    where=where_of("plugin:judge_provider_id", schema), ref="plugin:judge_provider_id")
    ref = "plugin:judge_daily_max"
    if cap <= 0:
        return item("spend.judge", G_COST, "warn", "开着「问模型」，但每天最多 0 次", now=now, why="一次都不会问：拿不准的照旧不改。",
                    fix="填一个正数（默认 100），或者关掉「规则拿不准时问一次模型」。", where=where_of(ref, schema), ref=ref)
    if today >= cap:
        return item("spend.judge", G_COST, "warn", "今天问模型的次数用完了", now=now,
                    why="今天剩下拿不准的都不改；按 AstrBot 的时区第二天清零。", fix="嫌不够就调大。", where=where_of(ref, schema), ref=ref)
    return item("spend.judge", G_COST, "ok", "问模型的次数还够", now=now)


def chk_store(f):
    s = need(f, "store") or {}
    h = str(s.get("health") or "")
    if h:
        return item("store", G_STORE, "error", "存档有问题", now=clip(h, 80),
                    why="状态（谁让它安静到几点、谁说过别接他）可能没存下来，重启会丢；读不了时只读，不会拿空数据盖掉好存档。",
                    fix="看日志里「存档」那几行：坏档已经改名 .broken 留着；只读时等占用（杀毒、同步盘）解除后重启插件。", where=PLUGIN_FILE)
    hm = str(s.get("last_write_hm") or "")
    now = f"最近一次写盘 {hm}（{ago_text(s.get('last_write_ago'))}）" if hm else "还没写过盘（没改过状态）"
    return item("store", G_STORE, "ok", "存档能读能写", now=now)


def chk_tz(f):
    t = need(f, "tz") or {}
    name, doc = str(t.get("name") or "").strip(), str(t.get("doctor") or "")
    bad = bool(name) and t.get("zoneinfo_ok") is False
    if doc or bad:
        return item("tz", G_TZ, "warn", "时区没生效", now=clip(doc or f"时区「{name}」本插件认不出：「到 8 点」这种钟点按北京时间算", 120),
                    why="群管说「安静到 8 点」「到晚上」按这个时区算；认不出就按北京时间，跟 AstrBot 给模型的「现在」可能差几个小时。",
                    fix="写成 IANA 时区名（比如 Asia/Shanghai）；Windows 上没有时区数据的，给 AstrBot 装上 tzdata（pip install tzdata）。",
                    where=ASTR_WHERE["timezone"], ref="astrbot:timezone")
    return item("tz", G_TZ, "ok", f"时区：{clip(name, 30)}", now="「到 8 点」「到晚上」按这个时区算")


def chk_astrbot(f):
    """AstrBot 设置里会打架的（三.5）：每一份配置文件都查（活人感 selfcheck.check_all 的做法）"""
    profs = [p for p in (need(f, "profiles") or []) if isinstance(p, dict)]
    cfg = need(f, "config") or {}
    schema = f.get("schema")
    many = len(profs) > 1
    seen = int(f.get("stream_seen") or 0) if not isinstance(f.get("stream_seen"), Err) else 0
    out = []
    for i, p in enumerate(profs):
        c = p.get("cfg") or {}
        tag = f"（配置文件「{clip(p.get('name'), 12)}」）" if many else ""
        sfx = f"@{i}" if many else ""
        ps = _get(c, "provider_settings", {}) or {}
        on = truthy(_get(ps, "streaming_response"), False)
        strat = str(_get(ps, "unsupported_streaming_strategy", "realtime_segmenting") or "realtime_segmenting")
        if on and strat != "turn_off":
            out.append(item(f"astrbot.streaming{sfx}", G_ASTR, "warn", f"「流式输出」开着{tag}",
                            now="开（QQ 不支持流式，按「实时分段回复」边生成边发）" + (f"；今天 {seen} 个群出现过流式的一轮" if seen else ""),
                            why="发送前复查拦不到流式回复：叫模型之后群管才说「闭嘴」，正在生成的那条照发；不 @ 的「别接我的话」拿不到「它刚回了谁」。",
                            fix="关掉；或者把「不支持流式回复的平台」选成「关闭流式回复」。要拦正在生成的那条，打开"
                                + where_of("plugin:stop_inflight_on_mute", schema) + "。",
                            where=ASTR_WHERE["provider_settings.streaming_response"], ref="astrbot:provider_settings.streaming_response",
                            refs=["astrbot:provider_settings.streaming_response", "plugin:stop_inflight_on_mute"]))
        elif on:
            out.append(item(f"astrbot.streaming{sfx}", G_ASTR, "ok", f"「流式输出」开着，但 QQ 上不流式{tag}",
                            now="「不支持流式回复的平台」选了「关闭流式回复」：QQ 上整段生成完再发，发送前复查拦得到"))
        else:
            out.append(item(f"astrbot.streaming{sfx}", G_ASTR, "ok", f"「流式输出」关着{tag}", now="整段生成完再发：发送前复查拦得到"))
        if truthy(_get(c, "platform_settings.unique_session"), False):
            out.append(item(f"astrbot.unique_session{sfx}", G_ASTR, "ok", f"「隔离对话」开着{tag}", tip=True, now="开：群里一人一个会话",
                            why="本插件按群管，照常；4.30 的「运行中追加」变成一人一个会话（入口闸门照样挡）；天使之心的静默也是一人一份（群管恢复时一起清）。",
                            fix="不用改；想群里共用一份对话记录就关掉。", where=ASTR_WHERE["platform_settings.unique_session"],
                            ref="astrbot:platform_settings.unique_session"))
        if truthy(cfg.get("astrbot_admin_counts"), True):
            ids = _get(c, "admins_id", []) or []
            ids = [ids] if isinstance(ids, str) else list(ids) if isinstance(ids, (list, tuple)) else []
            qq = [x for x in ids if str(x).strip().isdigit()]
            if qq:
                out.append(item(f"astrbot.admins{sfx}", G_ASTR, "ok", f"AstrBot 管理员：{len(qq)} 个 QQ 号{tag}"))
            else:
                out.append(item(f"astrbot.admins{sfx}", G_ASTR, "ok", f"AstrBot 管理员里没有 QQ 号{tag}", tip=True,
                                now=f"「管理员 ID」里有 {len(ids)} 项，没有数字 QQ（默认只有「astrbot」）",
                                why="「AstrBot 管理员说了算」开着也认不出人：现在只有群主、群管理员说了算。",
                                fix="想让自己在哪个群说都算：把你的 QQ 号填进来（私聊它发 /sid 看得到）；用不着这一档就关掉"
                                    + where_of("plugin:astrbot_admin_counts", schema) + "。",
                                where=ASTR_WHERE["admins_id"], ref="astrbot:admins_id", refs=["astrbot:admins_id", "plugin:astrbot_admin_counts"]))
    return out


def chk_yields(f):
    """让路表（core/yields.py）：装了并启用的同类插件"""
    found = [r for r in (need(f, "yields") or []) if isinstance(r, dict)]
    angel = f.get("angel")
    out = []
    for r in found:
        key = str(r.get("key") or "")
        where = f"{r.get('name')}的配置（本插件只提示，不替你改）"
        now = f"装了并启用（{clip(r.get('found'), 40)}）"
        status = "ok" if r.get("kind") == Y.GUARD else "warn"
        title = str(r.get("title") or "")
        if key == "angel_heart":
            words = None if isinstance(angel, Err) else (angel or {}).get("words")
            if words is None:
                out.append(item("yield.angel_heart", G_PEER, "skip", "天使之心装了，掌嘴词读不到", now="它可能改了内部结构"))
                continue
            if not words:
                out.append(item("yield.angel_heart", G_PEER, "ok", "天使之心的掌嘴词是空的", now="闭嘴只听本插件的（只认群管）"))
                continue
            now = "掌嘴词：" + "、".join(f"「{clip(w, 8)}」" for w in list(words)[:3]) + (" 等" if len(words) > 3 else "")
        out.append(item(f"yield.{key}", G_PEER, status, title, now=now, why=str(r.get("what") or ""), fix=str(r.get("off") or ""),
                        where=where))
    if not found:
        out.append(item("yield.none", G_PEER, "ok", "没装跟本插件打架的插件", now=f"查了 {len(Y.KNOWN)} 种（主动消息、各种「闭嘴」、天使之心……）"))
    return out


def chk_family(f):
    """兄弟插件：认 AI 的联动、活人感的冷场试探 / 收尾（< v0.6.0 冒话之前不问本插件）、掉线补回"""
    fam = need(f, "family") or {}
    out = []
    ag = fam.get("aiguard") or {}
    if ag.get("installed") and ag.get("api"):
        out.append(item("family.aiguard", G_PEER, "ok", "装了认 AI", now="认出来的别人家的 AI，就算是群管也不听它的"))
    elif ag.get("installed"):
        out.append(item("family.aiguard", G_PEER, "warn", "认 AI 装了，但问不了它", now="它没有 is_bot 接口（版本对不上？）",
                        why="别人家的 AI 当了群主 / 群管理员，它让安静也算。", fix="把鱼力max · 认 AI 升到最新版。", where="鱼力max · 认 AI"))
    else:
        out.append(item("family.aiguard", G_PEER, "ok", "没装认 AI", tip=True, now="没装鱼力max · 认 AI",
                        why="别人家的 AI 当了群主 / 群管理员，它让安静也算（本插件只看 QQ 给的身份，分不出对方是不是机器人）。",
                        fix="介意就一起装上鱼力max · 认 AI（认出来的别家 AI 说了不算）。", where="AstrBot 插件市场"))
    al = fam.get("alive") or {}
    if al.get("installed"):
        ver = str(al.get("version") or "")
        t = al.get("talks")
        vt = Y.version_tuple(ver)
        if vt and vt >= Y.ALIVE_ASKS:
            out.append(item("family.alive", G_PEER, "ok", "活人感冒话之前先问本插件", now=f"活人感 {ver}：冷场试探、收尾那句发之前先问群管说了算"))
        elif not isinstance(t, dict):
            out.append(item("family.alive", G_PEER, "skip", "活人感的冷场试探 / 收尾", now=f"活人感 {ver or '?'}：配置读不到"))
        elif t.get("probe") or t.get("exit"):
            what = "、".join(x for x, y in (("冷场试探", t.get("probe")), ("收尾", t.get("exit"))) if y)
            out.append(item("family.alive", G_PEER, "warn", "活人感的冷场试探 / 收尾会自己冒话", now=f"活人感 {ver or '?'}：{what}开着",
                            why="它冒话之前不会先问群管说了算：群管让它安静 / 静音了，冷场试探、收尾那句照发（它直接发，不经过模型请求和发送前那一步）。",
                            fix="把活人感升到 v0.6.0 以上（冒话之前先问群管说了算）；或者在活人感配置 → 群聊节奏里把「冷场：试探一句的概率」调成 0"
                                "（档位不是「自定义」时先把「档位」改成「自定义」）、关掉「收尾：到点时说句收尾话」。",
                            where="鱼力max · 活人感的配置（本插件只提示，不替你改）"))
        else:
            out.append(item("family.alive", G_PEER, "ok", "活人感的冷场试探、收尾都关着", now=f"活人感 {ver or '?'}"))
    if (fam.get("catchup") or {}).get("installed"):
        out.append(item("family.catchup", G_PEER, "ok", "装了掉线补回", now="补回之前先问本插件：静音、被禁言的群先不补"))
    return out


# ════════════════════════════ 本插件自己的（三.6）════════════════════════════
WHO_KEYS = ("owner_counts", "admin_counts", "astrbot_admin_counts")
WHO_NAME = {"owner_counts": "群主", "admin_counts": "群管理员", "astrbot_admin_counts": "AstrBot 管理员"}
CUSTOM_KEYS = ("extra_quiet_words", "extra_mute_words", "extra_restore_words")


def chk_who(f):
    cfg = need(f, "config") or {}
    on = [k for k in WHO_KEYS if truthy(cfg.get(k), True)]
    if not on:
        refs = [f"plugin:{k}" for k in WHO_KEYS]
        return item("own.who", G_OWN, "error", "三个「谁说了算」全关了：没人能让它安静", now="群主、群管理员、AstrBot 管理员说的都不算",
                    why="认出来的「安静点」「闭嘴」一律当没说；/说了算 安静 也没人能用。", fix="至少打开一个。",
                    where=where_many(WHO_KEYS, f.get("schema")), ref=refs[0], refs=refs)
    return item("own.who", G_OWN, "ok", "谁说了算：" + "、".join(WHO_NAME[k] for k in on))


def chk_custom(f):
    c = need(f, "custom") or {}
    if not c.get("configured"):
        return item("own.custom", G_OWN, "ok", "没填自定义说法", now="只认内置的说法")
    bad = [f"「{clip(w, 12)}」{why}" for w, why in (c.get("skipped") or [])]
    for w, k, b in c.get("conflicts") or []:
        if b == "别接我的话":
            bad.append(f"「{clip(w, 12)}」填在「{k}」里，它也是群友的「别接我的话 / 可以理我了」")
        else:
            bad.append(f"「{clip(w, 12)}」填在「{k}」里，内置说法会认成「{b}」")
    if not bad:
        n = int(c.get("count") or 0)
        return item("own.custom", G_OWN, "ok", "自定义说法都认", now=f"{n} 个说法" if n else "")
    refs = [f"plugin:{k}" for k in CUSTOM_KEYS]
    return item("own.custom", G_OWN, "warn", f"自定义说法有 {len(bad)} 个要看一眼", now="；".join(bad[:3]) + ("……" if len(bad) > 3 else ""),
                why="少于 2 个字的、两个方向都填了的不认；方向跟内置说法相反的以自定义为准，群里说的时候容易跟想的不一样。",
                fix="改一改这几个说法。", where=where_many(CUSTOM_KEYS, f.get("schema")), ref=refs[0], refs=refs)


def chk_resident(f):
    """常驻档（groupadmin-06）：忘了关就会一直安静 —— 每个开着的群一条提示（按群：群里发指令只看本群的）"""
    res = [r for r in (need(f, "resident") or []) if isinstance(r, dict)]
    if not res:
        return item("own.resident", G_OWN, "ok", "没有群开着常驻档", now="安静 / 静音都会到点自己恢复")
    out = []
    for r in res:
        show = str(r.get("show") or "群#?")
        by = " ".join(x for x in (str(r.get("by") or ""), str(r.get("t_text") or "")) if x) or "有人"
        out.append(item(f"own.resident@{str(r.get('g') or '')[-6:]}", G_OWN, "ok", f"{show} 开着常驻「{MODE.get(r.get('mode'), '安静')}」",
                        tip=True, now=f"{by} 设的，不会自己到点",
                        why="常驻档忘了关就会一直这样（只回 @）：「可以说话了」、/说了算 解除 只撤临时的。",
                        fix="要撤：在那个群发 /说了算 常驻 取消（群主 / AstrBot 管理员），或者在面板里点「撤常驻」。",
                        scope=f"group:{show}", g=r.get("g")))
    return out


def chk_tasks(f):
    """静音期间 AstrBot 的定时 / 后台任务（groupadmin-15）：默认放行、只记一笔"""
    cfg = need(f, "config") or {}
    t = need(f, "tasks") or {}
    let, blocked = int(t.get("let") or 0), int(t.get("blocked") or 0)
    blocks = truthy(cfg.get("mute_blocks_tasks"), False)
    now = f"今天静音中放行了 {fmt_num(let)} 个、拦下 {fmt_num(blocked)} 个定时 / 后台任务"
    ref = "plugin:mute_blocks_tasks"
    if blocks:
        return item("own.tasks", G_OWN, "ok", "静音时定时 / 后台任务一律拦", now=now)
    if let:
        return item("own.tasks", G_OWN, "ok", "静音中有定时 / 后台任务照常跑了", tip=True, now=now,
                    why="默认只记不做：静音时 AstrBot 的定时任务、后台任务照常跑（拦下就永远丢了，不会补）。",
                    fix="想静音时也拦：打开它（被禁言时一律不跑，不用开）。", where=where_of(ref, f.get("schema")), ref=ref)
    return item("own.tasks", G_OWN, "ok", "静音时定时 / 后台任务照常跑、只记一笔", now=now)


def chk_react(f):
    """贴表情回执（groupadmin-05，「改了状态贴个表情」默认开）：协议端不支持 set_msg_emoji_like、被风控时每次只记一行 debug、
    连着 3 次停 30 分钟 —— 这次运行一次都没贴上就报警告（不然用户只觉得「改了状态没回执」，也不知道该关哪一项）；贴上过就写次数。
    react：{"on", "muted_on", "ok", "fail", "last_err", "paused"}；没给（老的事实）→ 当关着"""
    r = need(f, "react") or {}
    on, muted = bool(r.get("on")), bool(r.get("muted_on"))
    if not on and not muted:
        return item("own.react", G_OWN, "ok", "贴表情回执关着", now="改了状态、静音中被 @ 都不贴表情")
    ok, fail = int(r.get("ok") or 0), int(r.get("fail") or 0)
    ref = "plugin:react_on_change" if on else "plugin:react_when_muted_at"
    if fail and not ok:
        err = clip(scrub(r.get("last_err") or ""), 30)
        return item("own.react", G_OWN, "warn", f"贴表情贴不上（{err or '出错了'}）：协议端可能不支持",
                    now=f"这次运行贴了 {fmt_num(fail)} 次，一次都没贴上" + ("；有号连着贴不上，先停 30 分钟" if r.get("paused") else ""),
                    why="改了状态的回执是在那条消息上贴个表情（set_msg_emoji_like）：贴不上，群管会以为没生效、插件没反应（状态照改）。",
                    fix="协议端（NapCat 等）不支持贴表情就关掉这一项；被风控就先关一阵子。", where=where_of(ref, f.get("schema")), ref=ref)
    if ok:
        return item("own.react", G_OWN, "ok", "贴表情回执：贴得上",
                    now=f"这次运行贴上 {fmt_num(ok)} 次" + (f"、没贴上 {fmt_num(fail)} 次" if fail else ""))
    return item("own.react", G_OWN, "ok", "贴表情回执开着", now="这次运行还没贴过（改了状态才贴）")


def chk_notice(f):
    cfg = need(f, "config") or {}
    if not truthy(cfg.get("notice"), False):
        return []
    ref = "plugin:notice"
    return item("own.notice", G_OWN, "ok", "「改了状态时发一句系统提示」开着", tip=True, now="开",
                why="群管每改一次状态、群友每说一次「别接我的话」，插件都在群里发一句：人多的群会刷屏。",
                fix="嫌吵就关掉（改成了会在那条消息上贴个表情当回执）。", where=where_of(ref, f.get("schema")), ref=ref)


def chk_numbers(f):
    """数字配置越界被夹回去了（二.1 第 5 条：AstrBot 保存时只查类型、不查范围）"""
    cfg = need(f, "config") or {}
    schema = f.get("schema")
    bad, keys = [], []
    for key, lo, hi, default in NUMS:
        raw = cfg.get(key)
        if raw is None:
            continue
        try:
            x = float(raw)
        except (TypeError, ValueError):
            x = None
        if x is None or x != x or isinstance(raw, bool):
            bad.append(f"「{name_of(key, schema)}」写坏了，按默认 {fmt_num(default)} 算")
            keys.append(key)
            continue
        if key in EMOJI_KEYS and x <= 0:
            bad.append(f"「{name_of(key, schema)}」填了 {fmt_num(x)}，按默认的 {fmt_num(default)} 算")
            keys.append(key)
        elif x < lo or x > hi:
            bad.append(f"「{name_of(key, schema)}」填了 {fmt_num(x)}，超出 {fmt_num(lo)}～{fmt_num(hi)}，按 {fmt_num(min(hi, max(lo, x)))} 算")
            keys.append(key)
    if not bad:
        return item("own.numbers", G_OWN, "ok", "数字配置都在范围里")
    refs = [f"plugin:{k}" for k in keys]
    return item("own.numbers", G_OWN, "warn", f"{len(bad)} 个数字配置超出范围，按夹回去的值算", now="；".join(bad[:3]) + ("……" if len(bad) > 3 else ""),
                why="AstrBot 保存时只查类型、不查范围：超出的按最近的上 / 下限算，写坏的按默认。", fix="改回范围里的数。",
                where=where_many(keys, schema), ref=refs[0], refs=refs)


# (id, 分组, 查不了时的标题, 函数)；顺序 = 面板里同一状态下的顺序
CHECKS = (
    ("core.version", G_VER, "版本", chk_version),
    ("core.platform", G_PLAT, "QQ（aiocqhttp）平台", chk_platform),
    ("core.enabled", G_SW, "总开关", chk_enabled),
    ("core.session", G_SW, "会话覆盖", chk_session),
    ("cap.temp_part", G_CAP, "本轮临时段", chk_temp_part),
    ("cap.steering", G_CAP, "运行中追加", chk_steering),
    ("cap.tool_hook", G_CAP, "工具直发", chk_tool_hook),
    ("cap.stop_turns", G_CAP, "静音时打断正在生成的回复", chk_stop_turns),
    ("cap.web", G_CAP, "面板", chk_web),
    ("cap.busy", G_CAP, "「正在回」探测", chk_busy),
    ("cap.errors", G_CAP, "报错识别", chk_errors),
    ("model.judge", G_MODEL, "拿不准时问哪个模型", chk_model),
    ("spend.judge", G_COST, "问模型的次数", chk_spend),
    ("store", G_STORE, "存档", chk_store),
    ("tz", G_TZ, "时区", chk_tz),
    ("astrbot", G_ASTR, "AstrBot 设置", chk_astrbot),
    ("yield", G_PEER, "同类插件", chk_yields),
    ("family", G_PEER, "兄弟插件", chk_family),
    ("own.who", G_OWN, "谁说了算", chk_who),
    ("own.custom", G_OWN, "自定义说法", chk_custom),
    ("own.resident", G_OWN, "常驻档", chk_resident),
    ("own.tasks", G_OWN, "静音中的定时 / 后台任务", chk_tasks),
    ("own.react", G_OWN, "贴表情回执", chk_react),
    ("own.notice", G_OWN, "系统提示", chk_notice),
    ("own.numbers", G_OWN, "数字配置", chk_numbers),
)


# ════════════════════════════ 跑、汇总、转成字 ════════════════════════════
def _why(e):
    s = str(e or "").strip()
    return clip(scrub(s or type(e).__name__), 40)


def _rank(x):
    s = x.get("status")
    if s == "error":
        return 0
    if s == "warn":
        return 1
    if s == "ok" and x.get("tip"):
        return 2
    if s == "skip":
        return 3
    return 4


def counts(items):
    c = {k: 0 for k in STATUS}
    c["tip"] = 0
    for x in items:
        s = x.get("status")
        if s in c:
            c[s] += 1
        if s == "ok" and x.get("tip"):
            c["tip"] += 1
    return c


def run_all(f, checks=None):
    """跑全部 → 三.2 的结构。单项抛异常 → skip「这一项查不了：原因」；返回不是 dict / list 的当没这一项"""
    items = []
    for cid, group, title, fn in checks or CHECKS:
        try:
            got = fn(f)
        except Exception as e:  # noqa: BLE001
            got = item(cid, group, "skip", title, now=f"这一项查不了：{_why(e)}")
        for x in got if isinstance(got, list) else [got]:
            if isinstance(x, dict) and x.get("status") in STATUS:
                items.append(x)
    items.sort(key=_rank)
    av = f.get("astrbot")
    return {
        "plugin": str(f.get("plugin") or ""),
        "name": str(f.get("name") or ""),
        "version": str(f.get("version") or ""),
        "astrbot": "" if isinstance(av, Err) else norm_version(av),
        "at": int(f.get("at") or 0),
        "summary": counts(items),
        "items": items,
    }


def _clean(v):
    if isinstance(v, str):
        return scrub(v)
    if isinstance(v, dict):
        return {k: _clean(x) for k, x in v.items() if not str(k).startswith("_")}
    if isinstance(v, (list, tuple)):
        return [_clean(x) for x in v]
    return v


def public(rep, items=None, **extra):
    """给面板 / 外面看的那一份：去掉 _ 开头的内部字段，字里 5 位以上的数字打掉；items 给了就只放这几项（汇总跟着重算）"""
    r = dict(rep or {})
    r["items"] = list(r.get("items") or []) if items is None else list(items)
    r["summary"] = counts(r["items"])
    r.update(extra)
    return _clean(r)


def problems(items):
    """聊天里要列出来的：错误 → 警告 → 提示"""
    return sorted([x for x in items if x.get("status") in ("error", "warn") or (x.get("status") == "ok" and x.get("tip"))], key=_rank)


def _tag(x):
    return TIP if x.get("status") == "ok" and x.get("tip") else STATUS_NAME.get(x.get("status"), "?")


def fix_text(x):
    """「改：」那一句：去哪改 → 怎么改（「…→「流式输出」→ 关掉」）"""
    where, fix = str(x.get("where") or "").strip(), str(x.get("fix") or "").strip()
    if where and fix:
        return where + ("→ " if where.endswith(("」", "）")) else " → ") + fix
    return where or fix


def head_counts(c):
    s = f"{c['error']} 项错误、{c['warn']} 项警告、{c['ok']} 项正常"
    return s + (f"、{c['skip']} 项查不了" if c.get("skip") else "")


def to_chat(rep, items=None, *, cmd="/说了算 体检", panel=True, max_items=CHAT_MAX):
    """群里 / 私聊回的那段字（三.3）：最多列 max_items 条（群里 6 条；错误在前），多的写「还有 N 条，去面板看」；不用 emoji；
    末行「只读，没改任何设置。」（有面板再接一句去哪看全部明细）。没有面板时多的那几条：AstrBot 管理员私聊发 cmd 看得到更多"""
    items = list(rep.get("items") or []) if items is None else list(items)
    c = counts(items)
    head = f"{rep.get('name') or ''} {rep.get('version') or ''} 体检（AstrBot {rep.get('astrbot') or '?'}）：{head_counts(c)}".strip()
    lines = [head]
    probs = problems(items)
    for i, x in enumerate(probs[:max_items], 1):
        lines.append(f"【{_tag(x)}】{i}. {x.get('title')}")
        if x.get("why"):
            lines.append(f"  影响：{x['why']}")
        fx = fix_text(x)
        if fx:
            lines.append(f"  改：{fx}")
    if len(probs) > max_items:
        lines.append(f"还有 {len(probs) - max_items} 条，" + ("去面板看（AstrBot 面板 → 插件 → 鱼力max · 群管说了算 → 体检）" if panel
                                                          else f"没列出来（面板用不了；AstrBot 管理员私聊发 {cmd} 能多看几条）"))
    oks = [x for x in items if x.get("status") == "ok" and not x.get("tip")]
    if oks:
        lines.append("正常：" + "、".join(str(x.get("title")) for x in oks[:OK_SHOWN]) + ("……" if len(oks) > OK_SHOWN else "")
                     + f"（共 {len(oks)} 项）")
    if not probs:
        lines.append("没发现问题。")
    lines.append("只读，没改任何设置。" + ("全部明细：面板「体检」页。" if panel else ""))
    return scrub("\n".join(lines))


def summary_line(items, cmd="/说了算 体检"):
    """/说了算 头一行那句：「体检：1 项错误、2 项警告（发 /说了算 体检 看）」"""
    c = counts(items)
    parts = [x for x in ((f"{c['error']} 项错误" if c["error"] else ""), (f"{c['warn']} 项警告" if c["warn"] else "")) if x]
    if parts:
        s = "、".join(parts) + (f"、{c['tip']} 项提示" if c["tip"] else "")
    elif c["tip"]:
        s = f"没有错误和警告，{c['tip']} 项提示"
    else:
        s = "没发现问题"
    return f"体检：{s}（发 {cmd} 看）"


def to_log(rep, items=None, cmd="/说了算 体检", why=""):
    """开机日志：只把错误 / 警告写成一条一行，再加一行汇总 → [行]（最后一行是汇总；why：「开机」「平台加载完」）"""
    items = list(rep.get("items") or []) if items is None else list(items)
    out = []
    for x in sorted([x for x in items if x.get("status") in ("error", "warn")], key=_rank):
        s = f"体检【{STATUS_NAME[x['status']]}】{x.get('title')}"
        if x.get("now"):
            s += f"（现在：{x['now']}）"
        if x.get("why"):
            s += f"：{x['why']}"
        fx = fix_text(x)
        if fx:
            s += f" 改：{fx}"
        out.append(scrub(re.sub(r"\s+", " ", s)))
    c = counts(items)
    tail = (f"体检{f'（{why}）' if why else ''}：{head_counts(c)}" + (f"（其中 {c['tip']} 项提示）" if c["tip"] else "")
            + f"；发 {cmd} 看明细（只读，没改任何设置）")
    out.append(scrub(tail))
    return out


# ════════════════════════════ 「哪里不对」：症状 → 先看什么 → 改哪项 ════════════════════════════
# README「常见问题」、面板「哪里不对」、体检的 fix 用这一份。fix 里每一项：(配置项, 怎么改)；配置项写 plugin:键 / astrbot:键，
# 不是配置的（发哪条指令）写 ""。第一行「装了没反应」，最后一行指向体检（单测会对）
FAQ = (
    {
        "id": "no_effect",
        "symptom": "装了没反应",
        "look": "发 /说了算 体检：总开关开没开、QQ（aiocqhttp）连上没有、三个「谁说了算」是不是全关了",
        "fix": (("plugin:enabled", "打开"), ("plugin:owner_counts", "群主、群管理员、AstrBot 管理员三项至少开一个")),
    },
    {
        "id": "member",
        "symptom": "有人说「安静点」不管用",
        "look": "只认 QQ 给的身份（群主、群管理员）和 AstrBot 管理员；改名片、嘴上说「我是管理」不算。他发 /说了算 我 能看到自己算不算",
        "fix": (("plugin:admin_counts", "群管理员说的不算时：确认开着"), ("astrbot:admins_id", "想让某人在哪个群说都算：把他的 QQ 号填进来")),
    },
    {
        "id": "not_called",
        "symptom": "叫它名字说「安静点」没反应",
        "look": "没 @ 它、没引用它、没叫对名字的不算（多半是在说别人）",
        "fix": (("plugin:names", "填上它在群里的外号（至少 2 个字）"),),
    },
    {
        "id": "words",
        "symptom": "问句、群里自己的叫法不管用",
        "look": "规则拿不准就不改：「可以说话了吗」这种问句、没见过的说法。兜底：发 /说了算 安静 [时长] 或 /说了算 解除",
        "fix": (("plugin:extra_quiet_words", "填上群里自己的叫法（整句说才算）"), ("plugin:use_llm", "想让问句也认：打开（每天有上限）")),
    },
    {
        "id": "still_talks",
        "symptom": "都安静了，它还在群里冒话",
        "look": "发 /说了算 体检，看「和别的插件」那几条：直接发消息的主动插件（主动消息类插件、老版本活人感的冷场 / 收尾）"
                "本插件拦不住；开着「流式输出」时正在生成的那条照发",
        "fix": (("astrbot:provider_settings.streaming_response", "关掉"), ("plugin:stop_inflight_on_mute", "想让静音那一刻正在生成的也停：打开")),
    },
    {
        "id": "always_quiet",
        "symptom": "一直不说话、不会到点恢复",
        "look": "面板「总览」里看这个群（或在群里发 /说了算）：写着「常驻」= 常驻档不会自己到点，「可以说话了」只撤临时的；"
                "写着「QQ 禁言」= QQ 那边还禁着，或者解禁通知漏了（它每 10 分钟去 QQ 查一次）",
        "fix": (("", "常驻：群主 / AstrBot 管理员在那个群发 /说了算 常驻 取消"),
                ("", "QQ 那边早解了：面板点「清掉禁言记录」，或者群主 / 管理员发 /说了算 解除（都会马上去 QQ 复查）")),
    },
    {
        "id": "time",
        "symptom": "「安静到 8 点」到点的时间不对",
        "look": "发 /说了算 体检，看「时区」那一条",
        "fix": (("astrbot:timezone", "写成 IANA 时区名，比如 Asia/Shanghai"),),
    },
    {
        "id": "other",
        "symptom": "别的不对劲 / 不知道哪里不对",
        "look": "群主、群管理员或 AstrBot 管理员发 /说了算 体检（只读，不改设置），按它说的改；面板「体检」页有全部明细",
        "fix": (),
    },
)


def faq_refs():
    """表里提到的所有配置项（单测拿去对）"""
    return [r for e in FAQ for r, _ in e["fix"] if r]


def faq_rows(schema=None):
    """面板「哪里不对」：[{id, symptom, look, fix: [{ref, where, how}]}]"""
    return [{"id": e["id"], "symptom": e["symptom"], "look": e["look"],
             "fix": [{"ref": r, "where": where_of(r, schema), "how": how} for r, how in e["fix"]]} for e in FAQ]


def faq_md(schema=None):
    """README「常见问题」那张表（Markdown）：跟面板、体检同一份"""
    lines = ["| 症状 | 先看什么 | 改哪项 |", "|---|---|---|"]
    for e in faq_rows(schema):
        fx = "；".join(fix_text({"where": x["where"], "fix": x["how"]}) for x in e["fix"]) or "按体检说的改"
        lines.append(f"| {e['symptom']} | {e['look']} | {fx} |")
    return "\n".join(lines)
