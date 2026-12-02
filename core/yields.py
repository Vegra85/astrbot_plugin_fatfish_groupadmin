# -*- coding: utf-8 -*-
"""让路表（groupadmin-10，统一做法一.6）：跟本插件打架的同类插件，写成数据 —— 体检、README「和别的插件一起装」、单测用同一份。
不依赖 AstrBot，也不 import fishkit：detect(find) 的 find 由 main.py 给（fk.find_installed：只认装了并启用的，
按插件名 / 目录名 / 显示名里的关键字认，忽略大小写、下划线、横线；鱼力max 自家的不算）。

三类：
  DIRECT  直接发消息、本插件拦不住：它自己调模型、直接把话发到群里，不经过 AstrBot 的模型请求和发送前那一步 → 体检报警告
  OVERLAP 功能重叠、各管各的：它也有一套「闭嘴」，跟本插件互相不知道 → 警告（天使之心看掌嘴词：空的 → 正常）
  GUARD   通用防注入：本插件只防「冒充群主」「照抄本插件的系统提示」两种（groupadmin-07），别的注入交给它 → 正常
每行：key、name（显示名）、needles（关键字）、kind、title（体检那一条的标题）、what（会怎样）、off（去它哪项关）。
让路 = 只提示，不替用户关、不改别的插件的配置。清单要跟着市场更新：改这里，README 那张表由 md() 生成。

另外两样兄弟插件的判断也放这里（纯函数）：活人感的冷场试探 / 收尾开没开（alive_talks），版本号比大小（version_tuple）。
"""

import re

DIRECT = "直接发消息、本插件拦不住"
OVERLAP = "功能重叠、各管各的"
GUARD = "通用防注入"
KINDS = (DIRECT, OVERLAP, GUARD)

KNOWN = (
    {
        "key": "proactive_chat",
        "name": "主动消息（proactive_chat）",
        "needles": ("proactive_chat",),
        "kind": DIRECT,
        "title": "装了「主动消息」：它主动发的话本插件拦不住",
        "what": "它到点自己调模型、直接把话发到群里，不经过 AstrBot 的模型请求和发送前那一步：群管让它安静 / 静音了，它照样冒话。",
        "off": "不想要就关掉「群聊全局配置 → 启用群聊全局主动消息功能」，或者把这个群从「群聊会话 UMO 列表」里拿掉。",
        "quiet_title": "装了「主动消息」：它往群里主动发话的功能关着",
        "quiet_now": "「群聊全局配置 → 启用群聊全局主动消息功能」关着（它默认关），或者「群聊会话 UMO 列表」是空的：现在不往群里主动发话"
                     "（开了以后它发的本插件拦不住）",
    },
    {
        "key": "qqmind",
        "name": "QQ 机器人套件（qqmind）",
        "needles": ("qqmind",),
        "kind": DIRECT,
        "title": "装了 qqmind：它攒批 / 随机读时直接发的话本插件拦不住",
        "what": "高级档的「攒批 / 随机读」是它自己调模型、直接用 OneBot 发群消息，不经过 AstrBot 的模型请求和发送前那一步："
                "群管让它安静了，它攒够一批照样回。",
        "off": "「群聊套餐档位」填 light（只@），或者高级档的「高级档读取方式」填 at_only（这两项是手填的）。",
    },
    {
        "key": "self_evolution",
        "name": "自我进化（self_evolution）",
        "needles": ("self_evolution",),
        "kind": DIRECT,
        "title": "装了「自我进化」：它的主动插嘴本插件拦不住",
        "what": "「主动插嘴」是它自己看群、自己调模型、直接发的，不经过 AstrBot 的模型请求和发送前那一步：群管让它安静了，它照样插嘴。",
        "off": "不想要就关掉「社交参与 → 启用主动插嘴」。",
        "quiet_title": "装了「自我进化」：它的主动插嘴关着",
        "quiet_now": "「社交参与 → 启用主动插嘴」关着（它默认关）：现在不主动插嘴（开了以后它插的嘴本插件拦不住）",
    },
    {
        "key": "private_companion",
        "name": "我会永远陪着你（private_companion）",
        "needles": ("private_companion",),
        "kind": DIRECT,
        "title": "装了「我会永远陪着你」：它的主动联系本插件拦不住",
        "what": "它按自己的计划主动联系、直接发消息，不经过 AstrBot 的模型请求和发送前那一步：群管让它安静了，它的主动消息照发。",
        "off": "在它的「陪伴小屋」里关掉这个群的主动联系，或者在「陪伴小屋 → 账号与会话」里把这个群拿掉。",
    },
    {
        "key": "shutup",
        "name": "闭嘴（shutup）",
        "needles": ("shutup",),
        "kind": OVERLAP,
        "title": "装了「闭嘴」插件：两套「闭嘴」各管各的",
        "what": "它有自己的闭嘴指令（默认谁说都算：「需要管理员权限」默认关），还给模型一个让自己闭嘴的工具；跟本插件互相不知道："
                "它那层 /说了算 看不到，「可以说话了」也解不开。",
        "off": "想只听群管的：打开「需要管理员权限」，或者把「闭嘴/说话指令设置 → 闭嘴指令设置 →「闭嘴指令列表」」清空、闭嘴交给本插件。",
    },
    {
        "key": "quiet_mode",
        "name": "闭嘴模式（quiet_mode）",
        "needles": ("quiet_mode",),
        "kind": OVERLAP,
        "title": "装了「闭嘴模式」：两套「闭嘴」各管各的",
        "what": "它的闭嘴触发词默认谁说都算，闭嘴时在入口把消息整条拦掉；跟本插件互相不知道：它那层 /说了算 看不到，「可以说话了」也解不开。",
        "off": "想只听群管的：打开「单群闭嘴/张嘴是否也仅管理员可触发」，或者把「闭嘴触发词」清空。",
    },
    {
        "key": "spectrecore",
        "name": "SpectreCore",
        "needles": ("spectrecore",),
        "kind": OVERLAP,
        "title": "装了 SpectreCore：/sc 闭嘴 跟本插件各管各的",
        "what": "/sc 闭嘴 只有 AstrBot 管理员能用，而且所有群一起生效；跟本插件互相不知道：它那层 /说了算 看不到，「可以说话了」也解不开。",
        "off": "按群、按群管身份让它安静就用本插件（@ 它说「安静点」或发 /说了算 安静），别用 /sc 闭嘴。",
    },
    {
        "key": "angel_heart",
        "name": "天使之心（angel_heart）",
        "needles": ("angel_heart",),
        "kind": OVERLAP,
        "title": "天使之心的掌嘴词谁说都算",
        "what": "天使之心的掌嘴词任何人都能触发（子串匹配，「不用再闭嘴了」也算）：群友一句话它就静了，「只认群管」等于没用。"
                "群管恢复时本插件会顺手清掉它的静默。",
        "off": "想只听群管的就把它清空（「点名与交互」→「掌嘴词」）。",
    },
    {
        "key": "antipromptinjector",
        "name": "通用防注入（antipromptinjector）",
        "needles": ("antipromptinjector",),
        "kind": GUARD,
        "title": "装了通用防注入：别的注入交给它",
        "what": "本插件只防「冒充群主」「照抄本插件的系统提示」这两种（只给模型写事实），别的提示词注入交给它。",
        "off": "不用改。",
    },
)

FIELDS = ("key", "name", "needles", "kind", "title", "what", "off")
TALKS = ("proactive_chat", "self_evolution")  # 读得到它的配置、看得出那个功能开没开的（talks_on）


def _pb(v):
    """照 self_evolution 的 _parse_bool：bool 照用；字符串 true / 1 / yes / on 算开；别的按默认（关）"""
    if isinstance(v, bool):
        return v
    if isinstance(v, str):
        return v.strip().lower() in ("true", "1", "yes", "on")
    return False


def talks_on(key, cfg):
    """直接发消息的那几家，那个功能现在开没开（只读它的配置，排查表 groupadmin 35 / 37）→ True / False；不认得 / 读不到 → None（照报建议）。
    proactive_chat：「群聊全局配置」（group_settings）的「启用群聊全局主动消息功能」（enable，它默认关）开着、而且「群聊会话 UMO 列表」
      （session_list）不空，才往群里主动发（照它 core/services/config_service.py 的 _get_typed_session_config：两样缺一样就没有会话配置）；
    self_evolution：「社交参与」（engagement）的「启用主动插嘴」（interject_enabled，默认关；老的平铺键 interject_enabled 也认，照它 config.py）"""
    if key not in TALKS or cfg is None or not callable(getattr(cfg, "get", None)):
        return None
    try:
        if key == "proactive_chat":
            g = cfg.get("group_settings", {})
            if g is None:
                g = {}
            if not isinstance(g, dict):
                return None
            if not g.get("enable", False):
                return False
            lst = g.get("session_list", [])
            if not isinstance(lst, (list, tuple)):
                return None
            return any(isinstance(x, str) and x for x in lst)
        e = cfg.get("engagement", {})
        if isinstance(e, dict) and "interject_enabled" in e:
            return _pb(e.get("interject_enabled"))
        return _pb(cfg.get("interject_enabled", False))
    except Exception:  # noqa: BLE001
        return None


def detect(find):
    """find(关键字元组) → 装了并启用的插件名列表（main.py 给 fk.find_installed）→ [这一行 + {"found": 插件名}]，按表里的顺序。
    find 出错的那一行当没装（不连累别的行）"""
    out = []
    for row in KNOWN:
        try:
            hit = list(find(tuple(row["needles"])) or [])
        except Exception:  # noqa: BLE001
            hit = []
        if hit:
            out.append(dict(row, found=str(hit[0])))
    return out


def rows():
    """面板「和别的插件」那张表：[{key, name, kind, what, off}]（不带关键字）"""
    return [{k: r[k] for k in ("key", "name", "kind", "what", "off")} for r in KNOWN]


def md():
    """README「和别的插件一起装」那张表（Markdown）：跟体检用同一份数据"""
    lines = ["| 插件 | 一起装会怎样 | 去它哪项关 |", "|---|---|---|"]
    for r in KNOWN:
        lines.append(f"| {r['name']} | {r['kind']}：{r['what']} | {r['off']} |")
    return "\n".join(lines)


# ───────── 活人感（兄弟插件）：冷场试探 / 收尾开没开 ─────────
ALIVE = "astrbot_plugin_fatfish_alive"
ALIVE_ASKS = (0, 6, 0)  # 活人感从这一版起，冷场试探 / 收尾冒话之前先问本插件的 may_speak
# 活人感的档位盖住的两项（照它 core/conf.py 的 COVER：安静 / 默认 / 话多）；档位是「自定义」或认不出 → 按它填的细项
ALIVE_PRESET = {
    "probe_prob": {"quiet": 0.0, "default": 0.3, "chatty": 0.5},
    "lines_per_hour": {"quiet": 1, "default": 4, "chatty": 6},
}
_PRESET_ALIAS = {"quiet": "quiet", "安静": "quiet", "default": "default", "默认": "default", "chatty": "chatty", "话多": "chatty",
                 "custom": "custom", "自定义": "custom"}


def _sub(cfg, group):
    try:
        v = cfg.get(group)
    except Exception:  # noqa: BLE001
        return {}
    return v if isinstance(v, dict) else {}


def _on(v, default=True):
    if v is None:
        return default
    if isinstance(v, bool):
        return v
    return str(v).strip().lower() in ("1", "true", "yes", "on", "开")


def _num(v, default):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return float(default)
    return float(default) if x != x else x


def alive_talks(cfg):
    """活人感的配置（只读）→ {"probe": 冷场试探开着, "exit": 收尾开着, "preset": 档位}；读不到（不是 dict）→ None。
    冷场试探：总开关 + 群聊节奏 + 在线一阵 + 试探概率 > 0 + 每小时上限 > 0；收尾：总开关 + 群聊节奏 + 在线一阵 + 收尾话开着 +
    概率 > 0 + 每小时上限 > 0（键名照活人感 _conf_schema.json 的 alive / rhythm 组；默认值照它的 schema）"""
    if cfg is None or not callable(getattr(cfg, "get", None)):
        return None
    a, r = _sub(cfg, "alive"), _sub(cfg, "rhythm")
    preset = _PRESET_ALIAS.get(str(a.get("preset") or "").strip().lower(), _PRESET_ALIAS.get(str(a.get("preset") or "").strip(), "custom"))

    def eff(key, default):
        table = ALIVE_PRESET.get(key) or {}
        return float(table[preset]) if preset in table else _num(r.get(key), default)

    base = _on(a.get("enabled")) and _on(r.get("enable")) and _on(r.get("rhythm_enable"))
    lines = eff("lines_per_hour", 4) > 0 and _num(r.get("lines_daily_max"), 60) > 0
    probe = base and lines and eff("probe_prob", 0.3) > 0
    exit_ = base and lines and _on(r.get("exit_line")) and _num(r.get("exit_line_prob"), 0.7) > 0
    return {"probe": bool(probe), "exit": bool(exit_), "preset": preset}


def version_tuple(v):
    """「v0.5.3」「0.6.0」「Ver 5.4.0」→ (0, 5, 3)；认不出 → ()"""
    m = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", str(v or ""))
    if not m:
        return ()
    return tuple(int(x or 0) for x in m.groups())
