# -*- coding: utf-8 -*-
"""跟天使之心一起装：群管真恢复了，顺手清掉天使之心在这个群的静默（groupadmin-C1）。不依赖 AstrBot，也不 import 别的模块。

天使之心（astrbot_plugin_angel_heart）自己有一套「掌嘴词」：谁的消息里含它（子串匹配，默认「闭嘴」，「不用再闭嘴了」也算，
不看身份）就把这个会话静 silence_duration 秒（默认 600）：angel_context.silenced_until[chat_id] = 到期时间（time.time() 的秒）；
静默期间这个会话的每条消息它都 stop_event（@ 它的也一样），只有「张嘴词」解得开（它自己 pop 掉那一项）。
  chat_id 就是 unified_msg_origin：「平台:GroupMessage:群号」；开了会话隔离（unique_session）时一人一个：「平台:GroupMessage:QQ号_群号」
  （AstrBot 两版 core/event_bus.py 的 UNIQUE_SESSION_ID_BUILDERS，aiocqhttp 是「发送人_群号」）。
  掌嘴词在 config_manager.for_chat(chat_id).slap_words（一串，「|」分开），时长在 .silence_duration。
  它的消息 handler 优先级是 -10，排在我们（max-2）后面：同一条消息，我们先改状态，它后处理。

这里只用 duck typing：没装、没开、它改了内部结构 → 什么都不做（返回 0 / None），不报错。
只清不设：只 pop 已有的项，绝不往 silenced_until 里写东西，不碰它的配置，也不拦它自己的掌嘴（让路不抢）。
什么时候清由 main.py 定（群管的恢复真生效了才清，配置 angel_clear_on_restore 关了就不清）；清哪几个也是 main.py 给
（restore_chats：本群共享的那个会话 + 恢复的那个人自己的隔离会话 —— 开了会话隔离时别的群友自己说掌嘴词静的是他自己那一份，不动）。
"""

import time

ANGEL = "astrbot_plugin_angel_heart"
GROUP = "GroupMessage"


def _inst(star):
    """插件实例（star_cls）；给的是 StarMetadata（有 star_cls、没有 angel_context）也认"""
    if star is None:
        return None
    if getattr(star, "angel_context", None) is None and getattr(star, "star_cls", None) is not None:
        return star.star_cls
    return star


def _silenced(star):
    """它的 silenced_until（{chat_id: 到期时间}）；拿不到、不像 dict → None"""
    try:
        d = getattr(getattr(_inst(star), "angel_context", None), "silenced_until", None)
    except Exception:  # noqa: BLE001  属性是 property 还抛错
        return None
    if d is None or not all(callable(getattr(d, a, None)) for a in ("get", "keys", "pop")):
        return None
    return d


def _num(v):
    if isinstance(v, bool):
        return None
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if x == x and x not in (float("inf"), float("-inf")) else None


def group_of(chat_id, platform_id=""):
    """chat_id 是不是（这个平台的）群会话 → 群号；不是 → ''。会话隔离的「QQ号_群号」取下划线后面那段"""
    parts = str(chat_id or "").split(":", 2)
    if len(parts) != 3 or parts[1] != GROUP:
        return ""
    if platform_id and parts[0] != str(platform_id):
        return ""
    return parts[2].rpartition("_")[2]


def chats_of(star, platform_id, gid):
    """silenced_until 里能解析到这个群的会话（不管到没到点）→ [chat_id]；拿不到 → []"""
    d, gid = _silenced(star), str(gid or "").strip()
    if d is None or not gid:
        return []
    try:
        keys = list(d.keys())
    except Exception:  # noqa: BLE001
        return []
    return [k for k in keys if group_of(k, platform_id) == gid]


def silence_secs(star, chat_id):
    """它这个会话的静默时长（秒）；读不到 → None"""
    try:
        x = _num(getattr(getattr(_inst(star), "config_manager", None).for_chat(chat_id), "silence_duration"))
    except Exception:  # noqa: BLE001
        return None
    return x if x is not None and x > 0 else None


def shared_chat(platform_id, gid):
    """这个群共享的那个会话（没开会话隔离时整个群一个）：「平台:GroupMessage:群号」"""
    return f"{platform_id}:{GROUP}:{gid}"


def restore_chats(platform_id, gid, umo=""):
    """群管恢复时清哪几个会话 → [共享的那个, 恢复的那个人自己的隔离会话（umo 是这个群的隔离会话才加）]。
    开了会话隔离时别的群友自己说掌嘴词静的是他自己那一份（他自己选的「别理我」）：不替群管去改（统一做法一.4 / 一.6）"""
    out = [shared_chat(platform_id, gid)]
    u = str(umo or "")
    if u and u not in out and group_of(u, platform_id) == str(gid or "").strip():
        out.append(u)
    return out


def clear_silence(star, platform_id, gid, *, since=None, window=5.0, now=None, chats=None):
    """清掉天使之心在这个群的静默 → 清了几个（0 = 没清：没装 / 没开 / 结构对不上 / 本来就没有）。
    chats=None：这个群的所有会话（开了会话隔离时一人一个，一起清）；chats=[chat_id…]：只清这几个（main.py 给的是
    restore_chats：共享的那个 + 恢复的那个人自己的；别的群友自己选的静默不动）。
    since=None：现在还在静的都清（群管刚恢复的那一下）。
    since=t（「过一拍」再清，t 是群管那句的时间）：只清那句之后几秒内新出现的 —— 按「到期时间 − 它的静默时长」推它是几点静的，
      落在 [t − 1, t + window] 里才清；读不到时长时，只在 t + window 之前清（晚了就不碰：免得把别人之后真心说的掌嘴也清掉）。
    到点了的不碰（它自己也不认）。只 pop、不写"""
    d = _silenced(star)
    if d is None:
        return 0
    now = time.time() if now is None else float(now)
    n = 0
    keys = chats_of(star, platform_id, gid)
    if chats is not None:
        want = {str(c) for c in chats or ()}
        keys = [k for k in keys if k in want]
    for k in keys:
        try:
            until = _num(d.get(k))
            if until is None or until <= now:
                continue
            if since is not None:
                dur = silence_secs(star, k)
                if dur is not None:
                    at = until - dur
                    if not (float(since) - 1.0 <= at <= float(since) + float(window)):
                        continue
                elif now > float(since) + float(window):
                    continue
            d.pop(k, None)
            n += 1
        except Exception:  # noqa: BLE001  一个会话没清成：接着清别的
            continue
    return n


def slap_words(star, umo):
    """它这个会话的掌嘴词 → [词]（「|」分开、去空白；[] = 它关了掌嘴）；没装 / 结构对不上 → None。
    体检用（B7）：掌嘴词不为空时提示「任何人都能触发（子串匹配），想只听群管的就把它清空」"""
    try:
        raw = getattr(getattr(_inst(star), "config_manager", None).for_chat(umo), "slap_words")
    except Exception:  # noqa: BLE001
        return None
    if raw is None:
        return []
    if isinstance(raw, str):
        items = raw.split("|")
    elif isinstance(raw, (list, tuple)):
        items = raw
    else:
        return None
    return [w for w in (str(x or "").strip() for x in items) if w]


def slap_hit(words, *texts):
    """这几段字里有没有它的掌嘴词（跟它一样按子串比）"""
    try:
        return any(w and w in str(t or "") for w in words or () for t in texts)
    except Exception:  # noqa: BLE001
        return False
