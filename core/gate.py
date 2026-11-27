# -*- coding: utf-8 -*-
"""这一条（这一轮）放不放。不依赖 AstrBot。

decide：按人判（真人的消息）—— 消息入口、要叫模型之前、发送前、工具直发四处共用这一份。
改状态的那一句本身要让模型回（它知道谁让它怎样、到几点）—— 但只限群管改安静 / 静音的那几句：
群友的「别接我的话 / 可以理我了」照样过静音、安静的拦（不然静音中谁都能拿这几句让它开口，还能来回刷）。

decide_from：再按「这一轮是谁发起的」分（来源是 fishkit.event_origin 给的；差距 groupadmin-15，按复核缩过）：
  被禁言                                  所有来源都拦（发了也发不出去，叫模型白花钱）
  cron / background_task / subagent       AstrBot 自己的定时任务、后台任务回来、子代理交结果：都是有人明确要过的 ——
                                          安静、别接他时放行；静音时默认「只记不做」（放行、记一笔），
                                          mute_blocks_tasks 开了才拦（拦下的就没了，不会排队等解除：不可逆，默认关）
  proactive / plugin_wakeup               别的插件伪造的主动消息、用 run_turn 发起的：当成没人找它的普通消息 ——
                                          安静、静音都拦；说过别接他的人照样不接
  ours                                    兄弟插件自己发起的（发起前已经问过 may_speak）：只在禁言时拦
  person / replay / 认不出的              照 decide
other_group=True：模型要用 send_message_to_user 发到别的群 —— 那个群里没人找它：安静、静音都拦，「别接他」「别理他」不适用

ignored（groupadmin-C3）：群管让它别理这个人 —— 他的话（@ 它、引用它的也算）一律不交给模型（说话的人现在是群管就不算：
不对群管用）。他那边的定时 / 后台任务照 B3 的表放行，只记一笔（IGNORE_LET）；别的插件伪造成他的消息照样拦。
默认 False = 老行为。
"""

# 群管改安静 / 静音的那句（改成了、没改成都算）：放行让模型回。
# resident：「可以说话了」碰上常驻档（只撤临时层，状态没变）；hush_other / unhush_other：群管让它别理 / 又理某个群友
ADMIN_ACKS = ("quiet", "mute", "restore", "partial", "denied", "kept", "resident", "hush_other", "unhush_other")
TASK_ORIGINS = ("cron", "background_task", "subagent")
LIKE_MSG_ORIGINS = ("proactive", "plugin_wakeup")
OURS = "ours"
TASK_LET = "task_let"  # 静音中放行的定时 / 后台任务（只记不做）
TASK_BLOCK = "task"  # 静音中拦下的定时 / 后台任务（mute_blocks_tasks 开着）
IGNORE = "别理他"  # 群管让它别理的人：拦下的原因（计数也按这个记）
IGNORE_LET = "ignore_let"  # 群管让它别理的人那边的定时 / 后台任务：放行，只记一笔


def decide(banned=False, mode=None, admin=False, direct=False, hushed=False, ack_kind=None, ignored=False):
    """→ (放不放, 为什么不放)
    banned：它被 QQ 禁言着；mode：这个群现在 quiet / mute / None；admin：说话的人算不算群管；
    direct：这条 @ 了它 / 引用了它 / 用了唤醒词；hushed：说话的人说过别接他的话；ack_kind：这条刚改了什么状态；
    ignored：群管让它别理说话的这个人（@ 它也不放；说话的人是群管时不算）"""
    if banned:
        return False, "被禁言"
    if ignored and not admin:
        return False, IGNORE
    if admin and ack_kind in ADMIN_ACKS:
        return True, ""
    if mode == "mute" and not (admin and direct):
        return False, "静音"
    if mode == "quiet" and not direct:
        return False, "安静"
    if hushed and not direct:
        return False, "别接他"
    return True, ""


def decide_from(origin="person", banned=False, mode=None, admin=False, direct=False, hushed=False, ack_kind=None,
                mute_blocks_tasks=False, other_group=False, ignored=False):
    """按来源判 → (放不放, 为什么不放, 记一笔的类别)。
    类别：'' / TASK_LET（静音中放行的定时 / 后台任务，只记不做）/ TASK_BLOCK（静音中拦下的定时 / 后台任务）/
    IGNORE_LET（群管让它别理的人那边的定时 / 后台任务：放行，只记一笔）。
    参数都有默认值：origin 不给（= person）、其余照默认 → 跟 decide 一模一样"""
    o = str(origin or "person")
    if banned:
        return False, "被禁言", ""
    if other_group:
        ok, why = decide(mode=mode)
        return ok, why, ""
    if o in TASK_ORIGINS:
        if mode == "mute":
            return (False, "静音", TASK_BLOCK) if mute_blocks_tasks else (True, "", TASK_LET)
        return True, "", (IGNORE_LET if ignored else "")
    if o in LIKE_MSG_ORIGINS:
        ok, why = decide(mode=mode, hushed=hushed, ignored=ignored)
        return ok, why, ""
    if o == OURS:
        return True, "", ""
    ok, why = decide(banned=banned, mode=mode, admin=admin, direct=direct, hushed=hushed, ack_kind=ack_kind, ignored=ignored)
    return ok, why, ""
