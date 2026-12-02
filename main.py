# -*- coding: utf-8 -*-
"""
鱼力max · 群管说了算（AstrBot 插件）

市场上的群管插件都是机器人去管群；这个反过来：群里的人管机器人。
  - 群主 / 管理员（QQ 身份，或者 AstrBot 管理员）@ 它或者叫它名字说「安静点 / 少说点」→ 这个群进「安静」（只回 @ 和引用它的）；
    「别说话 / 闭嘴」→「静音」（只有群主 / 管理员 @ 它才回）。时长按他说的（「一小时」「到晚上」），没说用默认，到点自己恢复；
    「可以说话了 / 恢复」提前恢复。它怎么回这一句由模型自己说（给它状态：谁、让你怎样、到几点）。
  - 群友说「别理我 / 别接我的话 / 别 @ 我」→ 只对他：他没 @ 它的话不主动接；「可以理我了」取消。
  - 它自己被 QQ 禁言（或者全员禁言、它不是管理）→ 这个群什么都不发，解禁通知一来马上恢复；
    通知漏了也对得上：开机 / NapCat 重新连上时查一遍所有群、每 10 分钟查一遍记着在禁言的群（自己的 shut_up_timestamp、全员禁言）。
  - 分高低：群主设的安静 / 静音，群管理员撤不掉、改不松（群主自己、AstrBot 管理员可以）；往严了改谁都可以，到点 / 撤了回到群主那层。
  - 认不出的说法有指令兜底：/说了算 安静|静音 [时长]、/说了算 解除（别名 /群管说了算），跟认话走同一个 _apply；
    /说了算 我：群里只回 QQ 给的身份和算不算，私聊里才写是不是 AstrBot 管理员（groupadmin-03）；群里给人看的别处（/说了算 状态、
    安静 / 常驻 / 别理 / 解除的回复、系统提示）也把「AstrBot 管理员」写成「管理员」（私聊、面板、日志照写）。
  - 群里自己的叫法：配置里的 extra_quiet_words / extra_mute_words / extra_restore_words，整句说才算（groupadmin-04）；
    AstrBot 的唤醒词叫它也算冲它说，2 个字以上的唤醒词也当它的名字（「小鱼 安静点」，groupadmin-C2）。
  - 群管冲它说了、但没当成命令（拿不准、说的是别人…）：这一轮给模型的段里写一行「这句没被当成命令、状态没变」（groupadmin-C5）；
    冲它说的这条自称群主 / 名片带「群主」、照抄本插件的「（系统提示）」：写一行 QQ 给的身份 / 是他自己打的字（groupadmin-07）。
  - 多号部署：它的 QQ 昵称、名片按「平台:机器人号」分开存；group_state / may_speak 不带平台时几个平台的同号群取最严，
    里面出了错也不往外抛（may_speak 回「先不主动说」）（groupadmin-21）。
  - 常驻档（groupadmin-06）：群主 / AstrBot 管理员发「/说了算 常驻 安静|静音」→ 这个群以后只回 @（不带到点时间），
    「/说了算 常驻 取消」才撤；「可以说话了」、/说了算 解除、面板「解除」只撤临时层（模型那边写明「只撤临时的」）。
    分高低照用；群管理员要配置「群管理员也能设常驻档」开着才能设。自然语言「以后都别说了」照旧按 max_hours 截。
  - 群管让它别理某个群友（groupadmin-C3，配置 hush_other_on，默认开）：群主 / 管理员 @ 它说「别理他」并 @ 那个人 →
    这段时间他的话（@ 它、引用它的也算）不交给模型；默认 30 分钟（hush_other_min），最长按 hush_hours。
    不对群主 / 群管理员 / AstrBot 管理员用（get_group_member_info + admins_id 查，查不到身份就不设）；谁设的谁撤，
    「可以理他了 @某人」、/说了算 可以理 <人> 撤；/说了算 别理 <人> [时长] 是兜底指令。被针对的人不收任何提示：他自己说
    「别接我的话 / 可以理我了」不贴表情、不发系统提示；/说了算 的「群管让它别理的」名单只列给群主 / 群管理员 / AstrBot 管理员看。
    指令里指人认四种写法：@ 他、引用他的消息、人#xxxx（这次运行显示过的编号）、手打 QQ 号。
  - 改了状态的回执（groupadmin-05，配置 react_on_change，默认开）：认话那一路真改了状态 → 在那条消息上贴个表情（默认 124），
    不发文字、不调模型；没改成的、指令、被禁言的群不贴。群友的「别接我的话 / 可以理我了」跟系统提示同一个判断：这一条本身不让它
    开口（静音、安静时没 @ 它）、他是群管让它别理的人 → 不贴；贴的话每人 10 分钟最多一次。
    静音中普通群友 @ 它（不会回）：另贴一个表情（react_when_muted_at，默认关；每人每段静音最多一次）。贴不上只记 debug，
    这次运行一次都没贴上时体检报警告（own.react）。
  - QQ 禁言字段兼容（groupadmin-08）：它自己的禁言认 shut_up_timestamp / shut_up_time（截止时间戳或剩余秒数），全员禁言认
    group_all_shut / shutup_all / is_whole_ban / whole_ban（都没有就不动状态）；全量对账时群列表不带就补调 get_group_info；
    手动清了禁言记录（/说了算 解除、面板）马上去 QQ 复查，还禁着就把记录恢复；raw 里没带 role 的不推断「全员禁言已解」。
  - 跟天使之心一起装（groupadmin-C1，core/angel_mute.py；配置 angel_clear_on_restore，默认开）：群管真恢复了（认出来的恢复 /
    partial、/说了算 解除、面板「解除」）→ 顺手清掉天使之心在这个群的静默：只清本群共享的那个会话和恢复的那个人自己的隔离会话
    （开了会话隔离时别的群友自己说掌嘴词静的是他自己那一份，不替群管去改；面板没有消息，只清共享那份）；恢复那句含它的掌嘴词 →
    过一拍（1.5、4 秒后）再清这几个，只清那句之后几秒内新出现的。只清不设，不改它的配置，不拦它自己的掌嘴。
  - 体检（groupadmin-10，统一做法三）：/说了算 体检（别名「自检」）、开机日志、面板 doctor 接口、/说了算 头一行的汇总共用一份
    （规则在 core/checkup.py，纯函数；让路表在 core/yields.py）。只读：不调模型、不连外网（QQ 连没连上先看连接表，看不到再问一次
    本机协议端 get_login_info，带超时）、不改任何设置。AstrBot 管理员私聊看全部；群主 / 群管理员在本群看全局项和本群的；
    别人回一句不给看；同一个群 30 秒只回一次，结果缓存 60 秒。开机（冷启动时平台、模型还没加载：那几项先算「查不了」）和
    平台加载完 20 秒后各跑一次，只把错误 / 警告写进日志（一条一行 + 一行汇总）。
  - 面板（groupadmin-11，统一做法四；页面 views/panel/index.html，纯函数在 core/panel.py）：四个接口 state / doctor / spend / action。
    群列表 = 有状态的 + QQ 群列表（get_group_list，缓存 10 分钟，只在打开面板、点「刷新群列表」时取）+ 今天拦过的，
    排序：有状态的 > 今天拦过的 > 其他；带打码的群名（前 2 个字 + …）、今天拦了几条、最近 10 条原因。AstrBot 管理员在面板里
    就能设安静 / 静音（按 AstrBot 管理员 rank 3 记，谁设的写「面板」，时长按 max_hours 截）、常驻档、解除，撤「别接我的话」「别理他」；
    每次改了都记一笔打码的「最近发生的」。默认全打码；「显示完整号码」开着（页面 5 分钟自动关）才带 full=1 给原号，
    打开那一下日志记一行（不带号码）。面板不改配置。

钩子（顺序写死在这里）：
  群消息（max-1）           认话（只认真人的话；规则先认，拿不准的配置开了才问模型）→ 改状态；QQ 禁言 / 解禁通知 → 记下来；
                            然后过入口闸门：按状态不放的 should_call_llm(True)（不 stop_event，记忆 / 统计类插件照样看得到）——
                            4.30 会把同一个会话里谁的话都并进正在跑的那一轮，只在「要叫模型之前」拦就晚了；should_call_llm 只挡默认
                            链路，4.30 上另给真人 / 伪造的消息设 agent_stop_requested（自带的主动回复、别的插件 request_llm 的那条
                            也不被并进去，照常走到「要叫模型之前」被拦）；4.30 上改状态的那句，这个会话还有一轮在跑时最多等 3 秒再往下走。
                            max-1 排在自带「主动回复」（max-2）前面：只重载本插件（WebUI 保存配置）以后也一样（MSG_PRIORITY）
  群消息（-1000）           收尾：入口闸门挡过的这一轮，替天使之心收口（它在 -10 登记「处理中」）
  要叫模型之前（2_000_000）  按状态拦（插件自己 request_llm 的那条路靠这一道；拦之前替天使之心收口）——
                            排在「认 AI」(max) 之后、「活人感」(1_000_000) 之前，活人感不用白攒；4.30 别的插件 run_turn 造的唤醒事件
                            在会话覆盖里关了本插件的群不管（_off_for_wakeup：那一道 AstrBot 还没按 disabled_plugins 过滤）
  回话请求（35）             这一轮给模型的临时段：这个群现在怎样、谁说了别接他、群管那句没当成命令、冒充（只写事实；下一轮不再喂给模型，
                            4.29.4 不进对话记录，4.30 仍会记在对话事件日志里（只有名字和打掉号码的原话）；
                            只走 TextPart(...).mark_as_temp()，拿不到就这一轮不加 —— 不退回改 system_prompt、不碰 req.contexts）
  调工具之前（0）            模型用 send_message_to_user 直接发（不经过发送前那一步）：按目标群这一刻的状态再判，不放就清空
  发送前（max-3）            被禁言的群：什么都不发（指令回复、别的插件的话也拦）；没禁言：模型生成的（含报错）按发出这一刻的状态
                            再判一次（叫模型之后群管才说「闭嘴」的那条在这里拦下）；别的插件的指令回复、关键词回复不动
  发完（10）                 记下它刚回了谁（「别接我的话」不 @ 也算冲它说的；报错那条不算）
  平台加载完                  挂 NapCat 元事件；20 秒后体检一次（几个平台连着加载只跑最后那次）
  插件装上 / 卸掉             让路表作废，下次体检重算（这两个钩子拿不到就每次体检现算）
  四处（入口、要叫模型之前、发送前、工具直发）共用一个没有副作用的判断 _why_block（core/gate.py 的 decide_from：按人 + 按来源）。
  来源（fishkit.event_origin）：被禁言一律拦；AstrBot 的定时 / 后台任务安静、别接他时放行，静音时默认只记一笔不拦
  （配置「静音时也拦定时 / 后台任务」开了才拦）；别的插件伪造的主动消息当没人找它；兄弟插件自己发起的只在禁言时拦。
  除了群消息那两个，钩子开头都先问 fishkit.hook_allows（4.29.4 WebUI 按会话关插件只挡消息 handler，钩子照样跑）。
  拦下的按天、按群、按原因记数（core/counts.py，存档的 counts 一节），/说了算 里有「今天拦下：…」。只记本来会去叫模型的那几条
  （入口闸门：@ / 引用 / 唤醒词、已经唤醒的、唤醒事件；没找它的闲聊不算），攒在内存里，最多每分钟并进存档一次。
隐私（统一做法一.2，打码用 fishkit）：日志、存档里的「最近发生的」、面板、群里和私聊的指令回复、系统提示里，
  群号写成「群#k3fa」、QQ 号写成「人#9c1e」（加盐编号；盐只存在本插件自己的数据目录，同一个群在各插件里编号不一样），名字只留第一个字，
  原话只留前 20 个字（面板 60 个字）；给模型的那段照写名字、不写号码。日志还有一层兜底：5 位以上的数字一律换成「[号]」。
  排障：配置「日志写完整群号和原话」开着时只有日志写原文，30 分钟后自动回到打码（存档、面板、回复照样打码）。
存档（统一做法一.5，fishkit JsonStore）：plugin_data/…/state.json，带 schema 版本（现在 2）；原子写、写盘放线程里；
  攒着写：改了状态一般马上写，紧跟着的改动攒到够 3 秒合成一次（AstrBot 被 SIGTERM 杀掉、WebUI 重启都不调 terminate，
  不能全攒到最后）；每天第一次写前留一份 backups/、读坏了改名 .broken 再用备份、读不了就只读（不拿空数据盖掉好存档）；
  terminate 时一定写一次。没写 schema 的老档：先留一份 before_v2 备份，再升级（「最近发生的」打码）。
花钱（统一做法一.3）：只有「规则拿不准时问一次模型」会额外调模型，默认关。开了也有每日上限（账本落盘、先占名额再调、
  失败不扣）、连续失败 5 次停 10 分钟（落盘）、最多等几秒；留空时先问 AstrBot 的决策模型，没有再问这个群的对话模型。
判断逻辑在 core/（不依赖 AstrBot，可以单独测）。
"""

import asyncio
import importlib.util
import json
import os
import re
import sys
import time
from collections import OrderedDict
from pathlib import Path

from astrbot.api import AstrBotConfig, logger
from astrbot.api.event import AstrMessageEvent, MessageChain, MessageEventResult, filter
from astrbot.api.provider import ProviderRequest
from astrbot.api.star import Context, Star, StarTools
import astrbot.api.message_components as Comp

try:  # 这一轮临时加给模型的段落（不进对话记录）；老版本没有 → 不加
    from astrbot.core.agent.message import TextPart
except Exception:  # pragma: no cover
    TextPart = None

from . import fishkit as fk
from .core import checkup as CK
from .core import panel as P
from .core import yields as YT
from .core.angel import release_angel
from .core.angel_mute import ANGEL as ANGEL_HEART, clear_silence, restore_chats, slap_hit, slap_words
from .core.conf import num, str_list, truthy
from .core.counts import LET as COUNT_LET, BlockCounts, reason_of
from .core.gate import IGNORE, IGNORE_LET, LIKE_MSG_ORIGINS, OURS, TASK_LET, TASK_ORIGINS, decide, decide_from
from .core.judge import (
    JUDGE_SYSTEM,
    decision_question,
    decision_result,
    judge_body,
    judge_kind,
    judge_span,
    judge_text,
    parse_judge,
)
from .core.notes import claim_lines, model_note, notice, one_line, private_status, res_desc, resident_line, status_lines
from .core.rules import KIND_NAME, CustomWords, Verdict, names_called, recognize
from .core.state import MODE_NAME, RANK, STRICT, UNKNOWN_BAN_SEC, GroupStore
from .core.when import clamp_span, hhmm, mmdd, parse_span, resolve_tz, span_text

PLUGIN_NAME = "astrbot_plugin_fatfish_groupadmin"
VERSION = "0.3.0"
TAG = "[群管说了算]"
AIGUARD = "astrbot_plugin_fatfish_aiguard"
WAIT_PRIORITY = 2_000_000
RECENT_SEC = 180  # 它回了某人之后这么久里，那人说「别接我的话」不 @ 也算冲它说的
HUSH_MAX_SEC = 7 * 86400
JUDGE_PER_HOUR = 10  # 每个群每小时最多问几次模型（防有人刷）
EXTRA_ACK = "fatfish_groupadmin_ack"
EXTRA_NOT_ADMIN = "fatfish_groupadmin_not_admin"
EXTRA_NOT_CMD = "fatfish_groupadmin_not_cmd"  # 群管冲它说的这句没被当成命令（值：{why, role, name, words, sure, judge}）
EXTRA_BLOCKED = "fatfish_groupadmin_blocked"  # 入口闸门挡过这一条（值是原因）：收尾 handler 看到它替天使之心收口
TAIL_PRIORITY = -1000  # 收尾 handler：比天使之心（-10，它在那儿登记「处理中」）还晚
# 消息入口：sys.maxsize - 1 —— 排在认 AI（maxsize）之后、AstrBot 自带「群聊上下文感知 / 主动回复」（maxsize - 2）之前。
# 同一级按注册先后排：冷启动时 data/plugins 先加载（star_manager.py 两版 :322-331），可只重载本插件（WebUI 保存本插件配置、
# 装 / 更新 / 手动重载）时 handler 摘掉再追加到最后（star_handler.py 稳定排序）—— 以前跟它同在 maxsize - 2，重载以后它先跑：
# 它一 yield request_llm 就当场跑 agent 阶段，我们的认话、入口闸门都还没跑，群管叫名字说「可以说话了」被等待钩子按安静拦掉。
# 同在 maxsize - 1 的只有自带的 handle_empty_mention（只管单独一个 @ / 只有唤醒前缀的消息）和活人感的入口，都不对普通消息 request_llm
MSG_PRIORITY = sys.maxsize - 1
STOP_KEY = "agent_stop_requested"  # 4.30：设了它，follow_up.py:164 不把这条并进正在跑的那一轮（_no_follow_up）
TURN_WAIT_SEC = 3.0  # 4.30：改状态的那句，这个会话还有一轮在跑时最多等几秒（等它收尾，免得被并进那一轮）
TURN_WAIT_STEP = 0.1
ORIGIN_NAME = {"cron": "定时任务", "background_task": "后台任务", "subagent": "子代理交结果", "proactive": "别的插件",
               "plugin_wakeup": "别的插件", OURS: "兄弟插件"}  # 不是真人发起的那一轮，日志和「最近拦下的」里写成这个
ROLE_NAME = {"owner": "群主", "admin": "群管理员"}
SYNC_SEC = 600  # 每 10 分钟查一遍记着在禁言的群（漏了解禁通知也能对上）
FULL_SYNC_SEC = 6 * 3600  # 每 6 小时（和开机、NapCat 重新连上时）查一遍所有群
SYNC_GROUPS_MAX = 300
RAW_MIN = 30  # 「日志写完整群号和原话」开着多久自动回到打码（分钟）
STALE = "页面过期了，刷新一下"  # 面板按钮带回来的 ref 认不出
LOG_KEY = re.compile(r"^g:[a-z]{12}$")  # 存档里「最近发生的」每条记的群：masker.key 的写法（老存档是原群号）
SCHEMA = 2  # state.json 的格式版本（v0.1.x 没写这一项 = 老档）
SAVE_TICK = 3.0  # 存档循环最多隔几秒看一次（脏了才写；写盘放线程里）
SAVE_GAP = 3.0  # 两次写盘至少隔几秒：改了状态一般马上写，紧跟着的改动攒到够 3 秒合成一次（AstrBot 被 SIGTERM 杀掉、
#                 WebUI 重启都不调 terminate，不能全攒到最后）
COUNTS_GAP = 60.0  # 今天拦下的条数攒在内存里：最多每分钟并进存档一次（不是每拦一条就标脏、重写一遍 state.json）
CACHE_MAX = 500  # 内存缓存最多记几个（名片、拦下的日志、每小时问模型的次数）：超了按时间删掉老的
JUDGE = "judge"  # 花费账本里的用途名
JUDGE_DAILY_DEFAULT = 100  # 「拿不准时问模型」每天最多几次（配置 judge_daily_max 的默认值）
JUDGE_DAILY_CHAT = 30  # 退到对话模型、上限又没改过时按这个（统一做法一.3：这一路的默认上限按更低的算）
JUDGE_DAILY_MAX = 9999
JUDGE_TIMEOUT = (3, 8, 20)  # 问一次最少 / 默认 / 最多等几秒（这一句要等它判完才轮到回复）
JUDGE_MIN_LEFT = 1.5  # 决策模型没答上来时，剩的时间不到这么多秒就不再问对话模型（当没问成）
BRK_FAILS, BRK_OFF_SEC = 5, 600  # 连续失败几次熔断、停几秒（fishkit 1.1.1 的账本还没有内置熔断）
NO_TOKENS = {"input_other": 0, "input_cached": 0, "output": 0}  # 决策模型那一路拿不到 token 数：只记次数
NICK_MAX = 50  # 它的 QQ 昵称按「平台:机器人号」分开记，最多记这么多个号
CMD, CMD_ALIAS = "说了算", "群管说了算"
CMD_NAMES = (CMD_ALIAS, CMD)  # 从 message_str 切参数时长的先比
SET_SUBS = {"安静": "quiet", "静音": "mute"}  # /说了算 安静|静音 [时长]
LIFT_SUBS = ("解除", "恢复", "解开")
LOOK_SUBS = ("状态", "看看")
WAKE_USED = "_consumed_wake_prefix"  # 4.30 唤醒阶段记下它认的那个前缀（waking_check/stage.py）；4.29.4 没有 → 自己比
API_ERR = "群管说了算出错，先不主动说"  # may_speak 出错时的原因（跟 fishkit family_may_speak 的约定一样：从轻）
RESIDENT_SUB = "常驻"  # /说了算 常驻 安静|静音 / /说了算 常驻 取消（groupadmin-06）
RESIDENT_OFF = ("取消", "解除", "撤销", "撤掉", "关闭", "关掉", "去掉")
IGNORE_SUB, UNIGNORE_SUB = "别理", "可以理"  # /说了算 别理 <人> [时长] / /说了算 可以理 <人>（groupadmin-C3）
CMD_SUBS = tuple(SET_SUBS) + (RESIDENT_SUB, UNIGNORE_SUB, IGNORE_SUB)  # 子命令跟后面的字连着写也拆得开（「安静30分钟」）
HUSH_OTHER_MIN = 30  # 群管让它别理某人：没说多久按几分钟（配置 hush_other_min 的默认值）
MAY_IGNORED = "群管让它别理他"  # may_speak(user_id=被别理的人) 的原因
SEEN_MAX = 2000  # 这次运行显示过的「人#xxxx」→ QQ 号（指令里写「人#xxxx」认得出），最多记这么多个编号
PEOPLE_MAX = 3000  # 这次运行各群说过话的人（「群|QQ」→ 名字；「人#xxxx」认人、补名字用），最多记这么多个
ROLE_TARGET = {"owner": "群主", "admin": "群管理员", "astrbot": "AstrBot 管理员"}
PUB_ROLE = {"AstrBot 管理员": "管理员"}  # 群里给人看的身份名（_View(public=True).r）：AstrBot 管理员不是 QQ 上公开的身份
# 贴表情回执（groupadmin-05）
REACT_EMOJI = 124  # 改了状态贴的表情（QQ 系统表情 124 = OK；配置 react_emoji_id）
REACT_MUTED_EMOJI = 33  # 静音中被 @ 贴的表情（33 = 嘘；配置 react_muted_emoji_id）
REACT_KINDS = ("quiet", "mute", "restore", "partial", "self_off", "self_on")  # _apply 里真改了状态的 ack（denied / kept / resident 没改）
REACT_SELF = ("self_off", "self_on")  # 群友自己的「别接我的话 / 可以理我了」：按人限频
REACT_SELF_GAP = 600  # 群友来回切那两句：每人 10 分钟最多贴一次
REACT_TIMEOUT = 5.0
REACT_FAILS, REACT_PAUSE = 3, 1800  # 同一个号连着 3 次贴不上（协议端多半不支持）：先停 30 分钟（只记 debug）
REACT_EMOJI_MAX = 10**7  # 表情编号的上限（Unicode 表情的编号也在这里面）
REACT_WHAT = {"quiet": "安静", "mute": "静音", "restore": "恢复", "partial": "撤了一层", "self_off": "别接我的话",
              "self_on": "可以理我了", "hush_other": "别理他", "unhush_other": "又理他", "muted": "静音中被 @"}  # 日志里写哪一句的回执
# QQ 禁言字段（groupadmin-08：各协议端写法不一样）
SHUT_KEYS = ("shut_up_timestamp", "shut_up_time")  # 它自己被禁言：截止时间戳，或者剩余秒数
WHOLE_KEYS = ("group_all_shut", "shutup_all", "is_whole_ban", "whole_ban")  # 全员禁言
TS_MIN, TS_MS = 10**9, 10**12  # 比 10**9 大的当截止时间戳（秒），比 10**12 大的当毫秒；其余正数当剩余秒数
WEB_RECHECK_WAIT = 5.0  # 面板「清掉禁言记录」：最多等几秒复查的结果（等不到就先回「还在查」）
# 跟天使之心一起装（groupadmin-C1）
ANGEL_LATER = (1.5, 4.0)  # 群管恢复的那句里有它的掌嘴词：过一拍（这么多秒后）再各清一次 —— 它的 handler（-10）排在我们后面
ANGEL_WINDOW = 5.0  # 「过一拍」只清那句之后这么多秒内新出现的静默
# 体检（groupadmin-10，统一做法三；规则在 core/checkup.py，让路表在 core/yields.py）
DISPLAY = "鱼力max · 群管说了算"
# 体检、README「常见问题」里的「去哪改」用 fishkit 1.3.0 的位置表（core/checkup.py 不 import fishkit：这里挂上）
CK.WHERE = lambda ref, schema=None, astrbot="": fk.where_text(ref, schema=schema, plugin=PLUGIN_NAME, name=DISPLAY, astrbot=astrbot)
ALIVE = "astrbot_plugin_fatfish_alive"
CATCHUP = "astrbot_plugin_fatfish_catchup"
CHECK_SUBS = ("体检", "自检")  # /说了算 体检（「自检」当别名）
DOC_CACHE_SEC = 60  # 体检结果缓存多久（指令、面板、/说了算 头一行共用）
DOC_GAP_SEC = 30  # 同一个群（私聊：同一个人）30 秒只回一次 /说了算 体检
DOC_REFRESH_GAP = 5  # 面板「重新检查」：至少隔几秒才真的重查
DOC_PROBE_TIMEOUT = 3.0  # 体检时问本机协议端 get_login_info 最多等几秒
DOC_BOOT_DELAY = 20.0  # 平台加载完以后等几秒再体检（等 NapCat 连上来、别的平台也加载完；几个平台连着加载只跑最后那一次）
DOC_RELOG_SEC = 600  # 开机那两次体检查出同一行：10 分钟内只记一次
DOC_GROUPS_MAX = 30  # 4.30 的会话覆盖、常驻档最多查几个群（会话覆盖每个群读一次 get_config(umo)：别太多）
DOC_PRIVATE_MAX = 20  # 私聊里（AstrBot 管理员）最多列几条
# 有 on_plugin_loaded / on_plugin_unloaded 钩子就挂上（插件装上 / 卸掉时让路表作废重算）；没有就每次体检现算
_HAS_PLUGIN_HOOKS = callable(getattr(filter, "on_plugin_loaded", None)) and callable(getattr(filter, "on_plugin_unloaded", None))
# 面板（groupadmin-11，统一做法四：state / doctor / spend / action 四个接口）
KNOWN_SEC = 600  # 群列表（各个 QQ 号的 get_group_list）缓存 10 分钟：只在打开面板（state?open=1）、点「刷新群列表」时去 QQ 取，轮询不打 QQ
KNOWN_GAP = 5.0  # 「刷新群列表」至少隔几秒才真的再取一次
KNOWN_WAIT = 4.0  # 打开面板 / 刷新时最多等几秒（群多时 get_group_list 慢：等不到先回已有的，取完了下次轮询就有）
KNOWN_TIMEOUT = 15.0
KNOWN_MAX = 2000  # 群列表最多记这么多个群（只在内存里）
PANEL_GROUPS_MAX = 300  # state 里最多列多少个群（有状态的、今天拦过的排在前面；多的只给个数）
FULL_SEC = 300  # 「显示完整号码」一次开 5 分钟（页面到点自己关；后端每开一次记一行日志，不带号码）
PANEL_BY = "面板"  # 面板里设的安静 / 静音 / 常驻档：谁设的写「面板」（按 AstrBot 管理员的身份 rank 3 记）
PANEL_ROLE = "AstrBot 管理员"
OFF_WHERE = "插件卡片上的齿轮 →「开启 鱼力max · 群管说了算」（先打开「显示高级项」）"  # fishkit.plugin_where 的写法
OFF_TEXT = "「开启 鱼力max · 群管说了算」关着：什么都不管"
OFF_PANEL = f"「开启 鱼力max · 群管说了算」关着：设了也不生效（先打开它：{OFF_WHERE}）"
WEB_OPS = ("clear", "unban", "unhush", "unignore", "unresident", "set", "resident", "reveal", "refresh_groups",
           "set_conf", "conf_ack", "hold", "unhold")
# 面板能就地改的配置（Mario 12-01：选模型、体检指着的单个开关、每日上限）：fishkit ConfEdit 按 schema 校验，
# 改完 save_config()（两版都不重载插件）；号码名单、AstrBot 自己的设置、花钱的开关（「规则拿不准时问一次模型」）照旧去配置页
CONF_PANEL = {
    "judge_provider_id": {}, "judge_daily_max": {"min": 0, "max": 9999},
    "enabled": {}, "owner_counts": {}, "admin_counts": {}, "astrbot_admin_counts": {},
    "stop_inflight_on_mute": {}, "mute_blocks_tasks": {}, "react_on_change": {}, "react_when_muted_at": {}, "notice": {},
}
HOLD_KINDS = {"quiet": "安静", "mute": "静音"}  # 「这一阵」：所有群（*）的安静 / 静音存在 fishkit Holds 里
ALL_NAME = "面板（所有群）"  # 「所有群」那一层：谁设的写这个（按 AstrBot 管理员 rank 3 算）
PEOPLE_PANEL = 30  # 面板「这一阵」「别理谁」下拉最多列几个人（这次运行在群里说过话的）
HOLD_HOURS = (1, 2, 4, 8, 24)  # 「这一阵」的时长档（再加上「没说多久时」的默认时长、到明早 8 点；超过「最长几小时」的不列）
RESIDENT_MODES = ("quiet", "mute", "off")


def _shut_until(md, now=None):
    """get_group_member_info 的结果 → 它自己被禁言到几点（Unix 秒；0 = 没被禁言；None = 没这个字段 / 看不懂：不动状态）。
    依次读 shut_up_timestamp、shut_up_time（NapCat 给截止时间戳，有的协议端给剩余秒数）：比 10**9 大的当截止时间戳
    （比 10**12 大的当毫秒），其余正数当剩余秒数（换成 now + 秒），0 和负数 = 没被禁言。字段在、值是空的 / 看不懂 → 看下一个"""
    if not hasattr(md, "get"):
        return None
    now = time.time() if now is None else float(now)
    for k in SHUT_KEYS:
        try:
            if k not in md:
                continue
            v = md.get(k)
            if v is None or isinstance(v, bool):
                continue
            x = float(str(v).strip()) if isinstance(v, str) else float(v)
        except (TypeError, ValueError):
            continue
        if x != x or x in (float("inf"), float("-inf")):
            continue
        if x <= 0:
            return 0.0
        if x > TS_MS:
            return x / 1000.0
        if x > TS_MIN:
            return x
        return now + x
    return None


def _whole_shut(ginfo):
    """get_group_info / get_group_list 的一条 → 这个群在不在全员禁言（True / False；None = 这几个字段都没有、看不懂：不动状态）。
    依次读 group_all_shut、shutup_all、is_whole_ban、whole_ban：-1 或别的非 0 算开着（NapCat 给的就是 -1），0 算没开；
    true / false 这种写法也认"""
    if not hasattr(ginfo, "get"):
        return None
    for k in WHOLE_KEYS:
        try:
            if k not in ginfo:
                continue
            v = ginfo.get(k)
        except Exception:  # noqa: BLE001
            continue
        if isinstance(v, bool):
            return v
        if v is None:
            continue
        s = str(v).strip().lower()
        if s in ("true", "yes", "on"):
            return True
        if s in ("false", "no", "off"):
            return False
        try:
            x = float(s)
        except ValueError:
            continue
        if x != x:
            continue
        return x != 0
    return None


class _View:
    """群、人、原话写成什么样。
    raw=False：打码 —— 日志（默认）、存档里「最近发生的」、面板、群里和私聊的回复、系统提示都用它；
    raw=True：原文 —— 只给日志用（配置「日志写完整群号和原话」开着、30 分钟内）。
    也是 core/notes.py 的 show 参数要的东西（.g(群) / .n(名字) / .u(QQ) / .r(身份名)）。
    seen：给了一个 OrderedDict → 打码写出去的「人#xxxx」记下是谁（指令里写「人#xxxx」时认得出：这次运行显示过的编号）。
    public=True：群里给人看的（/说了算 状态、/说了算 安静|常驻|别理|解除 的回复、系统提示）—— 身份名「AstrBot 管理员」写成「管理员」
    （那不是 QQ 上公开的身份：B4 定了群里不说，/说了算 我 也不提）；私聊、面板、日志照写原身份"""

    def __init__(self, masker, raw=False, seen=None, public=False):
        self.m, self.raw, self.seen, self.public = masker, bool(raw), seen, bool(public)

    def r(self, role):
        """身份名 → 群里给人看的写法（public 时「AstrBot 管理员」→「管理员」）；别的照写"""
        s = str(role or "")
        return PUB_ROLE.get(s, s) if self.public else s

    def g(self, gk):
        """群（「平台:群号」或者群号）→「群#k3fa」（只用群号算，跟 fishkit 的 where / umo 对得上）；原文「群 7001」"""
        gid = str(gk or "").split(":", 1)[-1]
        return f"群 {gid}" if self.raw else self.m.gid(gid, remember=False)

    def n(self, name):
        """名字 →「阿*」；原文「阿木」；取不到名字 →「某人」（不退回 QQ 号）。
        面板里设的那几层，「谁设的」记的是「面板」（PANEL_BY，不是人名）：照写，不打成「面*」"""
        s = one_line(name, 24)
        if not s:
            return "某人"
        if s in (PANEL_BY, ALL_NAME):  # 「面板」「面板（所有群）」不是人名：照写
            return s
        return s if self.raw else fk.mask_name(s)

    def u(self, uid):
        """QQ 号 →「人#9c1e」；原文照写"""
        if self.raw:
            return str(uid or "") or "?"
        s = self.m.uid(uid, remember=False)
        if self.seen is not None:
            remember_code(self.seen, s, uid)
        return s

    def who(self, name, uid):
        """「「阿*」(人#9c1e)」"""
        return f"「{self.n(name)}」({self.u(uid)})"

    def t(self, text, at=()):
        """原话预览：打码时 20 个字（5 位以上的数字先打掉再截；@ 别人的那几段名字只留第一个字，at = 被 @ 的人的名字）；原文 30 个字"""
        return one_line(text, 30) if self.raw else fk.clip(mask_ats(text, at), 20)


def _till_text(m, now, tz):
    """拦下的日志里写的「到 14:30」；常驻档 →「常驻，不会自己到点」"""
    m = m or {}
    if m.get("resident"):
        return "常驻，不会自己到点"
    return "到 " + (hhmm(m["until"], now, tz) if m.get("until") else "")


def _role_name(w, role):
    """身份名按 w 的写法（群里给人看的 _View(public=True)：「AstrBot 管理员」→「管理员」；日志、私聊、面板照写）"""
    fn = getattr(w, "r", None)
    return fn(role) if callable(fn) else str(role or "")


def _by_layer(w, m):
    """日志 / 回复里写一层：「群主「阿*」设的「安静」」；常驻档 →「群主「阿*」设的常驻「安静」」"""
    m = m or {}
    return (f"{_role_name(w, m.get('role'))}「{w.n(m.get('name'))}」设的{'常驻' if m.get('resident') else ''}"
            f"「{MODE_NAME.get(m.get('mode'), '安静')}」")


def remember_code(seen, code, uid, cap=SEEN_MAX):
    """记下「人#xxxx」是谁（只在内存里，有上限；4 位编号几千人里会撞几对：一个编号最多记 4 个号，认的时候撞了就不认）"""
    u = fk.norm_id(uid)
    if not u or not str(code or "").startswith("人#"):
        return
    try:
        lst = seen.get(code) or []
        if u not in lst:
            lst = (lst + [u])[-4:]
        seen[code] = lst
        seen.move_to_end(code)
        while len(seen) > cap:
            seen.popitem(last=False)
    except Exception:  # noqa: BLE001  记不下就算了（只影响指令里写「人#xxxx」认不认得出）
        pass


_AT_ANY = re.compile(r"@([^\s@()（）*]{1,24})([(（]\d{5,12}[)）])")  # message_str 里不知道名字的 @ 段「@老王(30003)」
_AT_STOP = r"\s@()（）,，。.!！?？:：;；~～、"  # 名字到这儿为止（后面是空白、标点或者完了）
# 别的「@老王」；名字里不算「*」、后面紧跟「*」的也不算 —— 打过的「@老*」不会再打成「@**」
_AT_WORD = re.compile(r"@([^*" + _AT_STOP + r"]{1,24})(?=[" + _AT_STOP + r"]|$)")


def mask_ats(text, names=()):
    """原话预览里 @ 别人的那几段（我们拼的「@老王」、AstrBot 拼的「@老王(30003)」）：名字只留第一个字 ——
    「别理他 @某人」这种话里被 @ 的人的名字不进日志、面板（号码由 clip / scrub_digits 打掉）。
    names：知道的名字（带空格的名字也打得到）；打过的「@老*」不会再打一遍"""
    s = str(text or "")
    try:
        for n in sorted({str(x or "").strip() for x in names or ()} - {"", "某人"}, key=len, reverse=True):
            s = s.replace("@" + n, "@" + fk.mask_name(n))
        s = _AT_ANY.sub(lambda m: "@" + fk.mask_name(m.group(1)) + m.group(2), s)
        return _AT_WORD.sub(lambda m: m.group(0) if m.group(1) == "某人" else "@" + fk.mask_name(m.group(1)), s)
    except Exception:  # noqa: BLE001  打不了就整段不给（宁可少写）
        return "…"


_CODE = re.compile(r"人#([a-z2-7]{4})(?![a-z0-9])")  # 指令里写的「人#9c1e」
_QQ = re.compile(r"(?<![\d#a-zA-Z])(\d{5,12})(?!\d)")  # 指令里手打的 QQ 号（@ 段在 message_str 里也是「@名字(号)」）
_AT_TEXT = re.compile(r"@[^\s@()（）]{0,40}[(（]\d{5,12}[)）]")  # message_str 里 @ 段的写法「@老王(30003)」


_OLD_QUOTE = re.compile(r"(按)?「([^「」\n]{1,40})」")
_OLD_UID = re.compile(r"\((\d{5,})\)")
_KEEP_WORDS = frozenset(list(MODE_NAME.values()) + ["别接我的话", "某人"])
_MASKED = re.compile(r"^(?:.\*|\*|\?|[人群号]#[a-z2-7?]{1,4})$")  # 已经打过码的（「阿*」「人#9c1e」）：再打一遍不变


def clean_old_log(entries, masker):
    """老存档（v0.1.2 及以前）里「最近发生的」写着原群号、QQ 号、名字：读进来以后打一遍码 → 打了几条。
    「群 7001」→「群#k3fa」（按这条记着的群算），「阿木」→「阿*」，(10001) → (人#9c1e)，剩下 5 位以上的数字 →「[号]」；
    「安静」「静音」「别接我的话」、按「半小时」这种不是名字的照留。
    幂等：打过的那条「g」换成了编号（g: + 12 个字母），下次读进来不再动；打码本身再打一遍也不变"""
    n = 0
    for e in entries:
        if not isinstance(e, dict):
            continue
        g = str(e.get("g") or "")
        if LOG_KEY.match(g):
            continue
        gid = g.split(":", 1)[-1]
        text = str(e.get("text") or "")
        if gid:
            text = re.sub("群 " + re.escape(gid) + r"(?!\d)", masker.gid(gid, remember=False), text)

        def word(m):
            w = m.group(2)
            if m.group(1) or w in _KEEP_WORDS or _MASKED.match(w):
                return m.group(0)
            return "「" + (masker.uid(w, remember=False) if w.isdigit() else fk.mask_name(w)) + "」"

        text = _OLD_QUOTE.sub(word, text)
        text = _OLD_UID.sub(lambda m: f"({masker.uid(m.group(1), remember=False)})", text)
        e["text"] = fk.scrub_digits(text)[:200]
        e["g"] = masker.key("g", gid)
        n += 1
    return n


def migrate_state(data, masker, backup=None):
    """存档升级到 SCHEMA → 做了哪几步（[] = 不用升级，或者是空的新存档：只记上 schema）。
    没写 schema 的是 v0.1.x 的老档：先 backup()（迁移前那份留在 backups/），再把「最近发生的」里的原群号、QQ 号、名字
    打码（clean_old_log，幂等）。群、别接他的人、禁言这些功能要用的状态格式没变，原样留着（e2e 照旧读得到 hush 里的「群|QQ」）。
    schema 比 SCHEMA 还新（以后的版本写的、又装回这一版）→ 不动，照认得的读"""
    if not isinstance(data, dict):
        return []
    try:
        ver = int(data.get("schema") or 0)
    except (TypeError, ValueError):
        ver = 0
    if ver >= SCHEMA:
        return []
    old = any(k in data for k in ("groups", "hush", "log"))
    steps = []
    if old and backup is not None:
        try:
            kept = backup()
        except Exception:  # noqa: BLE001  备份不成也照样升级（JsonStore 每天第一次写之前还会再留一份）
            kept = ""
        steps.append("迁移前那份留在 backups/ 里" if kept else "迁移前那份没备份成")
    if old:
        log = data.get("log")
        n = clean_old_log(log, masker) if isinstance(log, list) else 0
        steps.append(f"「最近发生的」{n} 条打了码" if n else "「最近发生的」不用改")
    data["schema"] = SCHEMA
    return steps


def _trim(d, cap, age):
    """内存缓存的上限：超过 cap 条就按 age(值) 从老到新删到 cap 的八成 → 删了几条"""
    if len(d) <= cap:
        return 0
    drop = sorted(d, key=lambda k: age(d[k]))[: len(d) - int(cap * 0.8)]
    for k in drop:
        d.pop(k, None)
    return len(drop)


class _LedgerTap:
    """包一层花费账本，看这一次调用 fishkit 有没有真占上名额、有没有自己退过 —— fishkit 1.1.1 的账本失败也扣名额，
    「失败不扣」要插件自己退（统一做法一.3）。count_only=True：决策模型那一路拿不到 token 数，记账时只记次数、不按字数估"""

    def __init__(self, ledger, count_only=False):
        self._l, self.count_only = ledger, bool(count_only)
        self.reserved = self.refunded = 0

    def reserve(self, feature, **kw):
        ok, why = self._l.reserve(feature, **kw)
        if ok:
            self.reserved += 1
        return ok, why

    def refund(self, feature, **kw):
        self.refunded += 1
        return self._l.refund(feature, **kw)

    def record(self, feature, **kw):
        if self.count_only:
            kw = {k: v for k, v in kw.items() if k in ("model", "ok", "reserved", "scope", "now")}
            kw["usage"] = dict(NO_TOKENS)
        return self._l.record(feature, **kw)

    def stuck(self):
        """真占上了名额、fishkit 又没退 → True（这次没问成时要替它退一次）"""
        return self.reserved > self.refunded


class _Breaker:
    """熔断：同一路连续失败 fails 次就停 off 秒；成功一次清零（fishkit 1.1.1 的账本还没有内置熔断，先在这里包一层）。
    状态是 fk.Expiring（Unix 秒），存进存档的 data["brk"]，重启不丢。停完以后再失败一次就接着停（不用再攒 5 次），
    成功一次才算好了。写的时候一律显式传 now（单测是拨 time.time 来走时间的）"""

    def __init__(self, data=None, now=None, fails=BRK_FAILS, off=BRK_OFF_SEC):
        self.e = fk.Expiring(data if isinstance(data, dict) else None, now=now)
        self.fails, self.off = int(fails), float(off)

    def open_until(self, route, now):
        """还在停着 → 停到几点（Unix 秒）；没停 → 0"""
        k = f"{route}:open"
        return self.e.until(k) if self.e.get(k, None, now=now) else 0.0

    def fails_of(self, route, now=None):
        try:
            return int(self.e.get(f"{route}:n", 0, now=now) or 0)
        except (TypeError, ValueError):
            return 0

    def fail(self, route, now):
        """记一次失败 → 这一次是不是刚停下来"""
        n = self.fails_of(route, now) + 1
        self.e.put(f"{route}:n", n, now=now)  # 不过期：成功一次才清零
        if n >= self.fails:
            self.e.put(f"{route}:open", True, until=float(now) + self.off, now=now)
            return True
        return False

    def ok(self, route):
        """成功一次：清零 → 原来是不是停过（失败到了 fails 次）"""
        was = self.fails_of(route) >= self.fails
        self.e.drop(f"{route}:n")
        self.e.drop(f"{route}:open")
        return was

    def dump(self):
        return self.e.dump()


class _NoStore:
    """fk.JsonStore 自己都建不起来（不该发生）时的替身：只在内存里，不写盘；health() 说一声"""

    readonly, loaded_from, dirty = True, "unreadable", False

    def __init__(self, why=""):
        self.data, self._why = {}, str(why)

    def mark(self):
        pass

    def save(self, force=False, now=None):
        return False

    async def save_async(self, force=False, now=None):
        return False

    def backup_now(self, tag=""):
        return ""

    def health(self):
        return f"存档打不开（{self._why}），这次运行不写盘"


class FatfishGroupAdmin(Star):
    """群里的人管机器人：/说了算 看这个群现在的状态；群主 / 管理员 /说了算 解除"""

    def __init__(self, context: Context, config: AstrBotConfig = None):
        super().__init__(context)
        self.config = config if config is not None else {}
        try:
            self.data_dir = Path(StarTools.get_data_dir(PLUGIN_NAME))
        except Exception:
            self.data_dir = Path(os.getcwd()) / "data" / "plugin_data" / PLUGIN_NAME
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.state_file = self.data_dir / "state.json"
        # 打码：盐只存本插件自己的数据目录（插件市场规则：只写 data/plugin_data/<插件名>/；同一个群在各插件里编号不一样）；
        # 老版本放在 plugin_data/fatfish_common 的那份不读、不删、不迁移
        self.masker = self._make_masker()
        self._seen_u = OrderedDict()  # 这次运行打码显示过的「人#xxxx」→ [QQ 号]（指令里写「人#xxxx」认得出；只在内存里）
        self._people = OrderedDict()  # 「群|QQ」→ 名字：这次运行各群说过话的人（指令里写「人#xxxx」认人、补名字；只在内存里）
        self._mv = _View(self.masker, seen=self._seen_u)  # 打码的写法
        self._pv = _View(self.masker, seen=self._seen_u, public=True)  # 群里给人看的：打码 +「AstrBot 管理员」写成「管理员」
        self._roles = fk.RoleCache(ttl=60.0, cap=CACHE_MAX)  # 查被「别理」的人在群里的身份（群主 / 管理员不能被别理）
        # 排障：「日志写完整群号和原话」开着 30 分钟以后自动当它关了（配置先关再开、重启插件重新计时）
        self._raw = fk.TimedSwitch(lambda: truthy(self.config.get("log_raw"), False), minutes=RAW_MIN)
        self._raw_was = False
        self._clock = fk.Clock(self.context)  # 跟 AstrBot 配置的时区分天（账本的「今天」、备份文件名）
        # 存档：fk.JsonStore（老档先留一份再升级到 schema 2）；GroupStore 还是内存里的模型，改了就并进 self._js.data
        self._js = self._open_store()
        # 「这一阵」（v0.3.0）：面板设的「所有群安静 / 静音 N 小时」存在 state.json 的 holds 一节（fishkit Holds：到点懒失效，重启照算），
        # GroupStore 按「所有群」那一层认它（跟单个群的取更严的）；见过的群存在 seen_groups 一节（选群下拉，重启不空）
        self.holds = fk.Holds(self._js, kinds=HOLD_KINDS, clock=self._clock, on_change=self._hold_log, min_h=1 / 60, max_h=720)
        self.seen = fk.SeenGroups(self._js, self.masker, kind="k", show=self._mv.g, lazy=True)  # 跟着下一次写盘写（不为它单独标脏）
        self._conf = None  # fk.ConfEdit（面板改配置）：要 _schema()，用的时候再建
        self.store = GroupStore(self._js.data, all_layer=self._all_layer)
        self._js.data.update(self.store.dump())  # 群、别接他的人那两个 dict 跟存档共用一份
        # 花费账本（用途 judge）：按天记次数和 token，存在同一个 state.json 的 ledger 一节里
        self.ledger = fk.CostLedger(self._js, section="ledger", clock=self._clock)
        self._brk = _Breaker(self._js.data.get("brk"), time.time())  # 问模型连续失败的熔断（落盘）
        # 今天拦下了几条（按群、按原因，带最近 10 条）：存在 state.json 的 counts 一节，按 AstrBot 的时区跨天清零。
        # 攒在内存里，最多每 COUNTS_GAP 秒并进存档一次（_sync_counts；别的要写盘时顺带并，terminate 一定写）
        self._counts = BlockCounts(self._js.data.get("counts"))
        self._counts_at = -1e9  # 上次把计数并进存档的时间（time.monotonic）
        self._stream_day = {}  # 群（masker.key）-> 哪天见过流式输出的一轮（每群每天在日志里说一次；体检用）
        self._said_day = {}  # 一天只说一次的日志 → 哪天说过（到上限、退到对话模型、熔断）
        self._recent = {}  # (群, QQ) -> 它上次回他的时间
        self._cards = {}  # 「群|机器人号」-> (查的时间, 它在这个群的名片, 它在这个群的身份)；最多 CACHE_MAX 个
        self._nick = {}  # 「平台:机器人号」-> [它的 QQ 昵称, 查的时间]（多号部署不串；最多 NICK_MAX 个号）
        self._cw = (None, None)  # (配置里那三个列表, CustomWords / None)：配置改了才重算
        self._cw_report = {"skipped": [], "conflicts": []}  # 自定义说法跳过的、跟内置说法方向相反的（体检用）
        self._judged = {}  # (群, QQ, 原话) -> 时间：同一句 10 分钟内不再问
        self._judge_rate = {}  # 群 -> [问模型的时间]；最多 CACHE_MAX 个群
        self._said = {}  # (群, 为什么) -> 上次记日志的时间（拦下的日志别刷屏）；最多 CACHE_MAX 条
        self._react_at = {}  # 贴表情的限频：「self|群|人」→ 上次贴的时间；「muted|群|人|那段静音」→ 贴过（最多 CACHE_MAX 条）
        self._react_fail = {}  # 「平台:机器人号」→ [连着贴不上几次, 停到几点]（协议端不支持就别一直调）
        self._react_stat = {"ok": 0, "fail": 0, "last_err": ""}  # 这次运行贴上 / 没贴上几次（体检用）
        self._web_wait = None  # 面板「清掉禁言记录」刚叫人去 QQ 复查的那个任务（web_action 等它一会儿再回）
        self._tasks = set()
        self._loop_task = None
        self._sync_task = None
        self._save_task = None  # 存档循环
        self._wake = None  # asyncio.Event：改了状态叫醒存档循环（_ensure_loop 里跟着存档循环一起建）
        self._wrote = -1e9  # 上次写盘的时间（time.monotonic）：两次至少隔 SAVE_GAP 秒
        self._inflight = None  # 线程里正在写的那一次（terminate 先等它写完，免得它晚到、拿旧数据盖掉最后那次）
        self._full_sync_at = 0.0  # 上次查所有群的时间
        self._full_sync_busy = False
        self._subs = {}  # id(CQHttp) -> (CQHttp, 处理函数)：收 NapCat「重新连上了」
        self._closed = False
        self._tz_cache = (None, None)
        # 体检（groupadmin-10）：只读，不调模型、不连外网、不改设置
        self._doc = None  # (算的时间, 结果, 查没查过 QQ 连没连上)：缓存 DOC_CACHE_SEC 秒
        self._doc_said = {}  # /说了算 体检 的限频：("doc", 群) / ("deny", 群, 人) → 上次回的时间（最多 CACHE_MAX 条）
        self._doc_logged = {}  # 开机体检记过的问题行 → 时间（两次开机体检查出一样的不重复记）
        self._probe = {}  # 平台 id → {"ok", "n", "at"}：体检时看的 QQ 连没连上
        self._sess = None  # 体检的「按会话关了本插件 / AI」：异步体检（_doctor）查的那份；没查过 = None（同步那一路现读 4.30 的）
        self._yields = None  # 让路表（core/yields.detect）的结果；插件装上 / 卸掉时作废
        self._schema_cache = None
        self._boot_task = None  # 开机那一次体检
        self._boot_later = None  # 平台加载完以后那一次（几个平台连着加载：只跑最后排上的那次）
        self._web_ok, self._web_why = False, ""  # 面板接口注册上没有（体检「面板不可用」那一条）
        # 面板（groupadmin-11）：群列表缓存（只在内存里）、「显示完整号码」这一回开到几点、AstrBot 版本（读一次）
        self._known = {"at": 0.0, "groups": {}, "why": "", "task": None, "asked": 0}
        self._full_until = 0.0
        self._astr_ver = ""
        self._register_web()

    async def initialize(self):
        try:  # 日志兜底：本插件的 logger 上 5 位以上的数字一律换成「[号]」（排障开关开着时不换）
            fk.install_log_scrubber(PLUGIN_NAME, logger=self._own_logger(), show_raw=self._raw)
        except Exception:  # noqa: BLE001  单测的假 logger（什么属性都是函数）、拿不到 logger：不装，逐处打码照样在
            pass
        self._ensure_loop()
        try:
            self._subscribe()  # 热重载时平台已经在了；开机时平台还没建好，等 on_platform_loaded
        except Exception as e:
            self._warn(f"挂 NapCat 元事件出错：{e!r}")
        logger.info(
            f"{TAG} v{VERSION} 已启用{'' if self._on() else '（「开启 鱼力max · 群管说了算」关着：什么都不做）'}："
            f"默认安静 {int(self._c('quiet_default_min', 30, 1, 1440))} 分钟 · "
            f"群友「别接我的话」{self._c('hush_hours', 24, 0.1, 168):g} 小时 · 认谁：{self._allowed_text()}"
        )
        self._raw_now()  # 开机时排障开关就开着：记一行「开始写原文」
        h = self._store_health()
        if h:
            self._log(f"存档：{h}", level="warning")
        try:  # 常驻档忘了关就会一直安静：开机时说一声有哪几个群开着（groupadmin-06）
            res = [gk for gk in list(self.store.groups) if self.store.resident(gk) is not None]
            if res:
                self._log(lambda w: f"有 {len(res)} 个群开着常驻档（不会自己到点；在那个群发 /{CMD} 常驻 取消 撤）："
                          + "、".join(w.g(g) for g in res[:5]) + (" 等" if len(res) > 5 else ""))
        except Exception:  # noqa: BLE001
            pass
        try:  # 体检（groupadmin-10）：开机跑一次，只把问题行写进日志。冷启动时平台、模型还没加载（插件先于它们加载）：
            # 那几样查不到的先算「查不了」，on_platform_loaded 之后再跑一次；热重载时平台都在，照常查。放后台跑，不拖慢加载
            self._boot_task = self._spawn(self._boot_doctor("开机", booting=not self._all_platforms()))
        except Exception as e:  # noqa: BLE001
            self._warn(f"排体检出错（不影响使用）：{e!r}")

    async def terminate(self):
        self._closed = True
        for bot, h in list(self._subs.values()):
            try:
                bot.unsubscribe("meta_event", h)
            except Exception:
                pass
        self._subs.clear()
        for t in list(self._tasks):
            t.cancel()
        for t in (self._loop_task, self._sync_task, self._save_task):
            if t:
                t.cancel()
        await self._wait_write()
        self._save(force=True)  # 一定写一次（攒着没写的那几秒）
        try:  # 热重载会新建实例：不摘会越装越多
            fk.remove_log_scrubber(PLUGIN_NAME, logger=self._own_logger())
        except Exception:  # noqa: BLE001  假 logger 的 filters 不是列表（fishkit 1.1.1 没容错）
            pass

    # ───────── 打码 / 日志 ─────────
    def _make_masker(self):
        try:
            return fk.Masker.from_dir(self.data_dir)
        except Exception:  # noqa: BLE001  盐文件读写不了：只在内存里（重启后编号会变，不影响功能）
            return fk.Masker()

    def _own_logger(self):
        """本插件专属的 logger（Star.logger，两版 core/star/base.py）；拿到的是全局「astrbot」logger（插件名没解析出来）
        就不用它 —— 兜底只装在本插件的 logger 上，不碰别的插件的日志（fishkit 改按插件名找）"""
        lg = getattr(self, "logger", None)
        try:
            if lg is not None and str(getattr(lg, "name", "") or "") == "astrbot":
                return None
        except Exception:  # noqa: BLE001
            return None
        return lg

    def _raw_now(self):
        """「日志写完整群号和原话」现在算不算开着（开了 30 分钟自动当它关了）；开 / 关的那一下记一行"""
        try:
            on = bool(self._raw())
        except Exception:  # noqa: BLE001  开关自己出错 → 照常打码
            on = False
        if on != self._raw_was:
            self._raw_was = on
            try:
                logger.info(
                    f"{TAG} 日志开始写完整群号、QQ 号、名字和原话（排障；存档、面板、回复照样打码），{RAW_MIN} 分钟后自动回到打码"
                    if on
                    else f"{TAG} 日志回到打码（群#xxxx / 人#xxxx，名字只留第一个字）"
                )
            except Exception:  # noqa: BLE001
                pass
        return on

    def _log(self, line, level="info", up=1):
        """写一行本插件的日志。line：w → 一行字（w.g 群 / w.n 名字 / w.who 人 / w.t 原话），排障开关开着时 w 写原文；
        直接给字的：5 位以上的数字照样打掉。up：日志里记的行号往上数几层（记调用的那一行，不记这里）"""
        raw = self._raw_now()
        w = _View(self.masker, raw=True) if raw else self._mv
        try:
            text = line(w) if callable(line) else str(line)
        except Exception as e:  # noqa: BLE001  拼这一行出错不能连累正事
            text = f"（这一行日志没拼成：{type(e).__name__}）"
        if not raw:
            text = fk.scrub_digits(text)
        try:
            fn = getattr(logger, level)
            try:
                fn(f"{TAG} {text}", stacklevel=up + 1)
            except TypeError:  # 不认 stacklevel 的 logger：照写，只是不记调用的那一行
                fn(f"{TAG} {text}")
        except Exception:  # noqa: BLE001
            pass

    def _warn(self, text):
        """出错的那几行：异常里可能带着号码（OneBot 的报错、路径）→ 先打码再截；排障开关开着时原样"""
        self._log(lambda w: str(text)[:200] if w.raw else fk.clip(text, 200), level="warning", up=2)

    def _emit(self, line, gk="", now=None):
        """记一笔「最近发生的」（存档、面板直接显示：一律打码）+ 同一行写日志（排障开关开着时写原文）"""
        try:
            masked = fk.scrub_digits(line(self._mv))
        except Exception as e:  # noqa: BLE001
            masked = f"（这一条没拼成：{type(e).__name__}）"
        self.store.note(masked, self._log_key(gk), now)
        self._log(line if self._raw_now() else masked, up=2)

    def _all_layer(self, now):
        """「所有群」那一层（面板「这一阵」设的，fk.Holds 里的 quiet|* / mute|*）→ GroupStore 认的层（静音比安静严，先看静音）；
        按面板的身份记（AstrBot 管理员 rank 3）：群主、群管理员在群里改不松、撤不掉"""
        for kind in ("mute", "quiet"):
            h = self.holds.active(kind, now=now)
            if h:
                return {"mode": kind, "until": float(h["until"]), "rank": RANK[PANEL_ROLE], "by": PANEL_BY, "name": ALL_NAME,
                        "role": PANEL_ROLE, "said": "", "t": float(h.get("at") or now)}
        return None

    def _hold_log(self, event, h):
        """「这一阵」设 / 撤 / 到点恢复：记一笔「最近发生的」+ 一行日志（只有「所有群」和显示编号，没有原号）"""
        what = MODE_NAME.get(str(h.get("kind") or ""), h.get("what") or "")
        till = h.get("until_text") or ""
        if event == "add":
            text = f"所有群：面板设了「{what}」，到 {till} 自己恢复（面板「这一阵」里能撤销）"
        elif event == "undo":
            text = f"所有群：面板撤销了「{what}」（原来到 {till}）"
        else:
            text = f"所有群：面板设的「{what}」到点了，恢复（原来到 {till}）"
        try:
            self._emit(lambda w: text, "", time.time())
            self._save()
        except Exception as e:  # noqa: BLE001  记日志出错不影响设 / 撤
            self._warn(f"「这一阵」记日志出错：{e!r}")

    def _confedit(self):
        """面板改本插件配置（fk.ConfEdit：只认 CONF_PANEL 里的键，按 schema 校验，save_config 不重载插件，记下面板改过的）"""
        if self._conf is None:
            self._conf = fk.ConfEdit(self.config, self._schema(), CONF_PANEL, store=self._js, context=self.context,
                                     on_change=self._conf_log)
        return self._conf

    def _conf_log(self, r):
        """面板改了配置：记一笔「最近发生的」+ 日志（审计），体检缓存作废（下次读就是新的）"""
        self._doc = None
        lab, a, b = r.get("label"), r.get("old_text"), r.get("new_text")
        self._emit(lambda w: f"面板里改了配置「{lab}」：{a} → {b}（save_config，不用重载插件）", "", time.time())
        self._save()

    def _log_key(self, gk):
        """「最近发生的」每条记的是哪个群：存编号（masker.key，12 个字母），不存原群号"""
        return self.masker.key("g", str(gk or "").split(":", 1)[-1])

    # ───────── 配置 / 存档 ─────────
    def _on(self):
        return truthy(self.config.get("enabled"), True)

    def _c(self, key, default, lo=None, hi=None):
        return num(self.config.get(key, default), default, lo, hi)

    def _hush_other_on(self):
        """「群管让它别理某人」开着没有（默认开：只影响它回不回这个人、到点自己恢复、谁设的谁撤）"""
        return truthy(self.config.get("hush_other_on"), True)

    def _hush_other_sec(self):
        """群管让它别理某人：没说多久按几秒（配置 hush_other_min，1～10080 分钟；最长另按 hush_hours 截）"""
        return self._c("hush_other_min", HUSH_OTHER_MIN, 1, 10080) * 60

    def _resident_admin_ok(self):
        """群管理员也能设常驻档（默认关：只有群主和 AstrBot 管理员能设）"""
        return truthy(self.config.get("resident_admin_ok"), False)

    def _allowed(self):
        out = []
        if truthy(self.config.get("owner_counts"), True):
            out.append("owner")
        if truthy(self.config.get("admin_counts"), True):
            out.append("admin")
        if truthy(self.config.get("astrbot_admin_counts"), True):
            out.append("astrbot")
        return out

    def _allowed_text(self):
        names = {"owner": "群主", "admin": "群管理员", "astrbot": "AstrBot 管理员"}
        return "、".join(names[x] for x in self._allowed()) or "没人（配置里「群主说了算」「群管理员说了算」「AstrBot 管理员说了算」都关了）"

    def _custom(self):
        """群里自己的叫法（extra_quiet_words / extra_mute_words / extra_restore_words，整句说才算）→ CustomWords；
        都没填（或者填的都不认）→ None：认话跟以前一模一样。配置改了才重算；跳过的、跟内置说法方向相反的（以自定义为准）
        日志说一次，体检再显示（self._cw_report）"""
        key = (
            tuple(str_list(self.config.get("extra_quiet_words"))),
            tuple(str_list(self.config.get("extra_mute_words"))),
            tuple(str_list(self.config.get("extra_restore_words"))),
        )
        if self._cw[0] != key:
            cw = None
            self._cw_report = {"skipped": [], "conflicts": []}  # 配置改了：上一回的体检记录作废（清空了说法也不留旧的）
            try:
                if any(key):
                    cw = CustomWords({"quiet": key[0], "mute": key[1], "restore": key[2]})
                    self._custom_said(cw)
            except Exception as e:  # noqa: BLE001  自定义说法出了问题：当没配，认话照旧
                self._warn(f"自定义说法读不了（照内置的认）：{e!r}")
                cw = None
            self._cw = (key, cw)
        return self._cw[1] or None

    def _custom_said(self, cw):
        """自定义说法里不认的、跟内置说法方向相反的：日志说一次（配置改了再说），记下来给体检用"""
        skipped = [(fk.clip(w, 16), why) for w, why in cw.skipped]
        built_name = {"quiet": "安静", "mute": "静音", "restore": "恢复", "self": "别接我的话"}
        conflicts = [(fk.clip(w, 16), KIND_NAME[k], built_name.get(b, "拿不准")) for w, k, b in cw.conflicts()]
        self._cw_report = {"skipped": skipped, "conflicts": conflicts}
        for w, why in skipped:
            self._log(f"自定义说法「{w}」不认：{why}", level="warning", up=2)
        for w, k, b in conflicts:
            if b == "别接我的话":
                line = (f"自定义说法「{w}」填在「{k}」里，它也是群友的「别接我的话 / 可以理我了」：群管说按「{k}」认，"
                        "群友说照旧只管他自己")
            else:
                line = f"自定义说法「{w}」填在「{k}」里，内置规则会把它认成「{b}」：以自定义为准（整句说「{w}」按「{k}」认）"
            self._log(line, level="warning", up=2)

    def _custom_line(self):
        """/说了算 帮助里那一行：生效的自定义说法（每类最多列 8 个；没配 → ''）"""
        cw = self._custom()
        if not cw:
            return ""
        parts = []
        for k in ("quiet", "mute", "restore"):
            ws = cw.shown.get(k) or []
            if ws:
                more = f" 等 {len(ws)} 个" if len(ws) > 8 else ""
                parts.append(KIND_NAME[k] + "".join(f"「{fk.clip(w, 12)}」" for w in ws[:8]) + more)
        return ("另认的说法（整句说才算，可以带时长）：" + "；".join(parts)) if parts else ""

    def _tz(self):
        """AstrBot 配置里的时区（「到晚上 8 点」按它算）；拿不到 = 北京时间（不退回服务器的时区）"""
        try:
            name = str(self.context.get_config().get("timezone") or "").strip()
        except Exception:
            name = ""
        if self._tz_cache[0] != name or self._tz_cache[1] is None:
            self._tz_cache = (name, resolve_tz(name))
        return self._tz_cache[1]

    def _open_store(self):
        """state.json → fk.JsonStore：原子写（临时文件 + fsync + os.replace）、攒着写、每天第一次写之前留一份 backups/、
        读坏了改名成 .broken 再用最新的好备份（都没有就从空的开始）、读不了（被杀毒 / 同步盘占着）就只读，不拿空数据盖掉好存档。
        没写 schema 的是 v0.1.x 的老档：先 backup_now("before_v2")，再升到 schema 2，马上写回盘上（老记录里的原号、原名抹掉）"""
        try:  # 写盘间隔由存档循环自己管（SAVE_GAP，按 time.monotonic 算），JsonStore 这边脏了就写
            js = fk.JsonStore(self.state_file, min_interval=0.0, clock=self._clock)
        except Exception as e:  # noqa: BLE001  不该发生：这次运行只在内存里，不写盘
            self._warn(f"存档打不开（这次运行不写盘）：{e!r}")
            return _NoStore(type(e).__name__)
        lf = str(js.loaded_from or "")
        real = lf == "ok" or lf.startswith("backup:")  # 读到的是盘上真有的那份（不是新装 / 坏了从空的开始 / 读不了）
        try:
            steps = migrate_state(js.data, self.masker, backup=(lambda: js.backup_now("before_v2")) if real else None)
        except Exception as e:  # noqa: BLE001  升级出错：照认得的读，不写
            self._warn(f"存档升级出错（照旧读）：{e!r}")
            steps = []
        if steps:
            js.mark()
            if real:
                js.save(force=True)
            self._log(f"存档升级到第 {SCHEMA} 版：" + "；".join(steps))
        return js

    def _store_health(self):
        """存档有没有问题（体检 / 面板用）：'' = 正常；读不了在只读、坏了用了备份、坏了从空的开始 → 一句话。
        备份文件名里的日期写成 2026-11-26（不然 8 位数字会被日志兜底打成「[号]」）"""
        try:
            h = str(self._js.health() or "")
        except Exception as e:  # noqa: BLE001
            h = f"存档状态读不出：{type(e).__name__}"
        return re.sub(r"(?<!\d)(\d{4})(\d{2})(\d{2})(?!\d)", r"\1-\2-\3", h)

    def _sync(self):
        """GroupStore（内存里的模型）改过了 → 并进存档的 data、标脏。反正要写盘了（存档已经脏了）：今天拦下的条数顺带并进去"""
        if self.store.dirty:
            self._js.data.update(self.store.dump())
            self.store.dirty = False
            self._js.mark()
        if getattr(self._js, "dirty", False):
            self._sync_counts(force=True)

    def _sync_counts(self, force=False):
        """今天拦下的条数（BlockCounts，只在内存里攒着）并进存档的 data、标脏（groupadmin-11 复查：以前每拦一条就标脏，
        一个活跃的安静 / 静音 / 被禁言的群能让存档循环每 SAVE_TICK 秒整份重写一次 state.json）。
        没变 → 不动；force=True（反正要写盘的那一次顺带、terminate、强制写）或者离上次并进去够 COUNTS_GAP 秒才并。
        代价：AstrBot 被 SIGTERM 杀掉（不调 terminate）时，最近不到一分钟的计数会丢 → 并了没有"""
        c = getattr(self, "_counts", None)
        if c is None or not getattr(c, "dirty", False):
            return False
        t = time.monotonic()
        if not force and t - getattr(self, "_counts_at", -1e9) < COUNTS_GAP:
            return False
        try:
            self._js.data["counts"] = c.dump()
        except Exception as e:  # noqa: BLE001  并不进去：留着下次再并
            self._warn(f"今天拦下的条数并不进存档：{e!r}")
            return False
        c.dirty = False
        self._counts_at = t
        self._js.mark()
        return True

    def _save(self, force=False, soon=True):
        """改了状态以后调：并进存档、标脏。soon=True（默认）叫醒存档循环：离上次写盘够 SAVE_GAP 秒就马上写（放线程里），
        不够就等到够了再写、中间的改动合成一次；soon=False 只标脏，存档循环下一圈（最多 SAVE_TICK 秒）再写。
        force=True：现在就在这里写（terminate、测试；今天拦下的条数一起写）。→ 这次写了没有（只读、没到时间都是 False）"""
        try:
            self._sync()
            if force:
                self._sync_counts(force=True)
                ok = bool(self._js.save(force=True))
                if ok:
                    self._wrote = time.monotonic()
                return ok
            if soon and self._wake is not None and self._js.dirty:
                self._wake.set()
        except Exception as e:  # noqa: BLE001
            self._warn(f"存档失败：{e!r}")
        return False

    def _mark_js(self, key, value):
        """不在 GroupStore 里的那几样（熔断）直接写进存档的 data、标脏（跟着下一次写盘一起写）"""
        self._js.data[key] = value
        self._js.mark()

    async def _flush(self):
        """存档循环里调：脏了才写；写盘放线程里（JsonStore.save_async：序列化还在事件循环里做完，写盘期间又改了就还算脏）。
        同一时间只写一份；外面被取消时线程里那一份照样写完（shield），terminate 等它"""
        self._sync()
        if not self._js.dirty or (self._inflight is not None and not self._inflight.done()):
            return False
        self._inflight = asyncio.ensure_future(self._js.save_async())
        ok = bool(await asyncio.shield(self._inflight))
        if ok:
            self._wrote = time.monotonic()
        return ok

    async def _wait_write(self, timeout=5.0):
        fut = self._inflight
        if fut is not None and not fut.done():
            try:
                await asyncio.wait_for(asyncio.shield(fut), timeout)
            except Exception:  # noqa: BLE001  等不到就算了：下面 force 写的那一次是新的
                pass

    async def _save_loop(self, wake):
        """存档循环：改了状态被叫醒、或者最多 SAVE_TICK 秒看一次；离上次写盘不够 SAVE_GAP 秒就先等够（攒着，合成一次），再写"""
        while not self._closed:
            try:
                try:
                    await asyncio.wait_for(wake.wait(), SAVE_TICK)
                except asyncio.TimeoutError:
                    pass
                wake.clear()
                gap = SAVE_GAP - (time.monotonic() - self._wrote)
                if gap > 0 and self._js.dirty:
                    await asyncio.sleep(gap)
                await self._flush()
            except asyncio.CancelledError:
                raise
            except Exception as e:  # noqa: BLE001
                self._warn(f"存档出错：{e!r}")
                await asyncio.sleep(SAVE_TICK)

    def _ensure_loop(self):
        if self._closed:
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        if self._loop_task is None or self._loop_task.done():
            self._loop_task = loop.create_task(self._tick_loop())
        if self._sync_task is None or self._sync_task.done():
            self._sync_task = loop.create_task(self._sync_loop())
        if self._save_task is None or self._save_task.done():
            self._wake = asyncio.Event()  # 跟这个事件循环一起建（单测里一个实例可能先后跑在几个事件循环上）
            self._save_task = loop.create_task(self._save_loop(self._wake))
            if self._js.dirty:
                self._wake.set()

    def _put_card(self, gk, card="", role="", now=None):
        """记下它在这个群的名片和身份（键是 _card_key 给的；最多 CACHE_MAX 个，超了删最久没查的）"""
        self._cards[gk] = (time.time() if now is None else now, str(card or ""), str(role or ""))
        _trim(self._cards, CACHE_MAX, lambda v: v[0])

    @staticmethod
    def _card_key(gk, self_id=""):
        """名片缓存的键：「平台:群号|机器人号」—— 一个平台连着几个号、几个号在同一个群时各记各的（groupadmin-21）；
        不知道机器人号 → 只按群（跟以前一样）"""
        sid = fk.norm_id(self_id)
        return f"{gk}|{sid}" if sid else gk

    def _once_a_day(self, key, line, now=None, level="info"):
        """一天只说一次的日志（到上限、退到对话模型、熔断）：今天说过了 → 不说，返回 False"""
        day = self._clock.day(now)
        if self._said_day.get(key) == day:
            return False
        self._said_day[key] = day
        self._log(line, level=level, up=2)
        return True

    @staticmethod
    def _expire_line(kind, gk, d):
        """到点清掉的那一笔怎么写（w → 一行字）"""

        def line(w):
            if kind == "mode":
                return f"{w.g(gk)} 的「{MODE_NAME.get(d.get('mode'), '安静')}」到点了，恢复正常"
            if kind == "mode_back":
                bk = d.get("back") or {}
                return (f"{w.g(gk)} {d.get('role')}加的「{MODE_NAME.get(d.get('mode'), '安静')}」到点了，"
                        f"回到{bk.get('role')}「{w.n(bk.get('name'))}」设的{'常驻' if bk.get('resident') else ''}"
                        f"「{MODE_NAME.get(bk.get('mode'), '安静')}」")
            if kind == "ban":
                return f"{w.g(gk)} 的禁言到点了（没等到解禁通知），恢复说话"
            if kind == "ignore":
                return f"{w.g(gk)} 群管让它别理{w.who(d.get('name'), d.get('uid'))}的那条到点了，又会接他的话"
            return f"{w.g(gk)}{w.who(d.get('name'), d.get('uid'))}的「别接我的话」到点了"

        return line

    async def _tick_loop(self):
        """到点的安静 / 禁言 / 别接我的话：清掉、记一笔（读的时候本来就按到点时间算，这里只是让日志和面板跟上）"""
        while not self._closed:
            try:
                await asyncio.sleep(20)
                now = time.time()
                for kind, gk, d in self.store.expire(now):
                    self._emit(self._expire_line(kind, gk, d), gk, now)
                self.holds.sweep(now)  # 「这一阵」到点的：清掉、记一笔（读的时候本来就按到点时间算）
                self._sync_counts()  # 今天拦下的条数：最多每 COUNTS_GAP 秒并进存档一次（有别的要写时 _sync 顺带并）
                self._save(soon=False)  # 到点的本来读的时候就当没有了：跟着下一次写盘一起写就行
            except asyncio.CancelledError:
                raise
            except Exception as e:
                self._warn(f"后台出错：{e!r}")

    def _spawn(self, coro):
        """放到后台跑 → 那个任务（没有事件循环 → None，协程关掉）；terminate 时一起取消"""
        try:
            t = asyncio.get_running_loop().create_task(coro)
        except RuntimeError:
            coro.close()
            return None
        self._tasks.add(t)
        t.add_done_callback(self._tasks.discard)
        return t

    # ───────── 读消息 ─────────
    @staticmethod
    def _gk(event):
        return f"{event.get_platform_id()}:{event.get_group_id()}"

    @staticmethod
    def _group_key(event):
        """这一轮是哪个群 →「平台:群号」；私聊、拿不到群号 → ''。
        群号用 fk.group_id_of（4.30 的定时唤醒没有 group_id，从 umo 解析；开了会话隔离也只取群号）；
        平台 id 拿不到时也从 umo 取（4.29.4 的定时任务事件平台名是 cron，平台 id 还是那个 QQ 号的）"""
        try:
            if event.is_private_chat():
                return ""
        except Exception:  # noqa: BLE001  没这个方法：往下按群号认
            pass
        gid = fk.group_id_of(event)
        if not gid:
            return ""
        pid = fk.platform_id(event) or fk.parse_umo(fk.umo_of(event))["platform_id"]
        return f"{pid}:{gid}"

    @staticmethod
    def _origin(event):
        """这一轮是谁发起的（fishkit.event_origin：person / replay / ours / cron / background_task / subagent /
        plugin_wakeup / proactive / notice / request / self）；认的时候出错 → 当真人"""
        try:
            return str(fk.event_origin(event) or "person")
        except Exception:  # noqa: BLE001
            return "person"

    async def _hook_ok(self, event):
        """这个会话里本插件开着没有（fishkit.hook_allows）。4.29.4：WebUI「会话管理」按会话关插件只挡消息 handler，
        on_llm_request / on_decorating_result / after_message_sent / on_using_llm_tool 照样跑，要自己问；4.30 上直接 True。
        读不到当开着"""
        try:
            return bool(await fk.hook_allows(self.context, event, PLUGIN_NAME))
        except Exception:  # noqa: BLE001
            return True

    @staticmethod
    def _is_command(event):
        """这条触发了某个插件的指令（/说了算 之类）"""
        try:
            if event.get_extra("handlers_parsed_params"):
                return True
        except Exception:  # noqa: BLE001
            pass
        try:
            return bool(fk.is_command(event))
        except Exception:  # noqa: BLE001
            return False

    @staticmethod
    def _name_of(event):
        try:
            return str(event.get_sender_name() or "")
        except Exception:  # noqa: BLE001
            return ""

    @staticmethod
    def _text_of(event):
        """这条的字（唤醒事件就是 AstrBot / 插件拼的那段提示）"""
        for get in (lambda: event.get_message_str(), lambda: event.message_str, lambda: event.message_obj.message_str):
            try:
                s = get()
            except Exception:  # noqa: BLE001
                continue
            if isinstance(s, str):
                return s
        return ""

    @staticmethod
    def _rawmsg(event):
        raw = getattr(getattr(event, "message_obj", None), "raw_message", None)
        return raw if hasattr(raw, "get") else None

    def _role(self, event):
        """QQ 给的身份 owner / admin / member（fishkit.qq_role：只认 post_type 是 message 的 OneBot 原始事件，
        别的插件拼的假事件写的 role 不算）。没带 / 不是 OneBot 给的 → ''：当普通群友算，但跟「带了 member」分得开（08⑤ 要用）"""
        try:
            return fk.qq_role(event)
        except Exception:  # noqa: BLE001
            return ""

    def _peer(self, name):
        """装了、开着的别的鱼力max 插件（用它的公开方法）；没装 / 没开 → None"""
        try:
            md = self.context.get_registered_star(name)
        except Exception:
            return None
        if md is None or not getattr(md, "activated", True):
            return None
        return getattr(md, "star_cls", None)

    def _is_ai(self, uid):
        """认 AI 认出来的别人家的 AI：就算是群管也不听它的"""
        fn = getattr(self._peer(AIGUARD), "is_bot", None)
        if callable(fn):
            try:
                return bool(fn(str(uid)))
            except Exception:
                return False
        return False

    @staticmethod
    def _astr_admin(event):
        """AstrBot 管理员（event.is_admin()：唤醒阶段按 admins_id 设的）；拿不到当不是"""
        try:
            return bool(event.is_admin())
        except Exception:  # noqa: BLE001
            return False

    def _rank(self, event):
        """→ (算不算能管它的人, 身份名, 高低)。只看 QQ 给的身份和 AstrBot 管理员名单；嘴上说「我是管理」、改名片都不算。
        又是群主又是 AstrBot 管理员的，按高的算（AstrBot 管理员 3 > 群主 2 > 群管理员 1）"""
        role = self._role(event)
        label = ROLE_NAME.get(role, "群友")
        astr_admin = self._astr_admin(event)
        if self._is_ai(event.get_sender_id()):
            return False, "别人家的 AI", 0
        allowed = self._allowed()
        best = None
        if role in allowed:
            best = label
        if astr_admin and "astrbot" in allowed:
            best = "AstrBot 管理员"
        if best:
            return True, best, RANK[best]
        return False, label, 0

    def _wake_prefixes(self, event):
        """AstrBot 配置里的唤醒前缀（按配置里的顺序；这个会话生效的那份 —— 4.30 唤醒阶段也读它，
        4.29.4 唤醒阶段读的是默认那份，多配置档案时可能对不上）。拿不到 → []"""
        try:
            ps = self.context.get_config(umo=event.unified_msg_origin).get("wake_prefix") or []
        except Exception:  # noqa: BLE001
            return []
        if isinstance(ps, str):
            ps = [ps]
        try:
            return [str(p) for p in ps if str(p or "")]
        except TypeError:
            return []

    def _flags(self, event):
        """这条消息：字（去掉 @ 它那一段）、@ 了它 / 引用了它 / @ 了别人 / 用了唤醒词（wake_p：认的是哪个前缀）。
        @ 了别人：at_other 是显示用的名字（没带名字写「某人」，不退回 QQ 号），at_other_ids 是他们的 QQ 号（C3 要用）。
        唤醒词跟 AstrBot 的口径一样：原文以前缀开头、第一段不是 @ 别人（两版 waking_check/stage.py）；
        4.30 唤醒阶段记了它认的前缀（_consumed_wake_prefix）就照它"""
        self_id = str(event.get_self_id() or "")
        parts, at_me, at_other, at_ids, quoted_me = [], False, [], [], False
        for c in event.get_messages() or []:
            try:
                if isinstance(c, Comp.Plain):
                    parts.append(c.text or "")
                elif isinstance(c, Comp.At):
                    q = str(getattr(c, "qq", "") or "")
                    if q and q == self_id:
                        at_me = True
                    elif q and q != "all":
                        nm = str(getattr(c, "name", "") or "") or "某人"
                        at_other.append(nm)
                        at_ids.append(q)
                        parts.append(f"@{nm} ")
                elif isinstance(c, Comp.Reply):
                    if str(getattr(c, "sender_id", "") or "") == self_id and self_id:
                        quoted_me = True
                elif isinstance(c, Comp.Image):
                    parts.append("[图片]")
            except Exception:
                continue
        wake, wake_p = False, ""
        try:
            used = fk.get_extra(event, WAKE_USED, "")
            if isinstance(used, str) and used:
                wake, wake_p = True, used
            else:
                orig = str(getattr(event.message_obj, "message_str", "") or "").strip()
                msgs = event.get_messages() or []
                first = msgs[0] if msgs else None
                at_other_first = isinstance(first, Comp.At) and str(getattr(first, "qq", "") or "") not in (self_id, "all")
                if not at_other_first:  # 群里第一段 @ 了别人：AstrBot 不当唤醒
                    wake_p = next((p for p in self._wake_prefixes(event) if orig.startswith(p)), "")
                    wake = bool(wake_p)
        except Exception:  # noqa: BLE001
            wake, wake_p = False, ""
        return {
            "text": "".join(parts).strip(),
            "at_me": at_me,
            "quoted_me": quoted_me,
            "at_other": at_other,
            "at_other_ids": at_ids,
            "wake": wake,
            "wake_p": wake_p,
        }

    @staticmethod
    def _said_text(f):
        """认话用的字：开头那个 1 个字的唤醒前缀去掉（「/安静点」→「安静点」，跟 AstrBot 交给模型的一样）。
        2 个字以上的唤醒词不在这里去：它在名字表里，认话时 recognize 连同句子里别处的一起拿掉；
        自定义说法里本来就带着它的（「小鱼下班」）还能拿原句比"""
        t = str(f.get("text") or "")
        p = str(f.get("wake_p") or "")
        if f.get("wake") and p and len(p.strip()) < 2 and t.startswith(p):
            t = t[len(p):]
        return t.strip()

    def _names(self, event, gk):
        """它的名字：配置里填的 + AstrBot 的唤醒词（2 个字以上的；默认的「/」不算）+ 这个号的 QQ 昵称 + 这个号在这个群的名片
        （后两样后台查，查到之前先用配置里的）。昵称、名片按机器人号分开记：多号部署时叫 A 号的名字，B 号不当成在叫它"""
        names = str_list(self.config.get("names"))
        for p in self._wake_prefixes(event):
            p = p.strip()
            if len(p) >= 2 and p not in names:
                names.append(p)
        now = time.time()
        nk = self._nick.get(fk.account_key(event))
        if nk and nk[0]:
            names.append(nk[0])
        c = self._cards.get(self._card_key(gk, fk.self_id_of(event)))
        if c and c[1]:
            names.append(c[1])
        if not nk or now - nk[1] > 3600 or not c or now - c[0] > 3600:
            self._spawn(self._fetch_names(event, gk))
        return names

    async def _fetch_names(self, event, gk):
        """查这个号的 QQ 昵称、在这个群的名片（一小时查一次；查之前先占上，查不到也不连着查）。
        调 OneBot 时带上机器人号（fk.call_onebot：一个适配器连着几个号时才带，单号跟以前一样）"""
        bot = getattr(event, "bot", None)
        if bot is None:
            return
        now = time.time()
        ak, sid = fk.account_key(event), fk.self_id_of(event)
        try:
            nk = self._nick.get(ak)
            if not nk or now - nk[1] > 3600:
                self._nick[ak] = [nk[0] if nk else "", now]
                _trim(self._nick, NICK_MAX, lambda v: v[1])
                d = await fk.call_onebot(bot, "get_login_info", self_id=sid, timeout=5)
                self._nick[ak] = [str((d or {}).get("nickname") or ""), now]
        except Exception:
            pass
        try:
            ck = self._card_key(gk, sid)
            c = self._cards.get(ck)
            if not c or now - c[0] > 3600:
                self._put_card(ck, c[1] if c else "", c[2] if c else "", now)
                d = await fk.call_onebot(
                    bot, "get_group_member_info", self_id=sid, timeout=5,
                    group_id=int(event.get_group_id()), user_id=int(sid), no_cache=False,
                )
                d = d or {}
                self._put_card(ck, d.get("card"), d.get("role"), now)
        except Exception:
            pass

    async def _my_role(self, event, gid):
        """它自己在这个群的身份（全员禁言管不到群主 / 管理）；查不到 = member"""
        sid = fk.self_id_of(event)
        ck = self._card_key(f"{event.get_platform_id()}:{gid}", sid)
        c = self._cards.get(ck)
        if c and c[2] and time.time() - c[0] < 3600:
            return c[2]
        bot = getattr(event, "bot", None)
        if bot is None:
            return "member"
        try:
            d = await fk.call_onebot(bot, "get_group_member_info", self_id=sid, timeout=5,
                                     group_id=int(gid), user_id=int(sid), no_cache=True)
            d = d or {}
            self._put_card(ck, d.get("card"), d.get("role"))
            return str(d.get("role") or "member")
        except Exception:
            return "member"

    # ───────── QQ 禁言：拿 QQ 查到的对一下（漏了禁言 / 解禁通知也能对上）─────────
    def _platforms(self):
        out = []
        try:
            insts = list(getattr(getattr(self.context, "platform_manager", None), "platform_insts", None) or [])
        except Exception:
            insts = []
        for p in insts:
            try:
                if p.meta().name == "aiocqhttp":
                    out.append(p)
            except Exception:
                continue
        return out

    @staticmethod
    def _bot(plat):
        bot = getattr(plat, "bot", None)
        if bot is None:
            try:
                bot = plat.get_client()
            except Exception:
                bot = None
        return bot

    def _subscribe(self):
        """挂到 aiocqhttp 上收「NapCat 重新连上了」（AstrBot 的适配器自己不转这个）：连上了就查一遍所有群的禁言"""
        plats = self._platforms()
        live = {id(self._bot(p)) for p in plats}
        for k in [k for k in self._subs if k not in live]:
            bot, h = self._subs.pop(k)
            try:
                bot.unsubscribe("meta_event", h)
            except Exception:
                pass
        for plat in plats:
            bot = self._bot(plat)
            if bot is None or id(bot) in self._subs or not hasattr(bot, "subscribe"):
                continue

            async def handler(ev):
                try:
                    if ev.get("meta_event_type") == "lifecycle" and ev.get("sub_type") == "connect":
                        self._spawn(self._sync_all(delay=5, why="NapCat 连上了"))
                except Exception as e:
                    self._warn(f"处理 NapCat 元事件出错：{e!r}")

            try:
                bot.subscribe("meta_event", handler)
                self._subs[id(bot)] = (bot, handler)
            except Exception as e:
                self._warn(f"挂不上 NapCat 的连上事件（只靠定时查禁言）：{e!r}")

    @filter.on_platform_loaded()
    async def on_platform_loaded(self):
        """QQ 平台加载好以后：开始收禁言通知，再做一次体检（只把要处理的写进日志）。"""
        try:
            self._subscribe()
        except Exception as e:
            self._warn(f"挂 NapCat 元事件出错：{e!r}")
        try:  # 体检（groupadmin-10）：平台加载完再跑一次（等 DOC_BOOT_DELAY 秒：NapCat 连上来、别的平台也加载完），只记问题行
            self._doc = None
            t = self._boot_later
            if t is not None and not t.done():
                t.cancel()  # 几个平台连着加载：只跑最后排上的那一次
            self._boot_later = self._spawn(self._boot_doctor("平台加载完", delay=DOC_BOOT_DELAY))
        except Exception as e:  # noqa: BLE001
            self._warn(f"排体检出错（不影响使用）：{e!r}")

    if _HAS_PLUGIN_HOOKS:  # 两版都有；更老的版本没有就不挂（让路表每次体检现算）

        @filter.on_plugin_loaded()
        async def on_plugin_loaded(self, metadata=None):
            """别的插件装上或重载时：下次体检重新认一遍同类插件。"""
            # 让路表作废，下次体检重算（只改内存里的缓存）
            self._yields, self._doc = None, None

        @filter.on_plugin_unloaded()
        async def on_plugin_unloaded(self, metadata=None):
            """别的插件卸掉时：下次体检重新认一遍同类插件。"""
            self._yields, self._doc = None, None

    async def _call(self, bot, action, timeout=8, **params):
        return await asyncio.wait_for(bot.call_action(action, **params), timeout)

    async def _query_shut(self, bot, gid, self_id):
        """它自己在这个群被禁言到几点（_shut_until：shut_up_timestamp 截止时间戳、shut_up_time 剩余秒数都认；0 = 没被禁言）；
        查不到 = None。调 OneBot 时带上机器人号（fk.call_onebot：一个适配器连着几个号时才带）"""
        if bot is None or not str(gid).isdigit() or not str(self_id).isdigit():
            return None
        try:
            d = await fk.call_onebot(bot, "get_group_member_info", self_id=self_id, timeout=8,
                                     group_id=int(gid), user_id=int(self_id), no_cache=True)
        except Exception:
            return None
        return _shut_until(d)

    async def _sync_group(self, bot, pid, gid, self_id, ginfo=None, *, after=""):
        """对一个群：它自己的禁言（_shut_until）+ 全员禁言（_whole_shut；它是群主 / 管理时不算）。
        ginfo：群列表里的那一条；里面没有全员禁言的字段（有的协议端、版本的群列表不带）→ 再调一次 get_group_info（groupadmin-08③）。
        字段都没有 → 那一项是 None，不动状态（最多退回以前的行为）。调 OneBot 时带上机器人号（一个适配器连着几个号时才带）。
        after：手动清了禁言记录以后马上来复查（「用指令」/「面板里」）：记的那笔写成「…清了禁言记录，去 QQ 复查：…记录恢复了」。
        → (改了什么 [(kind, until)], 查到的它自己的禁言 / None, 查到的全员禁言 / None)"""
        gk, now = f"{pid}:{gid}", time.time()
        try:
            md = await fk.call_onebot(bot, "get_group_member_info", self_id=self_id, timeout=8,
                                      group_id=int(gid), user_id=int(self_id), no_cache=True)
        except Exception:
            md = None
        md = md if isinstance(md, dict) else {}
        if ginfo is None or _whole_shut(ginfo) is None:
            try:
                ginfo = await fk.call_onebot(bot, "get_group_info", self_id=self_id, timeout=8, group_id=int(gid), no_cache=True)
            except Exception:
                ginfo = None
        shut, whole = _shut_until(md, now), _whole_shut(ginfo)
        if md.get("role"):
            self._put_card(self._card_key(gk, self_id), md.get("card"), md.get("role"), now)
        changes = self.store.sync_ban(gk, shut, whole, str(md.get("role") or ""), now)
        for kind, until in changes:
            if after:
                what = {
                    "self_on": f"它还被 QQ 禁言到 {hhmm(until, now, self._tz())} → 记录恢复了，那之前什么都不发",
                    "self_off": "它的禁言已经解了 → 恢复说话",
                    "all_on": "还在全员禁言 → 记录恢复了，解除前什么都不发",
                    "all_off": "全员禁言已经解了 → 恢复说话",
                }[kind]
                self._emit(lambda w, what=what: f"{w.g(gk)} {after}清了禁言记录，去 QQ 复查：{what}", gk, now)
                continue
            what = {
                "self_on": f"查到它被 QQ 禁言到 {hhmm(until, now, self._tz())} → 那之前什么都不发",
                "self_off": "查到它的禁言已经解了（解禁通知漏了）→ 恢复说话",
                "all_on": "查到在全员禁言 → 解除前什么都不发",
                "all_off": "查到全员禁言已经解了 → 恢复说话",
            }[kind]
            self._emit(lambda w, what=what: f"{w.g(gk)} {what}", gk, now)
        self._save()
        return changes, shut, whole

    async def _recheck_ban(self, gk, bot=None, self_id="", by=""):
        """手动清了禁言记录（/说了算 解除、面板「清掉禁言记录」）以后马上去 QQ 复查一次（groupadmin-08④）：
        QQ 那边还禁着 → 记录恢复（_sync_group 记一笔「…清了禁言记录，去 QQ 复查：它还被 QQ 禁言到 14:30 → 记录恢复了」）；
        没禁 → 记一笔「QQ 那边没禁它」；查不了（找不到连接、两样都没查到）→ 记一笔、先按清掉算（每 6 小时的全量对账会再对一遍）。
        bot / self_id：指令那一路用事件上的；面板那一路按平台 id 找连接、再问它自己的号。
        → {"how": "still" / "clear" / "unknown", "text": 面板上那一句}"""
        pid, _, gid = str(gk).partition(":")
        why = ""
        try:
            if not gid.isdigit():
                why = "群号看不懂"
            else:
                if bot is None:
                    plat = next((p for p in self._platforms() if p.meta().id == pid), None)
                    bot = self._bot(plat) if plat is not None else None
                if bot is None:
                    why = "找不到 QQ 那边的连接"
                else:
                    if not str(self_id or "").isdigit():
                        self_id = await self._self_id_of(bot)
                    if not str(self_id or "").isdigit():
                        why = "查不到它自己的号"
                    else:
                        _changes, shut, whole = await self._sync_group(bot, pid, gid, self_id, after=by)
                        now = time.time()
                        b = self.store.ban(gk, now)
                        if b:
                            till = "等解除" if b.get("whole") else f"到 {hhmm(b.get('self_until'), now, self._tz())}"
                            return {"how": "still", "text": f"QQ 那边还禁着：禁言记录恢复了（{'全员禁言' if b.get('whole') else '它被禁言'}，{till}）"}
                        if shut is None and whole is None:
                            why = "QQ 没回禁言的字段"
                        else:
                            miss = ("（全员禁言那一项没查到）" if whole is None else "（它自己的禁言那一项没查到）" if shut is None
                                    else "")
                            self._emit(lambda w: f"{w.g(gk)} {by}清了禁言记录，去 QQ 复查：QQ 那边没禁它{miss} → 照常说话", gk, now)
                            self._save()
                            return {"how": "clear", "text": f"清掉了禁言记录；去 QQ 复查过，那边没禁它{miss}"}
        except asyncio.CancelledError:
            raise
        except Exception as e:  # noqa: BLE001
            why = type(e).__name__
        now = time.time()
        self._emit(lambda w: f"{w.g(gk)} {by}清了禁言记录，去 QQ 复查：没查成（{why}）→ 先按清掉算（每 6 小时会再对一遍）", gk, now)
        self._save()
        return {"how": "unknown", "text": f"清掉了禁言记录；去 QQ 复查没查成（{why}），先按清掉算"}

    def _recheck_after_clear(self, event, gk, by):
        """手动清了禁言记录：叫人马上去 QQ 复查（_recheck_ban）→ 那个任务（没事件循环 → None）。指令那一路用事件上的 bot 和机器人号"""
        try:
            bot = getattr(event, "bot", None) if event is not None and fk.platform_name(event) == "aiocqhttp" else None
            sid = fk.self_id_of(event) if bot is not None else ""
            return self._spawn(self._recheck_ban(gk, bot=bot, self_id=sid, by=by))
        except Exception as e:  # noqa: BLE001  复查叫不起来：记录照样清了，每 6 小时的全量对账会再对
            self._warn(f"叫人去 QQ 复查禁言出错：{e!r}")
            return None

    async def _self_id_of(self, bot):
        try:
            d = await self._call(bot, "get_login_info", timeout=5)
            return str((d or {}).get("user_id") or "")
        except Exception:
            return ""

    async def _sync_all(self, delay=0, why=""):
        """查一遍所有群（开机、NapCat 重新连上、每 6 小时）：最多 SYNC_GROUPS_MAX 个群，每个群之间隔 0.2 秒。
        群列表那一条带着全员禁言的字段就直接用；不带（有的协议端不带）→ _sync_group 再调一次 get_group_info"""
        if delay:
            await asyncio.sleep(delay)
        if self._full_sync_busy or not self._on():
            return False
        if time.time() - self._full_sync_at < 60:
            return True  # 刚查过
        self._full_sync_busy = True
        try:
            done_any = False
            for plat in self._platforms():
                bot, pid = self._bot(plat), plat.meta().id
                self_id = await self._self_id_of(bot) if bot is not None else ""
                if not self_id:
                    continue
                try:
                    gl = await self._call(bot, "get_group_list", timeout=15)
                except Exception:
                    gl = None
                gl = [g for g in (gl if isinstance(gl, list) else []) if isinstance(g, dict) and g.get("group_id")]
                seen = set()
                for g in gl[:SYNC_GROUPS_MAX]:
                    gid = str(g.get("group_id"))
                    seen.add(f"{pid}:{gid}")
                    await self._sync_group(bot, pid, gid, self_id, g)
                    await asyncio.sleep(0.2)
                for gk in self.store.banned_groups():  # 不在群列表里的（被踢了 / 退了）也对一下
                    p, _, gid = gk.partition(":")
                    if p == pid and gk not in seen and gid.isdigit():
                        await self._sync_group(bot, pid, gid, self_id)
                done_any = True
            if done_any:
                self._full_sync_at = time.time()
                self._log(f"{why or '定时'}：查了一遍各个群的禁言")
            return done_any
        except Exception as e:
            self._warn(f"查禁言出错：{e!r}")
            return False
        finally:
            self._full_sync_busy = False

    async def _sync_loop(self):
        """开机：等 QQ 连上查一遍所有群；之后每 10 分钟查记着在禁言的群、每 6 小时查一遍所有群"""
        booted = False
        while not self._closed:
            try:
                await asyncio.sleep(SYNC_SEC if booted else 15)
                if not self._on():
                    continue
                self._subscribe()
                if not booted or time.time() - self._full_sync_at > FULL_SYNC_SEC:
                    booted = await self._sync_all(why="开机" if not booted else "每 6 小时") or booted
                    continue
                for gk in self.store.banned_groups():
                    pid, _, gid = gk.partition(":")
                    plat = next((p for p in self._platforms() if p.meta().id == pid), None)
                    bot = self._bot(plat) if plat is not None else None
                    self_id = await self._self_id_of(bot) if bot is not None else ""
                    if self_id and gid.isdigit():
                        await self._sync_group(bot, pid, gid, self_id)
            except asyncio.CancelledError:
                raise
            except Exception as e:
                self._warn(f"定时查禁言出错：{e!r}")

    # ───────── 每条群消息：认话、QQ 禁言通知，然后过入口闸门 ─────────
    @filter.event_message_type(filter.EventMessageType.ALL, priority=MSG_PRIORITY)
    async def on_message(self, event: AstrMessageEvent):
        """认群主、群管理员说的「安静点」「闭嘴」「可以说话了」和群友的「别接我的话」；安静、静音的群里不该回的先拦下。"""
        try:
            await self._on_message(event)
        except Exception as e:
            self._warn(f"处理这条消息出错（这条照常）：{e!r}")
        try:  # 入口闸门单独 try：认话出错也照样按状态拦（新逻辑都放在外层，_on_message 里不多出会抛异常的调用）
            await self._entry_gate(event)
        except Exception as e:
            self._warn(f"入口闸门出错（这条照常）：{e!r}")

    @filter.event_message_type(filter.EventMessageType.ALL, priority=TAIL_PRIORITY)
    async def on_message_last(self, event: AstrMessageEvent):
        """拦下的那一轮：装了天使之心时替它收尾，免得它卡住几分钟不回。"""
        # 最后一个跑：入口闸门挡过的这一轮，替天使之心收口 —— 它在 -10 登记「处理中」，比我们的入口晚；
        # 这一轮不会再走到「要叫模型之前」，不在这里收口，它要等 300 秒超时，这期间这个群谁 @ 都不回
        try:
            why = fk.get_extra(event, EXTRA_BLOCKED, "")
            if why:
                release_angel(self.context, event, why)
        except Exception as e:
            self._warn(f"替天使之心收口出错：{e!r}")

    async def _entry_gate(self, event):
        """入口闸门（groupadmin-02）：认完话、改完状态以后，按现在的状态判这一条 —— 不放就 should_call_llm(True)
        （只挡 AstrBot 默认的叫模型链路，包括 4.30 的「运行中追加」：那一步在「要叫模型之前」之前就把话截走了），
        4.30 上另设 agent_stop_requested（_no_follow_up：自带的主动回复、别的插件 request_llm 那条路也不被并进正在跑的那一轮）。
        不 stop_event：记忆 / 统计类插件照样收得到这条（KS8）。来源已经在 _why_block 里按来源表判过，这里 origins=None。
        普通指令不挡（指令自己回的话安静不管、不记数；禁言时发送前那一步照样清）：4.30 上判了不放只设 agent_stop_requested
        （别的插件的指令 yield request_llm 时照样走到等待钩子再判）。放行的那句带 ack 时，4.30 上先等上一轮收尾"""
        if not self._on():
            return
        gk = self._group_key(event)
        if not gk:
            return
        origin = self._origin(event)
        if origin in ("notice", "request", "self"):
            return
        is_cmd = False
        if origin in fk.PERSON_ORIGINS:
            uid = fk.sender_id_of(event)
            if not uid or uid == fk.self_id_of(event):
                return
            is_cmd = self._is_command(event)
        now = time.time()
        why, info = self._why_block(event, gk, now, at="entry")
        if is_cmd:
            if why:
                self._no_follow_up(event, info)
            return
        self._lets(event, gk, info, now)
        if not why:
            await self._wait_prev_turn(event, gk)
            return
        if not fk.gate_in_handler(event, why, plugin=PLUGIN_NAME, origins=None):
            return
        fk.set_extra(event, EXTRA_BLOCKED, why)
        self._no_follow_up(event, info)  # 4.30：别的路（自带的主动回复、别的插件 request_llm）也不让这条被并进正在跑的那一轮
        if self._would_call(event, info):  # 没找它的闲聊不记「今天拦下」（真有别的路去叫模型，要叫模型之前那一道会记）
            self._tally(event, gk, why, info, now)
        self._said_once(gk, why, self._block_line(gk, why, info, now, at="entry"))
        self._react_muted(event, gk, why, info, now)  # 静音中被 @（配置开着才贴，默认关；自己 try 住）

    @staticmethod
    def _would_call(event, info):
        """入口闸门挡下的这一条，本来会不会去叫模型 —— 只给这种记「今天拦下」（groupadmin-11 复查：不然「安静 N 条」、
        面板的「今天拦过的」和最近 10 条就成了这个群的聊天条数，里面还全是没理过它的群友的原话预览）。
        唤醒事件 / 别的插件伪造、发起的一轮 → 会（本来就是冲着叫模型来的）；真人的话：@ 它 / 引用它 / 唤醒词（info["direct"]），
        或者 is_at_or_wake_command 已经是 True（AstrBot 唤醒了、我们替它叫醒了）→ 会；
        没找它的闲聊 → 不会：AstrBot 本来就不叫模型（4.29.4 process_stage/stage.py:66-70 | 4.30 :142-152 看 is_at_or_wake_command）。
        真有别的路去叫模型（自带的主动回复、别的插件 request_llm），要叫模型之前 / 发送前 / 工具那几道会记（同一个事件只记一次）"""
        if (info or {}).get("origin") not in fk.PERSON_ORIGINS:
            return True
        return bool((info or {}).get("direct")) or bool(getattr(event, "is_at_or_wake_command", False))

    def _no_follow_up(self, event, info):
        """4.30（fk.steering_mode == any_sender）：入口闸门判了不放的真人消息、别的插件伪造的消息，再给事件设
        agent_stop_requested=True —— should_call_llm(True) 只挡默认链路；AstrBot 自带的主动回复、别的插件在 handler / 指令里
        yield request_llm 走的是 provider_request 那条路，进 agent 阶段先截追加输入（4.30 internal.py:102-121 → follow_up.py:152-185，
        steer 只比 umo / 权限 / send_to_user / plugins_name），等待钩子要到 prepare_agent_input 才跑：这条会被并进正在跑的那一轮，
        _gate 根本看不到。设了这个键 follow_up.py:164 就不截，这条照常走到等待钩子 → 被 _gate 拦下（这个事件本来也不会再开一轮）。
        不对唤醒事件设（cron / background_task / subagent / plugin_wakeup：internal.py:90-94 对唤醒事件会因为 stop signal 直接
        CancelledError；唤醒事件本来也不截追加输入，:102-104）；兄弟插件自己发起的（ours）也不设。
        4.29.4 不设（它只看正在跑的那个事件上的这个键，跟这条无关）→ 设了没有"""
        try:
            if (info or {}).get("origin") not in fk.PERSON_ORIGINS + ("proactive",):
                return False
            if fk.steering_mode(self.context) != "any_sender":
                return False
            return bool(fk.set_extra(event, STOP_KEY, True))
        except Exception:  # noqa: BLE001  设不上：只靠 should_call_llm 和等待钩子那一道（跟以前一样）
            return False

    # ───────── 4.30：这个会话还有一轮在跑 ─────────
    def _runtimes(self):
        """4.30 的 agent runtime 们（context.agent._runtimes：私有字段，getattr 取）；4.29 没有 context.agent → []"""
        try:
            rts = getattr(getattr(self.context, "agent", None), "_runtimes", None)
            if isinstance(rts, dict):
                return [r for r in rts.values() if r is not None]
            if isinstance(rts, (list, tuple)):
                return [r for r in rts if r is not None]
        except Exception:  # noqa: BLE001
            pass
        return []

    @staticmethod
    def _turn_busy(rts, umo):
        """各个 runtime 的 active_turn(umo) 有一个不是 None → 这个会话还有一轮在跑（基类默认返回 None：拿不到当没有）"""
        for rt in rts:
            fn = getattr(rt, "active_turn", None)
            if not callable(fn):
                continue
            try:
                if fn(umo) is not None:
                    return True
            except Exception:  # noqa: BLE001
                continue
        return False

    async def _wait_prev_turn(self, event, gk=""):
        """4.30（同一个会话里谁的话都会被并进正在跑的那一轮，fk.steering_mode == any_sender）：改状态的那句
        （带 ack，或者「他说的不算」「群管这句没当成命令」），这个会话还有一轮在跑 → 在入口这里最多等 TURN_WAIT_SEC 秒，
        等那一轮收尾再往下走。不然这句会被并进那一轮（并进去的只有原文），给模型的「刚改了什么 / 状态没变」就丢了，
        模型嘴上答应、状态其实没变。只等这一句；4.29（没有 context.agent）不等；拿不到「正在跑」的接口当没有、不等；
        不碰 agent_stop_requested，不停别人那一轮。→ 等了几秒（0 = 没等）"""
        if not (fk.get_extra(event, EXTRA_ACK) or fk.get_extra(event, EXTRA_NOT_ADMIN)
                or fk.get_extra(event, EXTRA_NOT_CMD)):
            return 0.0
        if fk.steering_mode(self.context) != "any_sender":
            return 0.0
        umo, rts = fk.umo_of(event), self._runtimes()
        if not umo or not rts or not self._turn_busy(rts, umo):
            return 0.0
        t0 = time.monotonic()
        done = False
        while time.monotonic() - t0 < TURN_WAIT_SEC:
            await asyncio.sleep(TURN_WAIT_STEP)
            if not self._turn_busy(rts, umo):
                done = True
                break
        waited = time.monotonic() - t0
        self._log(lambda w: f"{w.g(gk)} 改状态的这句等上一轮收尾：等了 {waited:.1f} 秒"
                  + ("" if done else f"（{TURN_WAIT_SEC:g} 秒还没收尾，照常往下走：这句可能被并进那一轮）"),
                  level="info" if done else "warning")
        return waited

    async def _on_message(self, event):
        if not self._on():
            return
        self._ensure_loop()
        raw = self._rawmsg(event)
        if raw is not None and raw.get("post_type") == "notice":
            if raw.get("notice_type") == "group_ban":
                await self._on_ban(event, raw)
            return
        if self._origin(event) not in fk.PERSON_ORIGINS:
            # 定时 / 后台任务的唤醒、子代理交结果、别的插件发起的：文字是 AstrBot / 插件拼的提示，不是谁说的话 ——
            # 不拿来认（4.30 的后台任务唤醒还复制了当初那个人的发送人：发送人是群主也不改状态），也不当「有普通群友说话了」
            return
        gid = str(event.get_group_id() or "")
        if not gid or event.is_private_chat():
            return
        uid, self_id = str(event.get_sender_id() or ""), str(event.get_self_id() or "")
        if not uid or uid == self_id:
            return
        gk, now = self._gk(event), time.time()
        self._saw(gk, uid, self._name_of(event))
        self.seen.saw(gk, str(((self._known.get("groups") or {}).get(gk) or {}).get("name") or ""), now)
        b = self.store.ban(gk, now)
        if b and b["whole"] and self._role(event) == "member":
            # 全员禁言时普通群友说不了话：普通群友说话了 = 全员禁言已经解了（解禁通知漏了也能自己好）。
            # 只认 QQ 真带了 role=member 的（groupadmin-08⑤）：raw 里没带 role（fk.qq_role 回 ''）的可能是群主 / 管理员在说话，不推断
            self.store.lift_ban(gk, whole=True, now=now)
            self._emit(lambda w: f"{w.g(gk)} 有普通群友说话了 → 全员禁言应该已经解了，恢复", gk, now)
            self._save()
        if event.get_extra("handlers_parsed_params"):
            return  # 是指令（/说了算 解除 之类）：不当成在跟它说话
        f = self._flags(event)
        text = self._said_text(f)  # 「/安静点」→「安静点」（1 个字的唤醒前缀去掉；2 个字以上的在名字表里）
        if not text:
            return
        ats = f["at_other"]  # 被 @ 的人的名字：日志里的原话预览把它们打码
        names = self._names(event, gk)
        called = names_called(text, names)
        direct = bool(f["at_me"] or f["quoted_me"] or f["wake"])  # 唤醒词跟 @、引用一样算冲它说（跟拦截那边的口径一致）
        admin, role, rank = self._rank(event)
        hushed = self.store.hushed(gk, uid, now)
        restricted = bool(self.store.mode(gk, now))
        recent = now - self._recent.get((gk, uid), 0) < RECENT_SEC
        v = recognize(
            text,
            admin=admin,
            addressed=direct or called,
            direct=direct,
            at_other=bool(f["at_other"]),
            restricted=restricted,
            recent=recent,
            hushed=bool(hushed),
            names=names,  # v0.1.1：认话前先把它的名字拿掉（「小鱼恢复」）
            custom=self._custom(),  # 群里自己的叫法（没配 = None：跟以前一样）
            others=self._hush_other_on(),  # 群管让它别理 / 又理被 @ 的那个人（C3；关着 = 跟以前一样）
            at_names=f["at_other"],
        )
        name = str(event.get_sender_name() or "")  # 取不到名字就留空：显示时写「某人」（不退回 QQ 号）
        if v.kind is None and v.sure:
            self._not_cmd(event, gk, uid, name, role, v, text)  # 群管冲它说的、认出了说法却不改（说的是别人…）：告诉模型
            return
        span = None
        if not v.sure:
            if not truthy(self.config.get("use_llm"), False):
                why = v.why
                self._log(lambda w: f"{w.g(gk)} {w.who(name, uid)}「{w.t(text, ats)}」{why} → 不改（配置「规则拿不准时问一次模型」关着）")
                self._not_cmd(event, gk, uid, name, role, v, text)
                return
            f["called"] = called or bool(f["wake"])
            f["text"] = text
            res, how, loud = await self._judge(event, gk, uid, name, role, f)
            kind = judge_kind(res, admin=admin, restricted=restricted, hushed=bool(hushed))
            why = v.why
            if res is None:
                # 到上限、熔断着的那几条只记 debug（那件事本身一天只说一行）
                self._log(lambda w: f"{w.g(gk)} {w.who(name, uid)}「{w.t(text, ats)}」规则拿不准（{why}）→ 没问成（{how}）→ 不改",
                          level="info" if loud else "debug")
            else:
                said = judge_text(res)
                self._log(lambda w: f"{w.g(gk)} {w.who(name, uid)}「{w.t(text, ats)}」规则拿不准（{why}）→ 问了模型（{how}）："
                          f"{said} → {kind or '不改'}")
            if not kind:
                self._not_cmd(event, gk, uid, name, role, v, text, judge="fail" if res is None else "no")
                return
            what = {"quiet": "安静", "mute": "静音", "restore": "恢复"}.get((res or {}).get("action"), "安静")
            v, span = Verdict(kind, True, f"模型看了：让它{what}"), judge_span(res)
        targets = list(zip(f["at_other_ids"], f["at_other"])) if v.kind in ("hush_other", "unhush_other") else None
        await self._apply(event, gk, uid, name, role, v, text, now, span, rank, targets=targets)

    def _not_cmd(self, event, gk, uid, name, role, v, text="", judge=""):
        """群管冲它说的这句，认出了让它安静 / 静音 / 恢复的说法（v.words），最后却没改状态（拿不准又没问模型、模型没问成或说不改、
        说的是别人 / 他自己、转述、玩笑、本来就没在安静）→ 事件上记一笔，这一轮给模型的段里写一行「这句没被当成命令，状态没变」
        （groupadmin-C5：不然模型常常嘴上答应「好的我安静」，状态其实没变）。只写事实，不叫它去问。没认出说法的 → 不记"""
        if not getattr(v, "words", None):
            return False
        fk.set_extra(event, EXTRA_NOT_CMD, {"why": str(v.why or ""), "role": role, "name": name, "words": v.words,
                                            "sure": bool(v.sure), "judge": judge})
        if v.sure:  # 拿不准的那几条上面已经记过一行
            why, ats = v.why, self._at_names(event)
            self._log(lambda w: f"{w.g(gk)} {w.who(name, uid)}「{w.t(text, ats)}」{why} → 不改（给模型写一行：这句没被当成命令）",
                      level="debug")
        return True

    def _at_names(self, event):
        """这条里 @ 了的别人的名字（原话预览打码用）；拿不到 → []"""
        try:
            return list(self._flags(event)["at_other"])
        except Exception:  # noqa: BLE001
            return []

    async def _apply(self, event, gk, uid, name, role, v, text, now, span=None, rank=0, *, from_cmd=False, said=None,
                     targets=None):
        """照认出来的改状态（权限已经在认的时候按身份卡过）；这一条带上「刚改了什么」给模型 → ack（没改 → None）。
        from_cmd=True：/说了算 安静|静音 [时长] 走的这里 —— text 是指令后面的时长，said 是存进记录的原话；
        不替 AstrBot 叫醒模型（指令自己回一行）、不发系统提示。ack 里另带 sec（实际多久）、how（时长怎么认的，'' = 用默认）。
        hush_other / unhush_other（群管让它别理 / 又理某个群友）：targets = [(QQ, 名字)]，见 _apply_other"""
        tz = self._tz()
        if span is None:
            span, how = parse_span(text, now, tz)
        else:
            how = "模型认的时长"
        said = text if said is None else said
        kind, ack, fresh = v.kind, None, False
        mid = fk.message_id_of(event)  # 触发它的那条消息（给以后「撤回就撤销」留的口子：现在只存不用）
        if kind == "not_admin":
            what = "恢复" if "恢复" in v.why else ("静音" if "静音" in v.why else "安静")
            allowed = self._allowed_text()
            event.set_extra(EXTRA_NOT_ADMIN, {"what": what, "allowed": allowed})
            self._log(lambda w: f"{w.g(gk)} {w.who(name, uid)} 是{role}，让它{what}不算（只认{allowed}）")
            return None
        if kind in ("hush_other", "unhush_other"):
            return await self._apply_other(event, gk, uid, name, role, rank, kind, targets, said, span, now,
                                           from_cmd=from_cmd, how=how)
        via = "用指令" if from_cmd else ""
        if kind in MODE_NAME:
            sec = clamp_span(
                span,
                self._c("quiet_default_min", 30, 1, 1440) * 60,
                self._c("max_hours", 24, 0.1, 720) * 3600,
            )
            until = now + sec
            old = self.store.mode(gk, now)
            r = self.store.put_mode(gk, kind, until, rank, uid, name, role, said, now, mid=mid)
            base, res, under = r.get("base"), r.get("resident"), r.get("under")
            if r["how"] in ("denied", "kept"):
                # 分高低：身份比他高的人设的那层更严（或者一样、管得更久；常驻档永远「更久」）→ 改不了，模型知道为什么。
                # under：下面还有一层身份比他高、比这一句严的常驻档（上面那层临时的到点就轮到它）：他这句改不松它
                ack = {"kind": r["how"], "want": kind, "base": base, "role": role, "name": name}
                if under:
                    ack["under"] = under
                how_r = r["how"]

                def line(w):
                    if under:
                        return (f"{w.g(gk)} {role}「{w.n(name)}」{via}让它{MODE_NAME[kind]} → 没改：现在是{_by_layer(w, base)}，"
                                f"到点以后回到{_by_layer(w, under)}，他改不松")
                    return (f"{w.g(gk)} {role}「{w.n(name)}」{via}让它{MODE_NAME[kind]} → 没改：现在是{_by_layer(w, base)}"
                            + ("，他改不松" if how_r == "denied" else "，本来就管得更久"))
            else:
                rec = r.get("rec") or {}
                if under and rec.get("until"):  # 常驻档比这一句严：这一层夹到上面那几层临时层到点为止（put_mode 改过 until）
                    until = float(rec["until"])
                    sec = max(0.0, until - now)
                ack = {"kind": kind, "until": until, "role": role, "name": name, "base": base, "sec": sec, "how": how,
                       "resident": res}
                back = base or res

                def line(w):
                    return (
                        f"{w.g(gk)} {role}「{w.n(name)}」{via}让它{MODE_NAME[kind]} → 到 {hhmm(until, now, tz)}（{span_text(sec)}"
                        + (f"，按「{how}」" if how else "，没说多久用默认")
                        + "）"
                        + (f"；原来是{'常驻' if old.get('resident') else ''}「{MODE_NAME[old['mode']]}」" if old else "")
                        + (f"；到点回到{_by_layer(w, back)}" if back else "")
                    )
        elif kind == "restore":
            r = self.store.clear_mode(gk, rank, now)
            if r["how"] == "none":  # 认的时候还在安静、这会儿已经没了（刚到点 / 刚被撤）：状态没变
                if not from_cmd:
                    self._not_cmd(event, gk, uid, name, role, Verdict(None, True, "这个群本来就没在安静", "restore"), text)
                return None
            old, base = r.get("old") or {}, r.get("now")
            how_r = r["how"]
            if how_r == "resident":
                # 只剩常驻档：「可以说话了」只撤临时层 —— 状态没变，模型那边写明（不然它会嘴上答应）
                ack = {"kind": "resident", "base": old, "role": role, "name": name}
            elif how_r == "denied":
                ack = {"kind": "denied", "want": "restore", "base": old, "role": role, "name": name}
            elif how_r == "partial":
                ack = {"kind": "partial", "old": old.get("mode"), "base": base, "role": role, "name": name}
            else:
                ack = {"kind": "restore", "old": old.get("mode"), "role": role, "name": name}

            def line(w):
                head = f"{w.g(gk)} {role}「{w.n(name)}」让它恢复 → "
                if how_r == "resident":
                    return head + f"没改：这个群是{_by_layer(w, old)}，「可以说话了」只撤临时的（要撤：/说了算 常驻 取消）"
                if how_r == "denied":
                    return (head + f"没改：「{MODE_NAME[old['mode']]}」是{old.get('role')}「{w.n(old.get('name'))}」设的，"
                            f"{role}撤不掉")
                if how_r == "partial":
                    return head + f"撤了上面那层「{MODE_NAME[old['mode']]}」，回到{_by_layer(w, base)}"
                return head + f"撤了「{MODE_NAME[old['mode']]}」"
        elif kind == "self_off":
            sec = clamp_span(span, self._c("hush_hours", 24, 0.1, 168) * 3600, HUSH_MAX_SEC)
            until = now + sec
            fresh = not self.store.hushed(gk, uid, now)  # 这一条才设上的（系统提示判放不放时不算它自己刚设的「别接他」）
            self.store.set_hush(gk, uid, until, name, said, now, mid=mid)
            ack = {"kind": "self_off", "until": until, "name": name}

            def line(w):
                return f"{w.g(gk)}{w.who(name, uid)} 说别接他的话 → 他没 @ 它的话不主动接，到 {hhmm(until, now, tz)}"
        elif kind == "self_on":
            if not self.store.clear_hush(gk, uid):
                return None
            ack = {"kind": "self_on", "name": name}

            def line(w):
                return f"{w.g(gk)}{w.who(name, uid)} 说可以理他了 → 撤了「别接我的话」"
        else:
            return None
        event.set_extra(EXTRA_ACK, ack)
        self._emit(line, gk, now)
        self._save()
        if kind == "mute" and ack["kind"] == "mute" and truthy(self.config.get("stop_inflight_on_mute"), False):
            self._stop_inflight(event, gk)  # 静音设成了（换掉 / 加在上面），配置开着：叫停这个会话正在生成的回复
        if kind == "restore" and ack["kind"] in ("restore", "partial"):
            self._angel_after_restore(event, gk, now, later=not from_cmd)  # 群管真恢复了：顺手清天使之心的静默（C1，自己 try 住）
        if from_cmd:
            return ack  # 指令自己回一行：不替 AstrBot 叫醒模型、不发系统提示、不贴表情
        if ack["kind"] in REACT_KINDS:
            self._react_change(event, gk, uid, ack["kind"], now)  # 真改了状态：在这条上贴个表情当回执（05，自己 try 住）
        if kind in ("quiet", "mute", "restore", "self_on") and not event.is_at_or_wake_command:
            # 只叫了它名字（没 @）：AstrBot 不会自己叫醒它 → 叫醒，让模型自己回这一句（「别接我的话」不叫醒：人家不想被接话）。
            # 别的插件已经挡了这条的默认回复（认 AI 认出是别人家的机器人之类）→ 不替它叫醒
            if fk.default_llm_blocked(event):
                self._log(lambda w: f"{w.g(gk)} 别的插件已经挡了这条的默认回复 → 不替它叫醒（状态照改）")
            else:
                event.is_at_or_wake_command = True
        if truthy(self.config.get("notice"), False) and ack["kind"] not in ("denied", "kept"):
            # 群友说「别接我的话」：这一条自己刚设的「别接他」不算（不然不 @ 的那两条路 —— 它刚回过他、叫名字 —— 系统提示永远发不出去）；
            # 他之前就说过的照算
            skip = ack["kind"] == "self_off" and fresh
            if not self._decide(event, gk, ack["kind"], time.time(), skip_hush=skip)[0]:
                # 这一条本身不让它开口（静音 / 安静 / 禁言着）：插件自己的系统提示也不发，不然谁都能拿这几句让它在群里说话
                return ack
            # 发到群里的：名字打码（群里的人看得到是谁说的；截图外传不带名字），「AstrBot 管理员」写成「管理员」
            text_n = notice(ack["kind"], now, tz, until=ack.get("until", 0), role=role, name=name, target=name, show=self._pv)
            if text_n:
                try:
                    await self.context.send_message(event.unified_msg_origin, MessageChain().message(text_n))
                except Exception as e:
                    self._warn(f"系统提示没发出去：{e!r}")
        return ack

    async def _target_role(self, event, tuid):
        """被「别理」的那个人的身份 → "astrbot" / "owner" / "admin" / "member" / ""（查不到）。
        AstrBot 管理员看这个会话生效的配置里的 admins_id；群身份用 fk.RoleCache 查 get_group_member_info（no_cache：
        刚升的管理员也认得出）。查不到 → ''：调用的地方就不设（默认安全）"""
        try:
            cfg = self.context.get_config(umo=fk.umo_of(event)) or {}
            admins = {str(x).strip() for x in (cfg.get("admins_id") or [])}
        except Exception:  # noqa: BLE001
            admins = set()
        if fk.norm_id(tuid) in admins:
            return "astrbot"
        bot = getattr(event, "bot", None)
        if bot is None:
            return ""
        try:
            return str(await self._roles.get(bot, event.get_group_id(), tuid, self_id=fk.self_id_of(event), no_cache=True)
                       or "")
        except Exception:  # noqa: BLE001
            return ""

    async def _member_name(self, event, uid):
        """他在这个群的名片 / 昵称（指令里只写了 QQ 号、人#xxxx、这次运行没见他说过话时补名字用；fk.RoleCache 只给身份）。
        查不到 → ''（显示「某人」，不退回 QQ 号）"""
        bot = getattr(event, "bot", None)
        if bot is None:
            return ""
        try:
            d = await fk.call_onebot(bot, "get_group_member_info", self_id=fk.self_id_of(event), timeout=5,
                                     group_id=int(event.get_group_id()), user_id=int(uid), no_cache=False)
        except Exception:  # noqa: BLE001
            return ""
        d = d if isinstance(d, dict) else {}
        return str(d.get("card") or d.get("nickname") or "")[:24]

    async def _apply_other(self, event, gk, uid, name, role, rank, kind, targets, said, span, now, *, from_cmd=False,
                           how=""):
        """群管让它别理 / 又理某个群友（groupadmin-C3）。targets：[(QQ, 名字)]（认话 = 这条里 @ 的人；指令 = 指的那个人）。
        要正好一个目标（不算它自己、不算说话的人本人）。
        别理：不对群主 / 群管理员 / AstrBot 管理员用，查不到身份就不设；默认 hush_other_min 分钟，最长 hush_hours；
        身份比他高的人已经设了的不动。又理：身份不比设的人低才撤得掉。被针对的人不收任何提示（不发系统提示）。
        → ack（认话时什么都没做、也没什么可告诉模型的 → None；指令 from_cmd=True 一律回 ack，how 里写结果）"""
        tz, via = self._tz(), ("用指令" if from_cmd else "")
        sid, seen, tg = fk.self_id_of(event), set(), []
        for q, n in targets or ():
            q = fk.norm_id(q)
            if not q or q in seen or q == sid or q == str(uid):
                continue
            seen.add(q)
            tg.append((q, "" if str(n or "") == "某人" else str(n or "")))
        base = {"kind": kind, "role": role, "name": name}
        if len(tg) != 1:
            why = "@ 了不止一个人（拿不准是谁）" if len(tg) > 1 else "@ 的是它自己或者说话的人"
            if from_cmd:
                return dict(base, how="many" if len(tg) > 1 else "self")
            self._not_cmd(event, gk, uid, name, role, Verdict(None, True, why, kind), said)
            return None
        tuid, tname = tg[0]
        if kind == "unhush_other":
            r = self.store.clear_ignore(gk, tuid, rank, now)
            old = r.get("old") or {}
            tname = tname or str(old.get("name") or "")
            if r["how"] == "none":
                return dict(base, how="none", target=tname, target_uid=tuid) if from_cmd else None
            ack = dict(base, how=r["how"], target=tname, target_uid=tuid, old=old)
            how_r = r["how"]

            def line(w):
                head = f"{w.g(gk)} {role}「{w.n(name)}」{via}让它又理{w.who(tname, tuid)} → "
                if how_r == "denied":
                    return head + f"没改：「别理他」是{old.get('role')}「{w.n(old.get('by_name'))}」设的，{role}撤不掉"
                return head + "撤了「别理他」"
        else:
            trole = await self._target_role(event, tuid)
            if trole in ROLE_TARGET:
                ack = dict(base, how="protected", target=tname, target_uid=tuid, target_role=ROLE_TARGET[trole])
                label = ROLE_TARGET[trole]

                def line(w):
                    return (f"{w.g(gk)} {role}「{w.n(name)}」{via}让它别理{w.who(tname, tuid)} → 没设：他是{label}"
                            "（不对群主 / 群管理员 / AstrBot 管理员用）")
            elif trole != "member":
                ack = dict(base, how="unknown", target=tname, target_uid=tuid)

                def line(w):
                    return f"{w.g(gk)} {role}「{w.n(name)}」{via}让它别理{w.who(tname, tuid)} → 没设：查不到他在群里的身份（默认不设）"
            else:
                tname = tname or self._name_hint(gk, tuid) or await self._member_name(event, tuid)
                sec = clamp_span(span, self._hush_other_sec(), self._c("hush_hours", 24, 0.1, 168) * 3600)
                until = now + sec
                r = self.store.set_ignore(gk, tuid, until, rank, uid, name, role, tname, said, now, mid=fk.message_id_of(event))
                old, how_r = r.get("old") or {}, r["how"]
                ack = dict(base, how=how_r, until=until, sec=sec, target=tname, target_uid=tuid, old=old, span_how=how)

                def line(w):
                    head = f"{w.g(gk)} {role}「{w.n(name)}」{via}让它别理{w.who(tname, tuid)} → "
                    if how_r == "kept":
                        return (head + f"没改：{old.get('role')}「{w.n(old.get('by_name'))}」已经设了（到 "
                                f"{hhmm(old.get('until'), now, tz)}），身份比他高")
                    return (head + f"他的话（@ 它也算）不交给模型，到 {hhmm(until, now, tz)}（{span_text(sec)}"
                            + (f"，按「{how}」" if how else "，没说多久用默认") + "）")
        event.set_extra(EXTRA_ACK, ack)
        self._emit(line, gk, now)
        self._save()
        done = ack.get("how") in (("set", "replaced") if kind == "hush_other" else ("cleared",))
        if done and not from_cmd:
            self._react_change(event, gk, uid, kind, now)  # 真设上 / 撤掉了：在群管这条上贴个表情（05；指令自己回一行，不贴）
        return ack

    # ───────── 贴表情回执（groupadmin-05）─────────
    @staticmethod
    def _react_target(event):
        """能贴表情的那条消息 → (bot, message_id, 机器人号)；不是 QQ（aiocqhttp）、拿不到 bot / 消息 id → None"""
        if fk.platform_name(event) != "aiocqhttp":
            return None
        bot = getattr(event, "bot", None)
        if bot is None or not callable(getattr(bot, "call_action", None)):
            return None
        mid = fk.message_id_of(event)
        if not mid:
            return None
        return bot, mid, fk.self_id_of(event)

    @staticmethod
    def _emoji(x, default):
        """配置里的表情编号 → int（写坏了、0 → 默认）"""
        try:
            n = int(x)
        except (TypeError, ValueError, OverflowError):
            return int(default)
        return n if n > 0 else int(default)

    def _react_change(self, event, gk, uid, kind, now):
        """认话那一路真改了状态（_apply：set / stack / restore / partial / self_off / self_on；_apply_other：别理 / 又理设成了）
        → 在这条消息上贴个表情当回执（配置 react_on_change，默认开；贴 react_emoji_id，默认 124），不发文字、不调模型。
        不贴：没改成的（调用的地方就不叫）、指令（指令自己回一行）、被禁言的群、不是 QQ 的平台；
        群友自己的「别接我的话 / 可以理我了」跟系统提示同一个判断（_decide，他刚设的「别接他」不算）：这一条本身不让它开口
        （静音、安静时没 @ 它）、他是群管让它别理的人（C3：被针对的人不收任何提示）→ 不贴（复查：安静 / 静音期间群友不能靠
        这两句让插件有动静）；贴的话每人 10 分钟最多一次。后台去贴，贴不上只记 debug、不重试 → 叫没叫人去贴"""
        try:
            if not truthy(self.config.get("react_on_change"), True):
                return False
            if self.store.ban(gk, now):
                return False  # 被禁言着：贴了也贴不上，还白调一次
            target = self._react_target(event)
            if target is None:
                return False
            if kind in REACT_SELF:
                if not self._decide(event, gk, kind, now, skip_hush=True)[0]:
                    self._log(lambda w: f"{w.g(gk)} {w.u(uid)} 的「{REACT_WHAT.get(kind, '')}」：这一条本身不让它开口"
                              "（静音 / 安静时没 @ 它 / 群管让它别理他）→ 不贴表情", level="debug")
                    return False
                k = f"self|{self._log_key(gk)}|{self.masker.key('u', uid)}"
                last = self._react_at.get(k)
                if last is not None and now - last < REACT_SELF_GAP:
                    self._log(lambda w: f"{w.g(gk)} {w.u(uid)} 又切了一次「别接我的话」：{REACT_SELF_GAP // 60} 分钟内贴过表情了，这次不贴",
                              level="debug")
                    return False
                self._react_at[k] = now
                _trim(self._react_at, CACHE_MAX, lambda t: t)
            if not fk.once(event, "groupadmin_react"):
                return False
            eid = self._emoji(self._c("react_emoji_id", REACT_EMOJI, 0, REACT_EMOJI_MAX), REACT_EMOJI)
            return self._spawn(self._react_call(target, gk, eid, kind)) is not None
        except Exception as e:  # noqa: BLE001  贴表情出错不能连累改状态
            self._warn(f"贴表情出错（状态照改）：{e!r}")
            return False

    def _react_muted(self, event, gk, why, info, now):
        """静音中普通群友冲它说（@ / 引用 / 唤醒词），入口闸门挡下了：配置 react_when_muted_at 开着（默认关）就在他那条上贴个表情
        （react_muted_emoji_id，默认 33），让他知道它在静音、不是坏了。每人每段静音最多一次（同一层静音按它是几点、谁设的认）。
        被禁言、群管让它别理的人（原因不是「静音」）不贴；这一条已经贴过（他刚说了「别接我的话」）不再贴 → 叫没叫人去贴"""
        try:
            if why != "静音" or not truthy(self.config.get("react_when_muted_at"), False):
                return False
            if info.get("origin") not in fk.PERSON_ORIGINS or info.get("ban"):
                return False
            f = self._flags(event)
            if not (f["at_me"] or f["quoted_me"] or f["wake"]):
                return False
            target = self._react_target(event)
            if target is None:
                return False
            m = info.get("mode") or {}
            k = f"muted|{self._log_key(gk)}|{self.masker.key('u', info.get('uid'))}|{m.get('t')}|{m.get('rank')}"
            if k in self._react_at or not fk.once(event, "groupadmin_react"):
                return False
            self._react_at[k] = now
            _trim(self._react_at, CACHE_MAX, lambda t: t)
            eid = self._emoji(self._c("react_muted_emoji_id", REACT_MUTED_EMOJI, 0, REACT_EMOJI_MAX), REACT_MUTED_EMOJI)
            return self._spawn(self._react_call(target, gk, eid, "muted")) is not None
        except Exception as e:  # noqa: BLE001
            self._warn(f"贴表情出错（这条照常）：{e!r}")
            return False

    async def _react_call(self, target, gk, eid, why=""):
        """贴表情：OneBot set_msg_emoji_like（message_id = 这条，emoji_id = 编号；带上机器人号：一个适配器连着几个号时才带）
        → 贴上了没有。贴不上（协议端不支持、被风控、超时）只记 debug、不重试；同一个号连着 REACT_FAILS 次贴不上 → 先停 REACT_PAUSE 秒"""
        bot, mid, sid = target
        ak = f"{str(gk).partition(':')[0]}:{fk.norm_id(sid)}"
        now = time.time()
        st = self._react_fail.get(ak) or [0, 0.0]
        if st[1] > now:
            return False
        try:
            await fk.call_onebot(bot, "set_msg_emoji_like", self_id=sid, timeout=REACT_TIMEOUT,
                                 message_id=int(mid) if mid.isdigit() else mid, emoji_id=str(eid), set=True)
        except asyncio.CancelledError:
            raise
        except Exception as e:  # noqa: BLE001
            n = int(st[0]) + 1
            self._react_fail[ak] = [n, now + REACT_PAUSE if n >= REACT_FAILS else 0.0]
            _trim(self._react_fail, CACHE_MAX, lambda v: v[1])
            self._react_stat["fail"] += 1
            self._react_stat["last_err"] = type(e).__name__
            stop = (f"；连着 {n} 次了，这个号先停 {REACT_PAUSE // 60} 分钟（协议端可能不支持 set_msg_emoji_like）"
                    if n >= REACT_FAILS else "")
            what = REACT_WHAT.get(why, "改了状态")
            self._log(lambda w: f"{w.g(gk)} 贴表情没贴上（「{what}」那条，{type(e).__name__}）{stop}", level="debug")
            return False
        self._react_fail.pop(ak, None)
        self._react_stat["ok"] += 1
        return True

    # ───────── 跟天使之心一起装：群管真恢复了，顺手清它的静默（groupadmin-C1）─────────
    def _angel(self):
        """装了、开着的天使之心（插件实例）；没装 / 没开 → None"""
        return self._peer(ANGEL_HEART)

    @staticmethod
    def _outline(event):
        try:
            return str(event.get_message_outline() or "")
        except Exception:  # noqa: BLE001
            return ""

    def _angel_on(self):
        """「群管恢复时顺手清天使之心的静默」开着没有（配置 angel_clear_on_restore，默认开；关了就一点不碰它）"""
        return truthy(self.config.get("angel_clear_on_restore"), True)

    @staticmethod
    def _angel_chats(gk, event=None):
        """群管恢复时清天使之心的哪几个会话（core/angel_mute.restore_chats）：本群共享的那个「平台:GroupMessage:群号」，
        有事件时再加上恢复的那个人自己的隔离会话（开了会话隔离：「平台:GroupMessage:QQ号_群号」）。别的群友自己说掌嘴词静的
        是他自己那一份（他自己选的「别理我」）：不替群管去改（统一做法一.4、一.6）。面板这种没有事件的只清共享那份"""
        pid, _, gid = str(gk).partition(":")
        try:
            umo = fk.umo_of(event) if event is not None else ""
        except Exception:  # noqa: BLE001
            umo = ""
        return restore_chats(pid, gid, umo)

    def _clear_angel(self, gk, now=None, *, since=None, why="", event=None, chats=None):
        """清掉天使之心在这个群的静默（core/angel_mute.clear_silence，只清不设）→ 清了几个。只清 _angel_chats 给的那几个会话
        （chats 直接给了就用它：「过一拍」那两次沿用当时算好的）；配置 angel_clear_on_restore 关着 → 不碰。
        清了才记一笔（打码）；since 给了 = 「过一拍」那一次（只清那句之后几秒内新出现的）"""
        try:
            if not self._angel_on():
                return 0
            star = self._angel()
            if star is None:
                return 0
            now = time.time() if now is None else now
            pid, _, gid = str(gk).partition(":")
            if chats is None:
                chats = self._angel_chats(gk, event)
            n = clear_silence(star, pid, gid, since=since, window=ANGEL_WINDOW, now=now, chats=chats)
        except Exception as e:  # noqa: BLE001  清不了就算了：我们这边的状态照常
            self._warn(f"清天使之心的静默出错（我们这边照常）：{e!r}")
            return 0
        if n:
            tail = "（它处理这句时又静了：只清这句之后几秒内新出现的）" if since is not None else ""
            self._emit(lambda w: f"{w.g(gk)} {why} → 顺手清了天使之心在本群的静默（{n} 个会话）{tail}", gk, now)
            self._save()
        return n

    async def _clear_angel_later(self, gk, since, chats=None):
        """过一拍（ANGEL_LATER：1.5 秒、4 秒后）各清一次：天使之心排在我们后面处理群管恢复的那句，这句里有它的掌嘴词时它又静了。
        只看当时那几个会话（共享的 + 恢复的那个人自己的），别人这几秒里新说的掌嘴不碰"""
        t0 = time.monotonic()
        for t in ANGEL_LATER:
            await asyncio.sleep(max(0.0, float(t) - (time.monotonic() - t0)))
            if self._closed:
                return
            self._clear_angel(gk, time.time(), since=since, why="群管恢复的那句里有天使之心的掌嘴词", chats=chats)

    def _angel_after_restore(self, event, gk, now, later=True):
        """群管的恢复真生效了（认出来的恢复 / partial）→ 顺手清掉天使之心在这个群的静默（groupadmin-C1：不然它那层还在，
        之后 10 分钟谁 @ 都不回，群主会以为我们坏了）。只清本群共享的那个会话 + 恢复的那个人自己的隔离会话（_angel_chats）。
        先清一次（它排在我们后面处理这一条：老的静默清了，它才不会把这句也吞掉）；
        later 且这句里有它的掌嘴词（「不用再闭嘴了」也算；读不到掌嘴词也当有）→ 过一拍再清两次。
        只清不设、不改它的配置、不拦它自己的掌嘴；配置 angel_clear_on_restore 关着 / 没装 / 没开 / 结构对不上 → 什么都不做 → 现在清了几个"""
        try:
            if not self._angel_on():
                return 0
            star = self._angel()
            if star is None:
                return 0
            chats = self._angel_chats(gk, event)
            n = self._clear_angel(gk, now, why="群管恢复了", chats=chats)
            if later:
                words = slap_words(star, fk.umo_of(event))
                if words is None or slap_hit(words, self._text_of(event), self._outline(event)):
                    self._spawn(self._clear_angel_later(gk, now, chats))
            return n
        except Exception as e:  # noqa: BLE001
            self._warn(f"清天使之心的静默出错（这条照常）：{e!r}")
            return 0

    async def _judge(self, event, gk, uid, name, role, f):
        """规则拿不准：问一次模型 → (结果 / None, 怎么问的或者为什么没问成, 这一条要不要照常记日志)。
        防刷（跟花费名额无关，都留着）：同一句 10 分钟内不重复问（没问成的过 1 分钟可以再问）、每个群每小时最多 JUDGE_PER_HOUR 次"""
        now = time.time()
        key = (gk, uid, f["text"][:80])
        if now - self._judged.get(key, 0) < 600:
            return None, "同一句刚问过", True
        rate = [t for t in self._judge_rate.get(gk, []) if now - t < 3600]
        if len(rate) >= JUDGE_PER_HOUR:
            self._judge_rate[gk] = rate
            return None, f"这个群这一小时已经问了 {JUDGE_PER_HOUR} 次", True
        self._judge_rate[gk] = rate + [now]
        _trim(self._judge_rate, CACHE_MAX, lambda v: max(v) if v else 0.0)
        self._judged[key] = now
        if len(self._judged) > 500:
            for k in sorted(self._judged, key=self._judged.get)[:200]:
                self._judged.pop(k, None)
        try:
            res, how, loud = await self._ask_model(event, gk, name, role, f)
        except Exception as e:  # noqa: BLE001
            self._warn(f"问模型出错：{e!r}")
            res, how, loud = None, "出错了", True
        if res is None and key in self._judged:
            # v0.1.1：没问成（超时 / 报错 / 回的看不懂）不算问过：同一句过 1 分钟可以再问（以前 10 分钟内不再问）。
            # 每小时的名额照占，模型挂着的时候不会被刷
            self._judged[key] = now - 540
        return res, how, loud

    # ───────── 问模型：花费账本（统一做法一.3）─────────
    def _judge_cap(self, chat=False):
        """每天最多问几次（judge_daily_max；0 = 不问）。chat=True：退到对话模型的那一路，这项没改过（还是默认 100）就按 30"""
        n = int(self._c("judge_daily_max", JUDGE_DAILY_DEFAULT, 0, JUDGE_DAILY_MAX))
        if chat and n == JUDGE_DAILY_DEFAULT:
            return JUDGE_DAILY_CHAT
        return n

    def _judge_timeout(self):
        """问一次最多等几秒（judge_timeout_sec，夹在 3～20；写坏了用 8）"""
        lo, d, hi = JUDGE_TIMEOUT
        return int(round(self._c("judge_timeout_sec", d, lo, hi)))

    def _brk_fail(self, route, now):
        """这一路又没问成：记一次（落盘）；连续 BRK_FAILS 次 → 停 BRK_OFF_SEC 秒，日志一天说一次"""
        opened = self._brk.fail(route, now)
        self._mark_js("brk", self._brk.dump())
        if opened:
            until = self._brk.open_until(route, now)
            line = (f"{'决策模型' if route == 'decision' else '问模型'}连续 {self._brk.fails_of(route, now)} 次没问成 → "
                    f"先停 {BRK_OFF_SEC // 60} 分钟（到 {hhmm(until, now, self._tz())}），"
                    + ("这期间直接问对话模型" if route == "decision" else "这期间拿不准的都不改")
                    + "；没问成的不占每天的名额")
            if not self._once_a_day("brk:" + route, line, now, level="warning"):
                self._log(line, level="debug")

    def _brk_ok(self, route):
        if self._brk.fails_of(route) or self._brk.open_until(route, time.time()):
            was = self._brk.ok(route)
            self._mark_js("brk", self._brk.dump())
            if was:
                self._log(f"{'决策模型' if route == 'decision' else '问模型'}又问成了 → 连续失败清零")

    async def _ask_model(self, event, gk, name, role, f):
        """拿不准的这一句问一次模型 → (结果 / None, 怎么问的或为什么没问成, 这一条要不要照常记日志)。
        开关（use_llm，默认关）调用的地方看过了。然后照统一做法一.3：
          每日上限 judge_daily_max（账本落盘、按 AstrBot 的时区分天；先占名额再调，并发也不超；失败不扣）→ 熔断（落盘）→ 选模型：
          judge_provider_id 填了 → 就用它；留空 → AstrBot 的决策模型（4.29.4 起才有，getattr 取）→ 没有 / 没配 / 出错 →
          这个群的对话模型（这一路的上限没改过就按 30 次）。整次最多等 judge_timeout_sec 秒"""
        t0, m0 = time.time(), time.monotonic()  # 账本按 time.time 分天；剩几秒按 monotonic 算（系统时间被校准也不乱）
        budget = self._judge_timeout()
        scope = self._log_key(gk)  # masker.key("g", 群号)：不撞、没有数字
        cap = self._judge_cap()
        if cap <= 0:
            return None, "每天最多问 0 次（配置）", False
        if self.ledger.used(JUDGE, now=t0) >= cap:
            self._once_a_day("cap", f"今天问模型的 {cap} 次用完了：今天剩下拿不准的都不改（第二天按 AstrBot 的时区清零）", t0)
            return None, "今天的次数用完了", False
        pid = str(self.config.get("judge_provider_id") or "").strip()
        if pid:
            return await self._ask_llm(pid, "指定的模型", cap, scope, name, role, f, budget)
        res, why = await self._ask_decision(scope, cap, name, role, f, budget)
        if res is not None:
            return res, "决策模型", True
        left = budget - (time.monotonic() - m0)
        if left < JUDGE_MIN_LEFT:
            return None, f"决策模型：{why}；来不及再问对话模型", True
        try:
            cpid = str(await self.context.get_current_chat_provider_id(event.unified_msg_origin) or "")
        except Exception:  # noqa: BLE001  这个群没有对话模型
            cpid = ""
        if not cpid:
            return None, f"决策模型：{why}；这个群也没有对话模型", True
        cap2 = self._judge_cap(chat=True)
        self._once_a_day("chat", f"拿不准时改问这个群的对话模型（决策模型：{why}）：对话模型往往最贵，"
                                 f"这一路每天最多 {cap2} 次；想省钱就在配置里给「拿不准时问哪个模型」选个便宜的", t0)
        if cap2 < cap and self.ledger.used(JUDGE, now=time.time()) >= cap2:
            self._once_a_day("cap_chat", f"今天问对话模型的 {cap2} 次用完了：今天剩下拿不准的都不改", t0)
            return None, "今天问对话模型的次数用完了", False
        return await self._ask_llm(cpid, "对话模型", cap2, scope, name, role, f, left)

    async def _ask_decision(self, scope, cap, name, role, f, budget):
        """问 AstrBot 的决策模型（fk.ask_choice）→ (结果 / None, 没问成的原因)。
        它只回选项和概率：选项当 action、概率 ×100 当 confidence、target 当 me，时长交给 _apply 里的 parse_span 认。
        拿不到 token 数：账本只记次数。没接口（4.29.0～4.29.3）、没配（fishkit 10 分钟内不再试）都不占名额"""
        now = time.time()
        if not fk.has_decision(self.context):
            return None, "这个 AstrBot 没有决策模型"
        off = self._brk.open_until("decision", now)
        if off:
            return None, f"连续出错，停到 {hhmm(off, now, self._tz())}"
        q, criteria, state = decision_question(name, role, f["text"], f)
        tap = _LedgerTap(self.ledger, count_only=True)
        try:
            choice, info, why = await fk.ask_choice(
                self.context, q, criteria, ledger=tap, daily_max=cap, state=state, timeout=budget,
                feature=JUDGE, hourly_max=0, scope=scope,
            )
        except Exception as e:  # noqa: BLE001  fishkit 不该抛；万一
            choice, info, why = None, {}, f"出错：{type(e).__name__}"
        info = info if isinstance(info, dict) else {}
        res = decision_result(choice, info.get("probability"), info.get("confidence")) if choice is not None else None
        if res is not None:
            self._brk_ok("decision")
            return res, ""
        if tap.stuck():  # 真调到了、没答上来（超时 / 出错）：不扣名额（失败次数账本照记）；退回占名额的那一天
            self.ledger.refund(JUDGE, scope=scope, now=now)
            self._brk_fail("decision", now)
        return None, str(why or "没答上来")

    async def _ask_llm(self, pid, how, cap, scope, name, role, f, timeout):
        """问对话模型 / 指定的模型（fk.guarded_llm：先占名额、超时、记 token）→ (结果 / None, 怎么问的 / 原因, 要不要照常记日志)。
        超时、出错、回的是报错（role=err）：退回名额、记一次失败（熔断）；回的看不懂：名额照扣（真花了 token），也记一次失败"""
        now = time.time()
        off = self._brk.open_until("llm", now)
        if off:
            return None, f"连续没问成，停到 {hhmm(off, now, self._tz())}", False
        tap = _LedgerTap(self.ledger)
        try:
            resp, why = await fk.guarded_llm(
                self.context, provider_id=pid, prompt=judge_body(name, role, f["text"], f), system_prompt=JUDGE_SYSTEM,
                ledger=tap, daily_max=cap, feature=JUDGE, hourly_max=0, scope=scope, timeout=max(1.0, float(timeout)),
            )
        except Exception as e:  # noqa: BLE001  fishkit 不该抛；万一
            resp, why = None, f"出错：{type(e).__name__}"
        if resp is not None and str(getattr(resp, "role", "") or "") == "err":
            resp, why = None, "回的是报错"
        if resp is None:
            if tap.stuck():  # 退回占名额的那一天（跨了半夜也不退错天）
                self.ledger.refund(JUDGE, scope=scope, now=now)
                self._brk_fail("llm", now)
            return None, f"{how}{why}", True
        res = parse_judge(getattr(resp, "completion_text", "") or "")
        if res is None:
            self._brk_fail("llm", now)
            return None, f"{how}回的看不懂", True
        self._brk_ok("llm")
        return res, how, True

    def _judge_view(self, now=None):
        """「拿不准时问模型」这一路今天花了多少、停没停（面板花费页 / 体检用；只有数字，没有原话）。
        决策模型那一路拿不到 token 数：只记次数。钱按 price_miss / price_hit / price_out 折（美元 / 百万 token）"""
        now = time.time() if now is None else now
        st = self.ledger.stats(now=now)
        b = (st.get("by") or {}).get(JUDGE) or {}
        tok = {k: int(b.get(k, 0) or 0) for k in ("in", "hit", "out")}
        usd = (tok["in"] * self._c("price_miss", 0.15, 0, 1000) + tok["hit"] * self._c("price_hit", 0.003, 0, 1000)
               + tok["out"] * self._c("price_out", 0.6, 0, 1000)) / 1e6
        pid = str(self.config.get("judge_provider_id") or "").strip()
        off, doff, tz = self._brk.open_until("llm", now), self._brk.open_until("decision", now), self._tz()
        return {
            "on": truthy(self.config.get("use_llm"), False),
            "route": "指定的模型" if pid else "先用 AstrBot 的决策模型，没配再用这个群的对话模型",
            "provider": fk.clip(pid, 40) if pid else "",
            "decision_api": fk.has_decision(self.context),
            "today": int(b.get("calls", 0) or 0),
            "max": self._judge_cap(),
            "max_chat": self._judge_cap(chat=True),
            "fail": int(b.get("fail", 0) or 0),
            "decision_calls": int(((st.get("models") or {}).get("decision") or {}).get("calls", 0) or 0),
            "tokens": tok,
            "usd": round(usd, 6),
            "timeout": self._judge_timeout(),
            "off_until": off,
            "off_until_text": hhmm(off, now, tz) if off else "",
            "decision_off_until": doff,
            "decision_off_until_text": hhmm(doff, now, tz) if doff else "",
        }

    async def _on_ban(self, event, raw):
        """QQ 的禁言 / 解禁通知：只管它自己被禁言、全员禁言（它是群主 / 管理时全员禁言管不到它）"""
        gid = str(raw.get("group_id") or "")
        if not gid:
            return
        self_id = str(raw.get("self_id") or event.get_self_id() or "")
        target = str(raw.get("user_id") if raw.get("user_id") is not None else "")
        whole = target in ("0", "")
        if not whole and target != self_id:
            return
        gk, now = f"{event.get_platform_id()}:{gid}", time.time()
        op = str(raw.get("operator_id") or "")
        sub = str(raw.get("sub_type") or "")
        try:
            dur = int(float(raw.get("duration") or 0))
        except (TypeError, ValueError):
            dur = 0
        if sub == "ban":
            if whole:
                role = await self._my_role(event, gid)
                if role in ("owner", "admin"):
                    self._log(lambda w: f"{w.g(gk)} 全员禁言了，它是{ROLE_NAME.get(role)}，管不到它 → 照常")
                    return
                self.store.set_ban(gk, True, 0, op, now)
                what = "全员禁言了 → 它什么都不发，等解除（最多当它禁 24 小时）"
            elif dur > 0:
                self.store.set_ban(gk, False, now + max(60, dur), op, now)
                what = f"它被禁言了 {span_text(max(60, dur))} → 到 {hhmm(now + max(60, dur), now, self._tz())} 之前什么都不发"
            else:
                # 通知没带时长：不瞎猜（以前按 30 天算），去查它自己的 shut_up_timestamp
                shut = await self._query_shut(getattr(event, "bot", None), gid, event.get_self_id())
                if shut is None:
                    self.store.set_ban(gk, False, now + UNKNOWN_BAN_SEC, op, now)
                    what = f"它被禁言了（通知没带时长、也没查到）→ 先停 {UNKNOWN_BAN_SEC // 60} 分钟，到时候再查"
                elif shut > now:
                    self.store.set_ban(gk, False, shut, op, now)
                    what = f"它被禁言了：查到它被禁言到 {hhmm(shut, now, self._tz())} → 那之前什么都不发"
                else:
                    what = "收到禁言通知，但查到它没被禁言 → 照常"
        elif sub == "lift_ban":
            if not self.store.lift_ban(gk, whole=whole, now=now):
                return
            still = self.store.ban(gk, now)
            what = f"{'全员禁言' if whole else '它的禁言'}解除了" + (
                "；还有" + ("全员禁言" if still["whole"] else "它自己的禁言") + "没解 → 照旧不发" if still else " → 恢复说话"
            )
        else:
            return
        self._emit(lambda w: f"{w.g(gk)} {what}", gk, now)
        self._save()

    # ───────── 要叫模型之前：按状态拦 ─────────
    @filter.on_waiting_llm_request(priority=WAIT_PRIORITY)
    async def gate(self, event: AstrMessageEvent):
        """叫模型之前按群的状态再拦一次：安静、静音、别接我的话、被 QQ 禁言。"""
        if not await self._hook_ok(event):
            return
        try:
            if self._off_for_wakeup(event):
                return
            self._gate(event)
        except Exception as e:
            self._warn(f"拦的时候出错（这条照常）：{e!r}")

    def _off_for_wakeup(self, event):
        """4.30：别的插件 ctx.agent.run_turn 造的唤醒事件（plugin_wakeup，兄弟插件的 ours 也是这条路）plugins_name 只按 plugin_set 设
        （core/agent_service.py:271-343 的 _make_event），prepare_agent_input 第一件事就是跑等待钩子（core/agent_input.py:431），
        之后 admit_agent_input 才按 disabled_plugins 重算（:452-486）—— 会话覆盖里关了本插件的群，这一道照样会派发到我们。
        这种事件自己看一眼这个会话生效的配置：disabled_plugins 里有本插件 → True（不管）。4.29（没有 context.agent）、
        别的来源（流水线事件在唤醒阶段就按会话过滤了）→ False；读不到当没关"""
        try:
            if getattr(self.context, "agent", None) is None or self._origin(event) not in ("plugin_wakeup", OURS):
                return False
            cfg = self.context.get_config(umo=fk.umo_of(event)) or {}
            return PLUGIN_NAME in [str(x) for x in (cfg.get("disabled_plugins") or [])]
        except Exception:  # noqa: BLE001
            return False

    def _gate(self, event):
        """要叫模型之前（原来那一道，留着管插件自己 request_llm 的那条路；4.30 的 run_turn 也只经过这里）"""
        if not self._on():
            return
        gk = self._group_key(event)
        if not gk:
            return
        now = time.time()
        why, info = self._why_block(event, gk, now, at="wait")
        self._lets(event, gk, info, now)
        if not why:
            return
        self._block(event, gk, why, self._block_line(gk, why, info, now, at="wait"), info=info)

    def _mute_blocks_tasks(self):
        return truthy(self.config.get("mute_blocks_tasks"), False)

    def _why_block(self, event, gk, now, at="entry"):
        """这一轮现在该不该拦 → (为什么拦 / ''（放）, 详情)。没有副作用（不改事件、不记数、不写日志）——
        四处共用：消息入口（entry）、要叫模型之前（wait）、发送前（send）、工具直发到本群（tool）。
        规则在 core/gate.py：真人的话照 decide（谁说的、@ 没 @、这句刚改了什么）；别的来源照 decide_from 的来源表。
        详情：{"origin", "tag"（task_let = 静音中放行的定时 / 后台任务）, "ban", "mode", "hush", "ignore", "uid", "at",
        "direct"（真人的话：@ 它 / 引用它 / 唤醒词）}"""
        origin = self._origin(event)
        b = self.store.ban(gk, now)
        m = self.store.mode(gk, now)
        uid = fk.sender_id_of(event)
        h = self.store.hushed(gk, uid, now) if uid else None
        ig = self.store.ignored(gk, uid, now) if uid and self._hush_other_on() else None  # 群管让它别理他（C3）
        admin = direct = False
        ack = None
        if origin not in TASK_ORIGINS + LIKE_MSG_ORIGINS + (OURS,):
            f = self._flags(event)
            direct = bool(f["at_me"] or f["quoted_me"] or f["wake"])
            admin = bool(self._rank(event)[0])
            a = fk.get_extra(event, EXTRA_ACK, None)
            ack = a.get("kind") if isinstance(a, dict) else None
        ok, why, tag = decide_from(
            origin, banned=bool(b), mode=m["mode"] if m else None, admin=admin, direct=direct, hushed=bool(h),
            ack_kind=ack, mute_blocks_tasks=self._mute_blocks_tasks(), ignored=bool(ig),
        )
        return ("" if ok else why), {"origin": origin, "tag": tag, "ban": b, "mode": m, "hush": h, "ignore": ig, "uid": uid,
                                     "at": at, "direct": direct}

    def _why_elsewhere(self, event, tgk, now):
        """模型要用 send_message_to_user 发到别的群：那个群里没人找它 —— 被禁言、安静、静音都拦，「别接他」不适用"""
        b = self.store.ban(tgk, now)
        m = self.store.mode(tgk, now)
        ok, why, tag = decide_from(banned=bool(b), mode=m["mode"] if m else None, other_group=True)
        return ("" if ok else why), {"origin": self._origin(event), "tag": tag, "ban": b, "mode": m, "hush": None,
                                     "uid": fk.sender_id_of(event), "at": "tool", "elsewhere": True}

    def _block_line(self, gk, why, info, now, at="wait"):
        """拦下的那一行日志（w → 字）。入口和要叫模型之前的写法跟以前一样（「在安静（到 14:30）→ 没 @ 它、没引用它的不接」）"""
        b, m, h, uid = info.get("ban") or {}, info.get("mode") or {}, info.get("hush") or {}, info.get("uid", "")
        src = ORIGIN_NAME.get(info.get("origin"), "")
        till = _till_text(m, now, self._tz())
        if at == "send":
            tail = "模型刚生成的这条不发（叫模型之后状态改了）"
        elif at == "tool":
            tail = ("模型要用 send_message_to_user 从别处发到这个群，清掉了（这个群里没人找它）" if info.get("elsewhere")
                    else "模型用 send_message_to_user 要发的那条清掉了")
        elif src:
            tail = f"{src}这一轮不跑"
        else:
            tail = ""
        if why == "被禁言":  # 禁言着：谁说的都不回（回了也发不出去，白花钱）
            whole = "全员" if b.get("whole") else ""
            return lambda w: f"{w.g(gk)} 它被{whole}禁言着 → {tail or '不回'}"
        if why in ("静音", "安静"):
            if not tail:
                tail = "只有群主 / 管理员 @ 才回，这条不回" if why == "静音" else "没 @ 它、没引用它的不接"
            if info.get("tag") == "task":
                tail += "（开着「静音时也拦定时 / 后台任务」）"
            return lambda w: f"{w.g(gk)} 在{why}（{till}）→ {tail}"
        if why == IGNORE:  # 群管让它别理他（C3）：@ 它、引用它的也不交给模型
            ig = info.get("ignore") or {}
            itill = hhmm(ig.get("until"), now, self._tz()) if ig.get("until") else "?"
            return lambda w: (f"{w.g(gk)} 群管让它别理{w.who(ig.get('name'), uid)}（到 {itill}）→ "
                              f"{tail or '他的这条不交给模型（@ 它也一样）'}")
        hn = h.get("name")
        return lambda w: f"{w.g(gk)}{w.who(hn, uid)} 说过别接他的话 → {tail or '他没 @ 它的这条不接'}"

    def _said_once(self, gk, why, line, up=2):
        """拦下的日志：同一个群同一个原因一分钟只记一行（别刷屏）。up：日志里记哪一行（2 = 调这里的那一行；_block 给 3 = 调 _block 的那一行）"""
        now = time.time()
        k = (gk, why)
        if now - self._said.get(k, 0) > 60:
            self._said[k] = now
            _trim(self._said, CACHE_MAX, lambda t: t)
            self._log(line, up=up)

    def _tally(self, event, gk, why="", info=None, now=None, let=False):
        """记一笔今天拦下的（同一个事件只记一次）；let=True：静音中放行的定时 / 后台任务（只记不做，也只记一次）。
        按（群、原因：禁言 / 静音 / 安静 / 别接他 / 定时任务）记，带最近 10 条：时间、原因、打码的人、打码的 20 字原话。
        只记在内存里（BlockCounts.dirty）：不是每拦一条就标脏存档 —— _sync_counts 最多每 COUNTS_GAP 秒并进去一次，
        别的东西要写盘时顺带并进去，terminate 一定写 → 记上了没有"""
        try:
            info = info or {}
            now = time.time() if now is None else now
            reason = "" if let else reason_of(why, info.get("tag", ""))
            if not let and not reason:
                return False
            if not fk.once(event, "groupadmin_let" if let else "groupadmin_block"):
                return False
            origin = info.get("origin") or self._origin(event)
            if origin in fk.PERSON_ORIGINS:
                who = self._mv.who(self._name_of(event), fk.sender_id_of(event))
            else:
                who = ORIGIN_NAME.get(origin, "别的插件")
            said = fk.clip(mask_ats(self._text_of(event), self._at_names(event)), 20)  # @ 别人的名字只留第一个字
            key, show, day = self._log_key(gk), self._mv.g(gk), self._clock.day(now)
            if let:
                return self._counts.add_let(key, day, now, show, who, said, origin)
            return self._counts.add(key, reason, day, now, show, who, said, origin)
        except Exception as e:  # noqa: BLE001  记数出错不能连累拦
            self._warn(f"记拦下的条数出错：{e!r}")
            return False

    def _lets(self, event, gk, info, now):
        """放行了、但要记一笔的那几种：静音中的定时 / 后台任务（TASK_LET）、群管让它别理的人那边的定时 / 后台任务（IGNORE_LET）"""
        tag = info.get("tag")
        if tag == TASK_LET:
            self._let_task(event, gk, info, now)
        elif tag == IGNORE_LET:
            self._let_ignored(gk, info, now)

    def _let_task(self, event, gk, info, now):
        """静音中来了定时 / 后台任务：默认放行、只记一笔（拦下就永久丢了，按「不可逆的默认只记不做」）；日志每群每天说一次"""
        if not self._tally(event, gk, "", info, now, let=True):
            return
        src = ORIGIN_NAME.get(info.get("origin"), "定时 / 后台任务")
        till = _till_text(info.get("mode"), now, self._tz())
        self._once_a_day(
            "let:" + self._log_key(gk),
            lambda w: f"{w.g(gk)} 在静音（{till}）→ {src}照常跑（只记一笔；想静音时也拦：打开「静音时也拦定时 / 后台任务」）",
            now,
        )

    def _let_ignored(self, gk, info, now):
        """群管让它别理的人那边的定时 / 后台任务（他之前让它做的、子代理交回来的）：照 B3 的表放行，只记一笔（每群每人每天一行）"""
        ig, uid = info.get("ignore") or {}, info.get("uid", "")
        src = ORIGIN_NAME.get(info.get("origin"), "定时 / 后台任务")
        self._once_a_day(
            f"letig:{self._log_key(gk)}:{self.masker.key('u', uid)}",
            lambda w: f"{w.g(gk)} 群管让它别理{w.who(ig.get('name'), uid)}：他那边的{src}照常跑（只记一笔）",
            now,
        )

    def _decide(self, event, gk, ack_kind, now, skip_hush=False):
        """这一条放不放（规则在 core/gate.py）→ (放不放, 为什么, 禁言记录, 模式, 别接他)。系统提示、群友那两句的表情回执用它：
        这一条本身不让它开口（被禁言 / 静音 / 安静时没 @ 它 / 群管让它别理说话的人）→ 插件自己也别有动静。
        skip_hush=True：说话的人的「别接他」按没有算（这一条自己刚设的不算；安静 / 静音 / 禁言 / 别理他照旧拦）"""
        b = self.store.ban(gk, now)
        m = self.store.mode(gk, now)
        uid = str(event.get_sender_id() or "")
        h = None if skip_hush else self.store.hushed(gk, uid, now)
        ig = self.store.ignored(gk, uid, now) if uid and self._hush_other_on() else None  # 被针对的人不收任何提示（C3）
        f = self._flags(event)
        admin, _, _ = self._rank(event)
        ok, why = decide(
            banned=bool(b), mode=m["mode"] if m else None, admin=admin,
            direct=f["at_me"] or f["quoted_me"] or f["wake"], hushed=bool(h), ack_kind=ack_kind, ignored=bool(ig),
        )
        return ok, why, b, m, h

    def _block(self, event, gk, why, line, *, info=None):
        """拦下这一轮（拦之前替天使之心收口）—— 要叫模型之前、发送前用（入口闸门不走这里：入口不 stop_event）。
        line：w → 日志里那一行（同一个群同一个原因一分钟只记一行）；记一笔今天拦下的（同一个事件只记一次）"""
        release_angel(self.context, event, why)
        event.stop_event()
        self._tally(event, gk, why, info, time.time())
        self._said_once(gk, why, line, up=3)

    def _stop_inflight(self, event, gk):
        """「静音时打断正在生成的回复」开着：群管让它静音的那一刻，请求停下这个会话里正在跑的那几轮（不 stop_event，
        别的插件的事件照常；也会取消这个群正在跑的后台工具任务 —— 所以默认关）。接口拿不到（-1）→ 只靠发送前、工具直发那两道。
        → 收到请求的几轮（-1 = 拿不到接口）"""
        try:
            n = int(fk.request_stop_turns(fk.umo_of(event), exclude=event))
        except Exception:  # noqa: BLE001  fishkit 不该抛；万一
            n = -1
        if n < 0:
            self._log(lambda w: f"{w.g(gk)} 静音了，想叫停正在生成的回复：这个 AstrBot 没有这个接口 → 只在发送前、工具直发时拦")
        elif n:
            self._log(lambda w: f"{w.g(gk)} 静音了 → 叫停了这个会话正在跑的 {n} 轮（配置「静音时打断正在生成的回复」开着）")
        return n

    # ───────── 回话请求：这一轮给模型的状态（只写事实）─────────
    @filter.on_llm_request(priority=35)
    async def on_llm_req(self, event: AstrMessageEvent, req: ProviderRequest):
        """把群里现在的状态（谁让它安静、到几点）告诉模型这一轮，免得它嘴上答应、转头忘。"""
        if not await self._hook_ok(event):
            return
        try:
            self._note(event, req)
        except Exception as e:
            self._warn(f"状态没加上（这一轮照常）：{e!r}")
        try:
            if self._on():
                self._note_streaming(event, self._group_key(event))
        except Exception as e:  # noqa: BLE001
            self._warn(f"看这一轮是不是流式出错：{e!r}")

    def _note_streaming(self, event, gk, now=None):
        """这一轮是流式输出（fk.turn_streaming：这一轮的 enable_streaming 覆盖 → 会话配置 → 平台不支持又选了 turn_off 就不算）：
        两版发送前那一步对 STREAMING_RESULT 都不调钩子（result_decorate/stage.py:130-134），群管中途让它安静 / 静音，
        正在生成的那条照发 —— 只能靠默认关的「静音时打断正在生成的回复」。每个群每天在日志里说一次，记下来给体检用 → 说了没有"""
        if not gk or not fk.turn_streaming(self.context, event):
            return False
        key, day = self._log_key(gk), self._clock.day(now)
        if self._stream_day.get(key) == day:
            return False
        self._stream_day[key] = day
        _trim(self._stream_day, CACHE_MAX, lambda d: d)
        self._log(lambda w: f"{w.g(gk)} 这一轮是流式输出：发送前那一步拦不到正在生成的那条（群管中途让它安静 / 静音，这条照发；"
                            "要拦就打开「静音时打断正在生成的回复（默认关）」（插件卡片上的齿轮，先打开「显示高级项」），"
                            "或者关掉「流式输出」（配置文件 → AI → 通用设置 → 消息处理）")
        return True

    # ───────── 调工具之前：模型用 send_message_to_user 直接发 ─────────
    @filter.on_using_llm_tool()
    async def on_tool(self, event: AstrMessageEvent, tool=None, tool_args=None):
        """模型用工具往群里发消息时，也按那个群的状态拦。"""
        if not await self._hook_ok(event):
            return
        try:
            self._tool_check(event, tool, tool_args)
        except Exception as e:
            self._warn(f"查工具直发出错（这次照常）：{e!r}")

    def _tool_check(self, event, tool, tool_args):
        """send_message_to_user 不经过发送前那一步（工具自己 context.send_message）：按发送这一刻、目标群的状态再判一次
        （groupadmin-01③）。目标是本群 → 照 _why_block；是别的群 → 那个群里没人找它，安静、静音都拦；被禁言一律清。
        不放就把要发的清空（工具回模型「messages 是空的」，什么都不发）。别的工具不动。
        4.29.4 的定时 / 后台任务只走 agent 钩子（不经过消息入口、要叫模型之前），这里是唯一拦得住它的地方 → 清了没有"""
        if not self._on() or fk.tool_name(tool) != fk.SEND_TOOL or not isinstance(tool_args, dict):
            return False
        t = fk.parse_umo(fk.send_tool_target(event, tool_args))  # 裸会话号（只给群号）照 AstrBot 的写法补全
        if t["type"] != "group" or not t["group_id"]:
            return False  # 发私聊 / 认不出：不归这个插件管
        now = time.time()
        tgk = f"{t['platform_id']}:{t['group_id']}"
        if tgk == self._group_key(event):
            why, info = self._why_block(event, tgk, now, at="tool")
        else:
            why, info = self._why_elsewhere(event, tgk, now)
        self._lets(event, tgk, info, now)
        if not why:
            return False
        fk.block_send_tool(tool_args)
        self._tally(event, tgk, why, info, now)
        self._said_once(tgk, why + "（工具直发）", self._block_line(tgk, why, info, now, at="tool"))
        return True

    def _note(self, event, req):
        """这一轮给模型的段（core/notes.model_note）：只放本轮临时段 TextPart(...).mark_as_temp()；
        拿不到 TextPart / extra_user_content_parts → 这一轮不加（不退回改 system_prompt，也不碰 req.contexts：统一做法一.1）"""
        if not self._on() or TextPart is None:
            return
        gid = str(event.get_group_id() or "")
        if not gid or event.is_private_chat():
            return
        parts = getattr(req, "extra_user_content_parts", None)
        if not isinstance(parts, list):
            return
        gk, now, tz = self._gk(event), time.time(), self._tz()
        uid = str(event.get_sender_id() or "")
        name = str(event.get_sender_name() or "")  # 取不到名字：段里写「他」（不退回 QQ 号）
        f = self._flags(event)
        direct = bool(f["at_me"] or f["quoted_me"] or f["wake"])
        extra = []
        try:
            if self._origin(event) in fk.PERSON_ORIGINS:
                extra = self._claim_lines(event, gk, name, f, direct, now, tz)
        except Exception as e:  # noqa: BLE001  防冒充那几行没算成：这一轮照常加别的
            self._warn(f"看冒充出错（这一轮照常）：{e!r}")
        text = model_note(
            self.store,
            gk,
            uid,
            name,
            now,
            tz,
            ack=event.get_extra(EXTRA_ACK),
            not_admin=event.get_extra(EXTRA_NOT_ADMIN),
            addressed=direct,
            not_cmd=fk.get_extra(event, EXTRA_NOT_CMD, None),
            extra=extra,
            ignore=self._hush_other_on(),  # 群管让它别接谁的话（C3；配置关着就不写）
        )
        if text:
            parts.append(TextPart(text=text).mark_as_temp())

    def _claim_lines(self, event, gk, name, f, direct, now, tz):
        """防冒充（groupadmin-07）：冲它说（@ / 引用 / 唤醒词 / 叫名字）的这条自称群主 / 管理、或者名片 / 昵称带这些字，
        而 QQ 给的身份是普通群员、也不是 AstrBot 管理员 → 一行 QQ 身份；照抄本插件的格式 → 一行「是他自己打的字」+ 现在的状态"""
        text = self._said_text(f)
        addressed = direct or names_called(text, self._names(event, gk))
        raw = self._rawmsg(event)
        snd = raw.get("sender") if raw is not None else None
        cards = (snd.get("card"), snd.get("nickname")) if hasattr(snd, "get") else ()
        return claim_lines(self.store, gk, name, text, now, tz, qq_role=self._role(event),
                           astr_admin=self._astr_admin(event), addressed=addressed, cards=cards)

    # ───────── 发送前：被禁言的群什么都不发；模型生成的按发出这一刻的状态再判 ─────────
    @filter.on_decorating_result(priority=sys.maxsize - 3)
    async def on_decorate(self, event: AstrMessageEvent):
        """发出去之前最后按群的状态查一次（被 QQ 禁言就什么都不发）。"""
        if not await self._hook_ok(event):
            return
        try:
            self._decorate(event)
        except Exception as e:
            self._warn(f"发送前那一步出错（这条照常）：{e!r}")

    def _decorate(self, event):
        """被禁言：什么都不发（指令回复、别的插件的话也清：KS5）。
        没禁言：只对模型生成的结果（fk.is_model_reply）和 AstrBot 的报错文案（fk.error_reply_reason）按发出这一刻的状态再判一次
        （groupadmin-01①：叫模型时群里正常，生成到一半群主说「闭嘴」→ 这条在这里拦下）；群管改状态的那句照放（ack 取本事件的）。
        别的插件的指令回复、关键词回复不动：安静只管模型。流式那一轮这里看不到（两版对 STREAMING_RESULT 不调钩子），
        STREAMING_FINISH 的字早就发出去了，不复查"""
        if not self._on():
            return
        gk = self._group_key(event)
        if not gk:
            return
        res = event.get_result()
        if res is None or not getattr(res, "chain", None):
            return
        now = time.time()
        if self.store.ban(gk, now):
            event.set_result(MessageEventResult())
            self._block(event, gk, "被禁言（发送前）", lambda w: f"{w.g(gk)} 它被禁言着 → 要发的这条不发")
            return
        if fk.result_kind(event) in ("streaming", "stream_finish"):
            return
        if not (fk.is_model_reply(event) or fk.error_reply_reason(event)):
            return
        why, info = self._why_block(event, gk, now, at="send")
        self._lets(event, gk, info, now)
        if not why:
            return
        event.set_result(MessageEventResult())
        self._block(event, gk, why + "（发送前）", self._block_line(gk, why, info, now, at="send"), info=info)

    # ───────── 发完：记下它刚回了谁 ─────────
    @filter.after_message_sent(priority=10)
    async def after_sent(self, event: AstrMessageEvent):
        """记下它刚回了谁：那人说「别接我的话」不 @ 它也认得出是冲它说的。"""
        if not await self._hook_ok(event):
            return
        try:
            gid = str(event.get_group_id() or "")
            if not gid or event.is_private_chat():
                return
            if self._origin(event) not in fk.PERSON_ORIGINS:
                return  # 定时 / 后台任务那一轮不算「它刚回了谁」
            if str(fk.reply_text(event)[1]).startswith("error:"):
                return  # 这一条其实是 AstrBot 的报错（没回上）：不算它刚回了他
            self._recent[(self._gk(event), str(event.get_sender_id() or ""))] = time.time()
            if len(self._recent) > 2000:
                for k in sorted(self._recent, key=self._recent.get)[:500]:
                    self._recent.pop(k, None)
        except Exception as e:
            self._warn(f"记「刚回了谁」出错：{e!r}")

    # ───────── 给别的插件用（duck typing）─────────
    def _keys_of(self, group_id, platform_id=""):
        gid = str(group_id)
        if platform_id:
            return [f"{platform_id}:{gid}"]
        keys = set(self.store.groups) | {h.rpartition("|")[0] for h in self.store.hush}
        keys |= {h.rpartition("|")[0] for h in self.store.ignore}
        return [k for k in keys if k.split(":", 1)[-1] == gid]

    def _state_of(self, group_id, platform_id=""):
        """group_state 的里子（出错就往外抛，外面那层吞掉）。不带平台、几个平台上有同号的群 → 取最严：
        静音 > 安静，until 取最晚，任一边被禁言就算禁言（多号部署时掉线补回调 may_speak 不传平台，groupadmin-21）。
        有常驻档（groupadmin-06）：另带 "resident": True，until 给 0（不会自己到点）；没有常驻档的群跟以前一模一样"""
        now = time.time()
        out = {"mode": None, "until": 0.0, "banned": False}
        for gk in self._keys_of(group_id, platform_id):
            m = self.store.mode(gk, now)
            if m:
                if out["mode"] is None or STRICT[m["mode"]] > STRICT[out["mode"]]:
                    out["mode"] = m["mode"]
                if not m.get("resident"):
                    out["until"] = max(out["until"], float(m["until"]))
            if self.store.resident(gk) is not None:
                out["resident"] = True
            if self.store.ban(gk, now):
                out["banned"] = True
        al = self.store.all_mode(now)  # 「所有群」那一层（面板「这一阵」设的）：这个群自己没记录也算
        if al is not None and (out["mode"] is None or STRICT[al["mode"]] >= STRICT[out["mode"]]):
            if out["mode"] is None or STRICT[al["mode"]] > STRICT[out["mode"]]:
                out["until"] = float(al["until"])
            else:
                out["until"] = max(out["until"], float(al["until"]))
            out["mode"] = al["mode"]
        if out.get("resident"):
            out["until"] = 0.0
        return out

    def group_state(self, group_id, platform_id=""):
        """这个群现在的状态 → {"mode": "quiet" / "mute" / None, "until": 到几点, "banned": QQ 禁言着没有}。
        有常驻档时另带 "resident": True、until 是 0（不会自己到点：临时层到点以后也回到常驻档）。
        多平台请传 platform_id；不传时几个平台的同号群取最严。不往外抛：出错 → 保守值（当它静音着、一分钟后再问），
        另带 "error": True"""
        try:
            if not self._on():
                return {"mode": None, "until": 0.0, "banned": False}
            return self._state_of(group_id, platform_id)
        except Exception as e:  # noqa: BLE001
            self._api_error("group_state", e)
            return {"mode": "mute", "until": time.time() + 60, "banned": False, "error": True}

    def may_speak(self, group_id, user_id="", addressed=False, platform_id="", admin=False):
        """它现在能不能在这个群里说话 → (能不能, 为什么)。addressed = 这句是回 @ 它 / 引用它的；admin = 回的是群管。
        群管让它别理的人（groupadmin-C3）：回他的一律不说（@ 它的也一样）→ (False, 「群管让它别理他」)。
        多平台请传 platform_id；不传时几个平台的同号群取最严。不往外抛：出错 → (False, API_ERR)（先不主动说；
        fishkit family_may_speak 对群管说了算出错也是这么从轻的）。签名不变（掉线补回在调）"""
        try:
            if not self._on():
                return True, ""
            st = self._state_of(group_id, platform_id)
            if st["banned"]:
                return False, "被 QQ 禁言着"
            if user_id and not admin and self._hush_other_on():
                now = time.time()
                for gk in self._keys_of(group_id, platform_id):
                    if self.store.ignored(gk, str(user_id), now):
                        return False, MAY_IGNORED
            if st["mode"] == "mute" and not (addressed and admin):
                return False, "群管让它静音着"
            if st["mode"] == "quiet" and not addressed:
                return False, "群管让它安静着"
            if user_id and not addressed:
                now = time.time()
                for gk in self._keys_of(group_id, platform_id):
                    if self.store.hushed(gk, str(user_id), now):
                        return False, "他说过别接他的话"
            return True, ""
        except Exception as e:  # noqa: BLE001
            self._api_error("may_speak", e)
            return False, API_ERR

    def _api_error(self, what, e):
        """公开方法出错：日志一分钟最多一行（别的插件可能一直在调）"""
        try:
            now, k = time.time(), ("api", what)
            if now - self._said.get(k, 0) > 60:
                self._said[k] = now
                self._log(f"{what} 出错（回了保守值）：{type(e).__name__}", level="warning", up=3)
        except Exception:  # noqa: BLE001
            pass

    # ───────── 指令 ─────────
    @filter.command(CMD, alias={CMD_ALIAS})
    async def cmd(self, event: AstrMessageEvent, op: str = ""):
        """看本群现在的状态；群主、群管理员用它让机器人安静、静音或恢复，发「/说了算 帮助」看全部用法。"""
        # 参数自己从 message_str 切（op 只拿得到第一段；带默认值的参数 GreedyStr 判不出），op 留着当切不出来时的退路
        try:
            text = await self._cmd_run(event, str(op or "").strip())
        except Exception as e:
            self._warn(f"指令出错：{e!r}")
            text = "出错了：看日志（WebUI 左侧「数据与日志」→「日志」）。"
        if text is None:  # /说了算 体检 30 秒内回过了：这次不回，也别让 AstrBot 把这一句交给模型（只挡默认的那条链路）
            try:
                event.should_call_llm(True)
            except Exception:  # noqa: BLE001
                pass
            return
        yield event.plain_result(text)

    def _cmd_args(self, event, op=""):
        """指令后面的字 → (子命令, 剩下的)。从 event.message_str 切：去掉前面的唤醒前缀（AstrBot 一般已经去掉了）、
        指令名 / 别名（长的先比）。AstrBot 只把第一段交给 op、后面的丢掉（两版 core/star/filter/command.py 的
        validate_and_convert_params），GreedyStr 在参数带默认值时又判不出（init_handler_md 存的是默认值）—— 所以自己切。
        「安静30分钟」这种子命令跟时长连着写的也拆得开。切不出来（message_str 不是这条指令）→ 退回 op"""
        s = re.sub(r"\s+", " ", self._text_of(event)).strip()
        for _ in range(2):  # 测试 / 老版本里 message_str 还带着前缀（「/说了算 …」）
            p = next((p for p in self._wake_prefixes(event) if s.startswith(p)), "")
            if not p:
                break
            s = s[len(p):].strip()
        rest = None
        for nm in CMD_NAMES:
            if s == nm or s.startswith(nm + " "):
                rest = s[len(nm):].strip()
                break
        if rest is None or (not rest and op):
            rest = str(op or "").strip()
        for sub in CMD_SUBS:
            if rest.startswith(sub):
                return sub, rest[len(sub):].strip()
        sub, _, tail = rest.partition(" ")
        return sub, tail.strip()

    async def _cmd_run(self, event, op=""):
        """/说了算 的分发：安静 / 静音要改状态（async，走 _apply）；常驻档、别理 / 可以理某人（C3 要查身份，async）；别的照 _cmd"""
        sub, rest = self._cmd_args(event, op)
        if sub in CHECK_SUBS:
            return await self._cmd_checkup(event)
        if sub in SET_SUBS:
            return await self._cmd_set(event, SET_SUBS[sub], rest)
        if sub == RESIDENT_SUB:
            return self._cmd_resident(event, rest)
        if sub in (IGNORE_SUB, UNIGNORE_SUB):
            return await self._cmd_other(event, "hush_other" if sub == IGNORE_SUB else "unhush_other", rest)
        return self._cmd(event, op, args=(sub, rest))

    # ───────── /说了算 常驻（groupadmin-06）─────────
    def _resident_who(self, admin, rank):
        """能不能动常驻档 → (能不能, 不能时回的那句)。群主、AstrBot 管理员能；群管理员要「群管理员也能设常驻档」开着"""
        if admin and rank >= RANK["群主"]:
            return True, ""
        if admin and rank == RANK["群管理员"] and self._resident_admin_ok():
            return True, ""
        who = [x for x, k in (("群主", "owner"), ("AstrBot 管理员", "astrbot")) if k in self._allowed()]
        if self._resident_admin_ok() and "admin" in self._allowed():
            who.insert(1, "群管理员")
        tail = "" if self._resident_admin_ok() else "（群管理员要配置里开了「群管理员也能设常驻档（默认关）」，先打开「显示高级项」才看得到）"
        return False, f"只有{'、'.join(who) or '没人（配置里那三个「…说了算」都关了）'}能设、撤常驻档{tail}。"

    def _cmd_resident(self, event, rest):
        """/说了算 常驻 安静|静音 → 这个群以后只回 @（不带到点时间）；/说了算 常驻 取消 → 撤；/说了算 常驻 → 看现在有没有。
        只认明确的指令（自然语言「以后都别说了」照旧按 max_hours 截）；分高低照用：身份比他高的人设的，他改不了也撤不掉。
        不替 AstrBot 叫醒模型、不发系统提示，回一行（名字打码；群里给人看的「AstrBot 管理员」写成「管理员」）"""
        if not self._on():
            return OFF_TEXT + "。"
        gid = str(event.get_group_id() or "")
        if not gid or event.is_private_chat():
            return f"在那个群里发 /{CMD} 常驻 安静|静音（私聊里不能指定群）。"
        now, tz, w = time.time(), self._tz(), self._pv
        gk = self._gk(event)
        arg = re.sub(r"\s+", "", str(rest or ""))
        res = self.store.resident(gk)
        if not arg:
            head = f"本群{resident_line(res, tz, w)}" if res else "本群没有常驻档（安静 / 静音都会到点自己恢复）。"
            return head + f"\n设：/{CMD} 常驻 安静|静音（群主 / AstrBot 管理员；不会自己到点）；撤：/{CMD} 常驻 取消"
        admin, role, rank = self._rank(event)
        ok, why = self._resident_who(admin, rank)
        if not ok:
            return why
        self._ensure_loop()
        uid, name = fk.sender_id_of(event), self._name_of(event)
        if arg in RESIDENT_OFF:
            r = self.store.clear_base(gk, rank)
            old = r.get("old") or {}
            if r["how"] == "none":
                return "本群没有常驻档。"
            if r["how"] == "denied":
                return f"没撤：本群是{res_desc(old, tz, w)}，{w.r(role)}撤不掉（他自己或身份更高的可以）。"
            self._emit(lambda x: f"{x.g(gk)} {role}「{x.n(name)}」用指令撤了常驻档（原来是{_by_layer(x, old)}）", gk, now)
            self._save()
            left = self.store.mode(gk, now)
            tail = (f"还有临时的那层：{_by_layer(w, left)}（到 {hhmm(left['until'], now, tz)}）。" if left
                    else "到点自己恢复的那种安静 / 静音照旧能用。")
            return f"好，撤了常驻档（原来是常驻「{MODE_NAME[old['mode']]}」）。{tail}"
        kind = SET_SUBS.get(arg)
        if kind is None:
            return f"用法：/{CMD} 常驻 安静|静音 —— 设（不会自己到点）；/{CMD} 常驻 取消 —— 撤；/{CMD} 常驻 —— 看。"
        said = f"/{CMD} 常驻 {MODE_NAME[kind]}"
        r = self.store.put_base(gk, kind, rank, uid, name, role, said, now, mid=fk.message_id_of(event))
        old = r.get("old") or {}
        if r["how"] == "denied":
            return f"没改：本群是{res_desc(old, tz, w)}，{w.r(role)}改不了。"
        if r["how"] == "same":
            return f"没改：本群本来就是{res_desc(old, tz, w)}。"
        rec = r["rec"]
        self._emit(lambda x: f"{x.g(gk)} {role}「{x.n(name)}」用指令设了常驻「{MODE_NAME[kind]}」（不会自己到点"
                   + (f"；原来是{_by_layer(x, old)}" if old else "") + "）", gk, now)
        self._save()
        if kind == "mute" and truthy(self.config.get("stop_inflight_on_mute"), False):
            self._stop_inflight(event, gk)
        rule = "只回 @ 和引用它的" if kind == "quiet" else "只有群主 / 管理员 @ 它才回"
        top = self.store.mode(gk, now)
        over = (f"现在上面还有临时的那层（{_by_layer(w, top)}，到 {hhmm(top['until'], now, tz)}），到点以后回到常驻档。"
                if top and not top.get("resident") else "")
        return (f"本群常驻「{MODE_NAME[kind]}」（{w.r(role)}「{w.n(name)}」{mmdd(rec.get('t'), tz)} 设的）：{rule}，不会自己到点。"
                f"{over}「可以说话了」、/{CMD} 解除 只撤临时的；要撤发 /{CMD} 常驻 取消。")

    # ───────── /说了算 别理 / 可以理（groupadmin-C3 的兜底指令）─────────
    def _saw(self, gk, uid, name):
        """记下这个群这次运行里说过话的人（「人#xxxx」认人、补名字用；只在内存里，有上限）"""
        k = f"{gk}|{uid}"
        self._people[k] = str(name or "")
        self._people.move_to_end(k)
        while len(self._people) > PEOPLE_MAX:
            self._people.popitem(last=False)

    def _name_hint(self, gk, uid):
        """这个人叫什么（这次运行见过的、记录里有的）；不知道 → ''"""
        k = f"{gk}|{uid}"
        for src in (self.store.ignore.get(k), self.store.hush.get(k)):
            if isinstance(src, dict) and src.get("name"):
                return str(src["name"])
        return self._people.get(k, "")

    def _uid_by_code(self, gk, code):
        """「人#xxxx」→ 对得上的 QQ 号（这次运行显示过的编号、这个群这次运行说过话的人、这个群的记录里有的）。
        4 位编号几千人里会撞几对：对得上不止一个 → 都返回，调用的地方不认"""
        pool = set(self._seen_u.get(code) or [])
        pool |= {k.rpartition("|")[2] for k in self._people if k.rpartition("|")[0] == gk}
        pool |= {k.rpartition("|")[2] for k in list(self.store.ignore) + list(self.store.hush) if k.rpartition("|")[0] == gk}
        return sorted(u for u in pool if u and self.masker.uid(u, remember=False) == code)

    def _cmd_targets(self, event, gk, rest):
        """指令里指的那个人 → ([(QQ, 名字)], 剩下的字（时长）, 认不出时回的那句 / '')。四种写法（统一做法一.2，先做四种）：
        @ 他（At 段）、引用他的消息（Reply 段的 sender_id）、人#xxxx（这次运行见过的编号）、手打 QQ 号"""
        sid = fk.self_id_of(event)
        f = self._flags(event)
        found = [(q, "" if n == "某人" else n) for q, n in zip(f["at_other_ids"], f["at_other"])]
        for c in event.get_messages() or []:
            try:
                if isinstance(c, Comp.Reply):
                    q = fk.norm_id(getattr(c, "sender_id", "") or "")
                    if q and q != "0" and q != sid:
                        found.append((q, str(getattr(c, "sender_nickname", "") or "")))
            except Exception:  # noqa: BLE001
                continue
        text, err = _AT_TEXT.sub(" ", str(rest or "")), ""
        for n in f["at_other"]:  # 测试 / 老版本里 message_str 里的 @ 段只写着「@名字」
            if n:
                text = text.replace("@" + n, " ")
        for m in _CODE.finditer(text):
            hits = self._uid_by_code(gk, "人#" + m.group(1))
            if len(hits) == 1:
                found.append((hits[0], ""))
            elif hits:
                err = f"「人#{m.group(1)}」对得上不止一个人：改用 @ 他、引用他的消息或者写 QQ 号。"
            else:
                err = f"「人#{m.group(1)}」这次运行里没见过：改用 @ 他、引用他的消息或者写 QQ 号。"
        text = _CODE.sub(" ", text)
        found += [(m.group(1), "") for m in _QQ.finditer(text)]
        text = re.sub(r"\s+", " ", _QQ.sub(" ", text)).strip()
        uniq, names = [], {}
        for q, n in found:
            q = fk.norm_id(q)
            if not q or q == sid:
                continue
            if q not in names:
                uniq.append(q)
                names[q] = ""
            names[q] = names[q] or str(n or "") or self._name_hint(gk, q)
        if err and not uniq:
            return [], text, err
        if len(uniq) > 1:
            return [], text, "一次只能指一个人。"
        return [(q, names[q]) for q in uniq], text, ""

    async def _cmd_other(self, event, kind, rest):
        """/说了算 别理 <人> [时长] → 群管让它先别理这个人（默认 hush_other_min 分钟，最长 hush_hours）；
        /说了算 可以理 <人> → 撤。跟认话走同一个 _apply（分高低、保护群主 / 管理员、查不到身份就不设都一样）；
        限群主 / 管理员（QQ 身份）和 AstrBot 管理员。回一行（名字打码）"""
        sub = IGNORE_SUB if kind == "hush_other" else UNIGNORE_SUB
        if not self._on():
            return OFF_TEXT + "。"
        gid = str(event.get_group_id() or "")
        if not gid or event.is_private_chat():
            return f"在那个群里发 /{CMD} {sub} <人>（私聊里不能指定群）。"
        if kind == "hush_other" and not self._hush_other_on():
            return "「群管能让它别理某个群友（默认开）」在配置里关着（插件卡片上的齿轮，先打开「显示高级项」）。"
        admin, role, rank = self._rank(event)
        if not admin:
            return f"只有{self._allowed_text()}能让它别理 / 又理某人（你说的不算）。"
        gk, now = self._gk(event), time.time()
        targets, left, err = self._cmd_targets(event, gk, rest)
        if err:
            return err
        if not targets:
            return (f"要指一个人：/{CMD} {sub} @他" + (" [时长]" if kind == "hush_other" else "")
                    + "（也可以引用他的消息发，或者写 人#xxxx、QQ 号）。")
        self._ensure_loop()
        said = f"/{CMD} {sub} {left}".strip()
        span_in = left + "分钟" if re.fullmatch(r"\d{1,4}(?:\.\d+)?", left) else left  # 只写个数 = 分钟
        ack = await self._apply(event, gk, fk.sender_id_of(event), self._name_of(event), role, Verdict(kind, True, "指令"),
                                span_in, now, rank=rank, from_cmd=True, said=said, targets=targets)
        return self._other_reply(ack or {}, now)

    def _other_reply(self, ack, now):
        """/说了算 别理 / 可以理 回的那一行（名字打码；群里给人看的：「AstrBot 管理员」写成「管理员」）"""
        tz, w = self._tz(), self._pv
        k, how, old = ack.get("kind"), ack.get("how"), ack.get("old") or {}
        tu = ack.get("target_uid")
        tg = w.who(ack.get("target"), tu) if tu else "他"
        if how == "many":
            return "一次只能指一个人。"
        if how == "self":
            return "不能对它自己或者你自己用。"
        setter = f"{w.r(old.get('role'))}「{w.n(old.get('by_name'))}」"
        if k == "hush_other":
            if how in ("set", "replaced"):
                mins = int(round(float(ack.get("sec") or 0) / 60.0))
                return (f"好：{tg}的话（@ 它也算）先不交给模型，到 {hhmm(ack['until'], now, tz)}（{span_text(mins * 60)}"
                        + ("" if ack.get("span_how") else "，没写时长用默认") + f"）。撤：/{CMD} 可以理 {w.u(tu)}")
            if how == "kept":
                return f"没改：{tg}已经被{setter}设了（到 {hhmm(old.get('until'), now, tz)}），{w.r(ack.get('role'))}改不了。"
            if how == "protected":
                return f"没设：{tg}是{w.r(ack.get('target_role'))}，这件事不对群主 / 群管理员 / AstrBot 管理员用。"
            if how == "unknown":
                return f"没设：查不到{tg}在本群的身份（查不到就不设）。"
            return "没改。"
        if how == "cleared":
            return f"好，又会接{tg}的话了（撤了{setter}设的「别理他」）。"
        if how == "denied":
            return f"没改：「别理他」是{setter}设的，{w.r(ack.get('role'))}撤不掉。"
        if how == "none":
            return f"{tg}没被设「别理他」。"
        return "没改。"

    async def _cmd_set(self, event, kind, rest):
        """/说了算 安静|静音 [时长]（groupadmin-03，认不出的说法的兜底）：跟认话走同一个 _apply（分高低照旧、只认 QQ 身份和
        AstrBot 管理员），时长照 parse_span 认，没写用默认。不替 AstrBot 叫醒模型、不发系统提示，回一行结果（名字打码）"""
        what = MODE_NAME[kind]
        if not self._on():
            return OFF_TEXT + "。"
        gid = str(event.get_group_id() or "")
        if not gid or event.is_private_chat():
            return f"在要{what}的那个群里发 /说了算 {what} [时长]（私聊里不能指定群）。"
        admin, role, rank = self._rank(event)
        if not admin:
            return f"只有{self._allowed_text()}能让它{what}（你说的不算）。"
        self._ensure_loop()
        gk, now = self._gk(event), time.time()
        said = re.sub(r"\s+", " ", f"/{CMD} {what} {rest}").strip()
        span_text_in = rest + "分钟" if re.fullmatch(r"\d{1,4}(?:\.\d+)?", rest) else rest  # 指令里只写个数（「安静 30」）= 分钟
        ack = await self._apply(event, gk, fk.sender_id_of(event), self._name_of(event), role, Verdict(kind, True, "指令"),
                                span_text_in, now, rank=rank, from_cmd=True, said=said)
        return self._set_reply(ack, now) if ack else "没改。"

    def _set_reply(self, ack, now):
        """/说了算 安静|静音 回的那一行：「本群安静到 14:30（群主「阿*」设的，30 分钟）；到点自己恢复。」
        （名字打码；群里给人看的：「AstrBot 管理员」写成「管理员」）"""
        tz, w = self._tz(), self._pv

        def layer(b):
            if b.get("resident"):  # 常驻档（不会自己到点）
                return f"{_by_layer(w, b)}（不会自己到点）"
            return (f"{w.r(b.get('role'))}「{w.n(b.get('name'))}」设的「{MODE_NAME.get(b.get('mode'), '安静')}」"
                    f"（到 {hhmm(b.get('until'), now, tz)}）")

        k = ack.get("kind")
        if k in MODE_NAME:
            mins = int(round(float(ack.get("sec") or 0) / 60.0))  # 「到晚上」从 10:00:00.3 算是 7 小时 59 分多：按分钟四舍五入着写
            s = (f"本群{MODE_NAME[k]}到 {hhmm(ack['until'], now, tz)}（{w.r(ack.get('role'))}「{w.n(ack.get('name'))}」设的，"
                 f"{span_text(mins * 60)}" + ("" if ack.get("how") else "，没写时长用默认") + "）")
            b = ack.get("base") or ack.get("resident")
            return s + (f"；到点回到{layer(b)}。" if b else "；到点自己恢复。")
        b = ack.get("base") or {}
        if k == "denied":
            return f"没改：本群现在是{layer(b)}，{w.r(ack.get('role'))}改不松。"
        if k == "kept" and ack.get("under"):  # 下面还有一层身份比他高、比这一句严的常驻档
            return f"没改：本群现在是{layer(b)}，到点以后回到{layer(ack['under'])}，{w.r(ack.get('role'))}改不松。"
        if k == "kept":
            return f"没改：本群本来就是{layer(b)}，管得更久。"
        return "没改。"

    def _cmd_me(self, event, private):
        """/说了算 我：群里只回 QQ 给的身份和算不算（AstrBot 管理员不是 QQ 上公开的身份：群里不说），再附上他自己的
        「别接我的话」到几点；私聊里才写「AstrBot 管理员：是 / 否」。权限的认法跟 _rank 一样（KS1）"""
        now, tz, w = time.time(), self._tz(), self._mv
        uid, allowed = fk.sender_id_of(event), self._allowed()
        if private:
            astr = self._astr_admin(event)
            if astr and "astrbot" in allowed:
                head = "AstrBot 管理员：是 → 你在哪个群说安静都算（@ 它或叫它名字说，或者在那个群发 /说了算 安静 [时长]）"
            elif astr:
                head = "AstrBot 管理员：是（但配置里关了「AstrBot 管理员说了算」：现在不算）"
            else:
                head = "AstrBot 管理员：否 → 私聊里看不到你的群身份：在那个群里发 /说了算 我，看你在那个群算不算"
            return "\n".join([head] + private_status(self.store, uid, now, tz, admin=False, show=w))
        gk, role = self._gk(event), self._role(event)
        label = {"owner": "群主", "admin": "群管理员", "member": "群员"}.get(role, "")
        qq_ok = [x for x in ("owner", "admin") if x in allowed]
        if self._is_ai(uid):
            verdict = "不算（认 AI 认出这个号是别人家的机器人）"
        elif role in qq_ok:
            verdict = "算"
        elif role in ("owner", "admin"):
            verdict = f"不算（配置里关了「{ROLE_NAME[role]}说了算」）"
        elif qq_ok:
            verdict = "不算（群里只认" + "、".join(ROLE_NAME[x] for x in qq_ok) + "说的）"
        else:
            verdict = "不算（配置里关了「群主说了算」「群管理员说了算」）"
        lines = [f"你在本群是{label}（QQ 给的身份）→ 你说安静{verdict}" if label
                 else f"QQ 没给你在本群的身份（协议端没带）→ 按群员算，你说安静{verdict}"]
        if verdict != "算" and "astrbot" in allowed:
            lines.append("AstrBot 管理员另算：私聊发 /说了算 我 看")
        h = self.store.hushed(gk, uid, now)
        lines.append(f"你说过「别接我的话」：到 {hhmm(h['until'], now, tz)}（说「可以理我了」撤掉）" if h else "你没说过「别接我的话」")
        return "\n".join(lines)

    def _cmd_help(self):
        """用法说明：子命令列全，再列生效的自定义说法"""
        d = int(self._c("quiet_default_min", 30, 1, 1440))
        lines = [
            f"用法（/{CMD} 也可以写成 /{CMD_ALIAS}）：",
            f"/{CMD} —— 看本群现在的状态",
            f"/{CMD} 我 —— 看你说安静算不算",
            f"/{CMD} 安静 [时长] —— 群主 / 管理员：让它安静（只回 @ 和引用它的）",
            f"/{CMD} 静音 [时长] —— 群主 / 管理员：让它静音（只有群主 / 管理员 @ 它才回）",
            f"/{CMD} 解除 —— 群主 / 管理员：马上恢复（只撤临时的，常驻档不动）",
            f"时长：30（分钟）、30分钟、1小时、到晚上、到 8 点；不写 = {d} 分钟",
            f"/{CMD} 常驻 安静|静音 —— 群主 / AstrBot 管理员"
            + ("（配置开了：群管理员也行）" if self._resident_admin_ok() else "")
            + f"：这个群以后只回 @（不会自己到点）；/{CMD} 常驻 取消 —— 撤",
        ]
        if self._hush_other_on():
            m = int(self._hush_other_sec() // 60)
            lines.append(f"/{CMD} 别理 @某人 [时长] —— 群主 / 管理员：先不理他（@ 它也不回，不写 = {m} 分钟；"
                         f"不对群主 / 管理员用）；/{CMD} 可以理 @某人 —— 撤（也能引用他的消息发，或者写 人#xxxx、QQ 号）")
        cl = self._custom_line()
        if cl:
            lines.append(cl)
        lines.append(f"/{CMD} 体检 —— 群主 / 管理员：查一遍哪里不对（只读，不改设置；AstrBot 管理员私聊发看全部）")
        return "\n".join(lines)

    def _cmd(self, event, op, args=None):
        """回的字一律打码：群里只给本群的、名字只留第一个字；私聊里跨群的列表只给 AstrBot 管理员（群号写成编号）。
        群里给人看的「AstrBot 管理员」写成「管理员」（pw）；群管让它别理的人只列给群主 / 群管理员 / AstrBot 管理员看
        （被针对的人不收任何提示，C3：普通群友发 /说了算 看不到名单，「今天拦下」也不写「别理他」几条）。
        要看原号码：去面板（「显示完整号码」）。args：_cmd_args 切好的 (子命令, 剩下的)；不给就自己切"""
        now, tz, w, pw = time.time(), self._tz(), self._mv, self._pv
        sub, _rest = args if args is not None else self._cmd_args(event, op)
        gid = str(event.get_group_id() or "")
        if sub in LIFT_SUBS:
            if not gid or event.is_private_chat():
                return "在要解除的那个群里发；或者在 WebUI 左侧「扩展功能」→「群管说了算面板」里点「解除」。"
            admin, role, rank = self._rank(event)
            if not admin:
                return f"只有{self._allowed_text()}能解除。"
            gk = self._gk(event)
            r = self.store.clear_mode(gk, rank, now)
            if r["how"] == "denied":
                old = r["old"]
                return (f"「{MODE_NAME[old['mode']]}」是{pw.r(old.get('role'))}「{pw.n(old.get('name'))}」设的，{pw.r(role)}撤不掉"
                        "（他自己或 AstrBot 管理员可以）。")
            was_ban = self.store.lift_ban(gk, None, now)
            if was_ban:  # 清了禁言记录：马上去 QQ 复查一次，那边还禁着就把记录恢复（08④；在禁言的群里这条回复本来就发不出去）
                self._recheck_after_clear(event, gk, "用指令")
            ban_tail = "马上去 QQ 复查一次：那边还禁着就把记录恢复（看面板或日志）"
            name = str(event.get_sender_name() or "")
            old, base = r.get("old"), r.get("now")
            if r["how"] == "resident":  # 只剩常驻档：/说了算 解除 只撤临时层（常驻档要 /说了算 常驻 取消）
                res_tail = f"本群是{res_desc(old, tz, pw)}：/{CMD} 解除 只撤临时的，常驻档没动；要撤发 /{CMD} 常驻 取消。"
                if not was_ban:
                    return res_tail
                self._emit(lambda x: f"{x.g(gk)} {role}「{x.n(name)}」用指令清了 QQ 禁言的记录（常驻档照旧）", gk, now)
                self._save()
                return f"QQ 禁言的记录清了（{ban_tail}）。" + res_tail
            if not old and not was_ban:
                return "这个群本来就是正常的。"

            def line(x):
                return (f"{x.g(gk)} {role}「{x.n(name)}」用指令解除了" + (f"「{MODE_NAME[old['mode']]}」" if old else "") + (
                    f"，回到{_by_layer(x, base)}" if base else ""
                ) + ("（连 QQ 禁言的记录也清了）" if was_ban else ""))

            self._emit(line, gk, now)
            self._save()
            if r["how"] in ("cleared", "partial"):
                # 真撤了一层：顺手清天使之心的静默（C1；只清本群共享的那份 + 他自己的隔离会话；指令它不处理，不用过一拍）
                self._clear_angel(gk, now, why="群管用指令解除了", event=event)
            if base and base.get("resident"):
                return f"撤了临时的那层；还剩{res_desc(base, tz, pw)}：要撤发 /{CMD} 常驻 取消。"
            if base:
                return (f"撤了上面那层；还剩{pw.r(base.get('role'))}「{pw.n(base.get('name'))}」设的「{MODE_NAME[base['mode']]}」，"
                        f"{pw.r(role)}撤不掉。")
            return "好，恢复正常了。" + (f"（QQ 禁言的记录也清了，{ban_tail}。）" if was_ban else "")
        if sub == "我":
            return self._cmd_me(event, not gid or event.is_private_chat())
        if sub and sub not in LOOK_SUBS:
            return self._cmd_help()  # 不认识的子命令（含「帮助」）；安静 / 静音要走 _cmd_run（这里改不了状态）
        head = f"鱼力max · 群管说了算 v{VERSION}" + ("" if self._on() else f"（{OFF_TEXT}）")
        pol = fk.reply_policy(event, self.context)
        if gid and pol.get("where") == "group":
            gk = self._gk(event)
            res = self.store.resident(gk)
            mark = f"（常驻「{MODE_NAME[res['mode']]}」中）" if res else ""  # 常驻档忘了关就会一直安静：头一行就写出来
            lines = [head + " · 本群" + mark + self._doc_head(gk)]  # 头一行带体检汇总（只算全局项和本群的）
            ht = self.holds.text(now)
            if ht:
                lines.append(ht + "（面板「这一阵」设的，到点自己恢复）")
            boss = bool(self._rank(event)[0])  # 群主 / 群管理员 / AstrBot 管理员才看得到「群管让它别理的」（C3）
            lines += status_lines(self.store, gk, now, tz, show=pw, ignore=self._hush_other_on() and boss)
            blocked = self._counts.line(self._log_key(gk), self._clock.day(now), skip=() if boss else (IGNORE,))
            if blocked:
                lines.append(blocked)  # 「今天拦下：安静 12 条、别接他 3 条」
            lines.append(f"能让它安静的：{self._allowed_text()}（@ 它或叫它名字说「安静点 / 闭嘴 / 可以说话了」，"
                         f"或者发 /{CMD} 安静 [时长]）")
            cl = self._custom_line()
            if cl:
                lines.append(cl)
            lines.append(f"/{CMD} 我：看你说安静算不算；/{CMD} 帮助：全部用法")
            return "\n".join(lines)
        # 私聊：跨群的列表（有哪些群、谁说过别接他）只给 AstrBot 管理员；别人只看跟自己有关的。群号、名字照样打码
        ht = self.holds.text(now) if pol.get("all_groups") else ""  # 「这一阵」（面板设的临时设置）也只给 AstrBot 管理员
        return "\n".join(
            [head + self._doc_head(None, all_=bool(pol.get("all_groups")))] + ([ht + "（面板「这一阵」设的，到点自己恢复）"] if ht else [])
            + private_status(self.store, str(event.get_sender_id() or ""), now, tz, admin=bool(pol.get("all_groups")), show=w,
                             ignore=self._hush_other_on())
        )

    # ───────── 体检（groupadmin-10，统一做法三）：/说了算 体检、开机日志、面板 doctor 接口、/说了算 头一行共用一份 ─────────
    # 只读：不调模型、不连外网（只看 aiocqhttp 的连接表，看不到再问一次本机协议端 get_login_info，带超时）、不改任何设置。
    # 这里只收集事实（_doctor_facts），怎么判在 core/checkup.py（纯函数），让路表在 core/yields.py
    def _schema(self):
        """_conf_schema.json（中文名、哪些是高级项）；读不了 → {}（体检照跑，配置项写键名）"""
        if self._schema_cache is None:
            try:
                self._schema_cache = json.loads((Path(__file__).resolve().parent / "_conf_schema.json").read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                self._schema_cache = {}
        return self._schema_cache if isinstance(self._schema_cache, dict) else {}

    def _all_platforms(self):
        """加载着的平台（不管是不是 QQ）；拿不到 → []"""
        try:
            return list(getattr(getattr(self.context, "platform_manager", None), "platform_insts", None) or [])
        except Exception:  # noqa: BLE001
            return []

    def _star_md(self, name):
        """装了、开着的插件的 metadata（StarMetadata：version、config、star_cls）；没装 / 没开 → None"""
        try:
            md = self.context.get_registered_star(name)
        except Exception:  # noqa: BLE001
            return None
        if md is None or not getattr(md, "activated", True):
            return None
        return md

    async def _probe_qq(self, max_age=DOC_CACHE_SEC):
        """QQ 连没连上（体检用）：先看 aiocqhttp 的反向 WebSocket 连接表（fk.connected_self_ids，不发请求）；看不到再问一次本机协议端
        get_login_info（带 DOC_PROBE_TIMEOUT 秒超时）。max_age 秒内查过的不再查 → {平台 id: {"ok", "n"（连着几个号）, "at"}}"""
        now, out = time.time(), {}
        for plat in self._platforms():
            try:
                pid = str(plat.meta().id or "")
            except Exception:  # noqa: BLE001
                continue
            old = self._probe.get(pid)
            if old and now - float(old.get("at") or 0) < max_age:
                out[pid] = old
                continue
            bot = self._bot(plat)
            ids = fk.connected_self_ids(bot) if bot is not None else []
            ok, n = bool(ids), len(ids)
            if not ok and bot is not None and callable(getattr(bot, "call_action", None)):
                try:
                    d = await fk.call_onebot(bot, "get_login_info", timeout=DOC_PROBE_TIMEOUT)
                    ok = isinstance(d, dict) and bool(d.get("user_id"))
                    n = 1 if ok else 0
                except asyncio.CancelledError:
                    raise
                except Exception:  # noqa: BLE001  没连上 / 超时
                    ok, n = False, 0
            out[pid] = {"ok": ok, "n": n, "at": now}
        self._probe = out
        return out

    def _doc_platforms(self):
        qq = []
        for plat in self._platforms():
            try:
                pr = self._probe.get(str(plat.meta().id or ""))
            except Exception:  # noqa: BLE001
                pr = None
            qq.append({"connected": pr.get("ok") if pr else None, "n": int((pr or {}).get("n") or 0)})
        try:
            conf = self.context.get_config().get("platform")
        except Exception:  # noqa: BLE001
            conf = None
        configured = None
        if isinstance(conf, list):
            configured = [{"type": str(c.get("type") or ""), "enable": c.get("enable", True)} for c in conf if callable(getattr(c, "get", None))]
        return {"qq": qq, "configured": configured}

    def _known_groups(self, cap=DOC_GROUPS_MAX):
        """这次运行知道的群（存档里有状态的、说过别接他的、群管让它别理的、这次运行说过话的）→ [「平台:群号」]，最多 cap 个"""
        keys = list(self.store.groups)
        keys += [h.rpartition("|")[0] for h in list(self.store.hush) + list(self.store.ignore)]
        keys += [k.rpartition("|")[0] for k in reversed(list(self._people))]
        out = []
        for k in keys:
            if k and ":" in k and k not in out:
                out.append(k)
                if len(out) >= cap:
                    break
        return out

    @staticmethod
    def _ai_on(cfg):
        ps = cfg.get("provider_settings") if callable(getattr(cfg, "get", None)) else None
        return not (callable(getattr(ps, "get", None)) and ps.get("enable", True) is False)

    def _doc_sessions(self):
        """同步的那一路（_doctor_sync 还没等到异步体检时用）：4.30 的会话覆盖（一.5 那三个键）—— 这次运行知道的群里，有效配置
        跟默认配置比：单独关了本插件（disabled_plugins）/ 关了 AI（provider_settings.enable）/ 停用了这个会话（id_blacklist）。
        4.29.4 要读 sp（异步）：这里给 None，等 _doctor 里 _doc_sessions_async 查过再有"""
        if getattr(self.context, "agent", None) is None:
            return None
        base_ai = self._ai_on(self.context.get_config() or {})
        groups, hits = self._known_groups(), []
        for gk in groups:
            pid, _, gid = gk.partition(":")
            umo = f"{pid}:GroupMessage:{gid}"
            try:
                c = self.context.get_config(umo=umo) or {}
                off = PLUGIN_NAME in [str(x) for x in (c.get("disabled_plugins") or [])]
                ps = c.get("platform_settings") or {}
                black_list = {str(x).strip() for x in (ps.get("id_blacklist") or [])} if callable(getattr(ps, "get", None)) else set()
                ai_off = base_ai and not self._ai_on(c)
            except Exception:  # noqa: BLE001  这个群读不到：跳过
                continue
            black = umo in black_list or gid in black_list
            if off or ai_off or black:
                hits.append({"show": self._mv.g(gk), "g": self._log_key(gk), "plugin_off": off, "llm_off": ai_off, "blacklisted": black,
                             "via": "disabled_plugins" if off else "blacklist" if black else "provider_settings.enable"})
        return {"checked": len(groups), "hits": hits, "via": "override"}

    async def _doc_sessions_async(self):
        """这次运行见过的群里，本插件 / AI 在那个会话里开没开（groupadmin-13 复查：两版都查）—— fk.session_allows(need_llm=True)：
        4.30 读会话覆盖（disabled_plugins / provider_settings.enable / platform_settings.id_blacklist）；4.29.4 读 WebUI
        「自定义规则」（会话管理）写进 sp 的 session_plugin_config / session_service_config（关了以后本插件的消息 handler 被过滤，
        _hook_ok 也让钩子什么都不做 —— 「这个群说安静为什么没用」）；两版都看配置文件的 plugin_set（没勾本插件 = 走这份配置的群都关了）
        和白名单。只读。全局就关了 AI 的不按群报（不是这个群单独关的）→ {"checked", "hits": [...], "via": "override" / "sp"}"""
        v430 = getattr(self.context, "agent", None) is not None
        try:
            base_ai = self._ai_on(self.context.get_config() or {})
        except Exception:  # noqa: BLE001
            base_ai = True
        groups, hits = self._known_groups(), []
        for gk in groups:
            pid, _, gid = gk.partition(":")
            umo = f"{pid}:GroupMessage:{gid}"
            try:
                ok, why, how = await fk.session_allows(self.context, umo, PLUGIN_NAME, need_llm=True)
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001  这个群读不到：跳过
                continue
            if ok:
                continue
            how, why = str(how or ""), str(why or "")
            llm = how == "provider_settings.enable" or (how == "session_service_config" and "AI" in why)
            if how == "provider_settings.enable" and not base_ai:
                continue  # 默认配置就关了 AI：不是这个群单独关的（AstrBot 设置那几项会说）
            hits.append({"show": self._mv.g(gk), "g": self._log_key(gk),
                         "plugin_off": how in ("disabled_plugins", "session_plugin_config", "plugin_set"), "llm_off": llm,
                         "blacklisted": how == "blacklist" or (how == "session_service_config" and not llm),
                         "not_listed": how == "whitelist", "via": how})
        return {"checked": len(groups), "hits": hits, "via": "override" if v430 else "sp"}

    def _sess_fact(self):
        """体检的 session 事实：异步体检（_doctor）查过的那份（两版都有）；还没查过 → 同步那一路（4.30 现读，4.29.4 → None）"""
        if self._sess is not None:
            return self._sess
        return self._doc_sessions()

    @staticmethod
    def _has_stop_turns():
        """active_event_registry.request_agent_stop_all 在不在（只看有没有，不调）"""
        try:
            mod = importlib.import_module("astrbot.core.utils.active_event_registry")
        except Exception:  # noqa: BLE001
            return False
        return callable(getattr(getattr(mod, "active_event_registry", None), "request_agent_stop_all", None))

    def _doc_caps(self):
        """一.5 表里本插件用到的几样能力，这一版走哪一路"""
        try:
            hc = dict(fk.host_caps(None) or {})
        except Exception:  # noqa: BLE001
            hc = {}
        steer = str(fk.steering_mode(self.context) or "")
        if getattr(self.context, "agent", None) is not None:
            busy = "runtimes" if self._runtimes() else "none"
        else:
            busy = "n/a"
        return {
            "temp_part": TextPart is not None and callable(getattr(TextPart, "mark_as_temp", None)),
            # 4.30：临时段下一轮不再喂给模型，但带着 _no_save 照样写进对话事件日志的数据库
            # （astr_agent_runtime/history.py:50、:101 的 include_temporary）；4.29.4 保存历史时丢掉
            "temp_logged": getattr(self.context, "agent", None) is not None,
            "steering": steer,
            "tool_hook": callable(getattr(filter, "on_using_llm_tool", None)),
            "stop_turns": self._has_stop_turns() if truthy(self.config.get("stop_inflight_on_mute"), False) else None,
            "web": bool(self._web_ok),
            "web_why": self._web_why,
            "busy": busy,
            "run_end_reason": bool(hc.get("run_end_reason")),
        }

    def _doc_judge(self):
        """问模型那一路：今天几次 / 上限、熔断（_judge_view）+ 选的模型在不在、AstrBot 配没配决策模型（只看有没有，不调）"""
        v = dict(self._judge_view())
        pid = str(self.config.get("judge_provider_id") or "").strip()
        pm = getattr(self.context, "provider_manager", None)
        dec = getattr(pm, "decision_provider_insts", None) if pm is not None else None
        inst = getattr(pm, "inst_map", None) if pm is not None else None
        v["pid_exists"] = fk.provider_exists(self.context, pid) if pid else None
        v["decision_ready"] = (len(dec) > 0) if isinstance(dec, (list, tuple)) else None
        v["providers_loaded"] = (len(inst) > 0) if hasattr(inst, "__len__") else None
        return v

    def _doc_store(self):
        now = time.time()
        try:
            mt = os.path.getmtime(self.state_file) if self.state_file.exists() else 0.0
        except OSError:
            mt = 0.0
        return {"health": self._store_health(), "last_write_hm": hhmm(mt, now, self._tz()) if mt else "",
                "last_write_ago": max(0.0, now - mt) if mt else 0}

    def _doc_tz(self):
        """AstrBot 配置的时区：本插件认不认得（ZoneInfo）、fk.Clock.doctor() 怎么说（不加 tzdata 依赖，只提示）"""
        try:
            name = str(self.context.get_config().get("timezone") or "").strip()
        except Exception:  # noqa: BLE001
            name = ""
        zi = None
        if name:
            try:
                from zoneinfo import ZoneInfo

                ZoneInfo(name)
                zi = True
            except Exception:  # noqa: BLE001  没装 tzdata / 写错
                zi = False
        try:
            doc = str(self._clock.doctor() or "")
        except Exception:  # noqa: BLE001
            doc = ""
        return {"name": name, "zoneinfo_ok": zi, "doctor": doc}

    def _astr_profiles(self):
        """AstrBot 的每一份配置文件 → [{"name", "cfg"}]（默认那份在前；活人感的做法）；拿不到就只看默认配置"""
        out = []
        try:
            acm = getattr(self.context, "astrbot_config_mgr", None)
            confs = dict(getattr(acm, "confs", None) or {})
            names = {}
            try:
                for info in acm.get_conf_list():
                    names[str(info.get("id"))] = str(info.get("name") or "")
            except Exception:  # noqa: BLE001  拿不到名字就用 id 的前几位
                pass
            for cid, conf in sorted(confs.items(), key=lambda kv: kv[0] != "default"):
                out.append({"name": "默认" if cid == "default" else (names.get(cid) or str(cid)[:8]), "cfg": conf})
        except Exception:  # noqa: BLE001
            out = []
        if not out:
            try:
                out = [{"name": "默认", "cfg": self.context.get_config()}]
            except Exception:  # noqa: BLE001
                out = []
        return out

    def _doc_yields(self):
        """让路表（core/yields.KNOWN）对照装了并启用的插件（fk.find_installed）。有插件装卸的钩子：缓存，装卸时作废；没有：每次现算"""
        if self._yields is None or not _HAS_PLUGIN_HOOKS:
            self._yields = YT.detect(lambda needles: fk.find_installed(self.context, needles))
        out = []
        for r in self._yields:
            r = dict(r)
            if r.get("key") in YT.TALKS:
                # 那个功能开没开每次现读它的配置（不进缓存：它的配置随时会改）；读不到 → None，体检照报建议
                md = self._star_md(r.get("found"))
                cfg = getattr(md, "config", None) if md is not None else None
                if cfg is None and md is not None:
                    cfg = getattr(getattr(md, "star_cls", None), "config", None)
                r["on"] = YT.talks_on(r["key"], cfg)
            out.append(r)
        return out

    def _doc_angel(self):
        """天使之心的掌嘴词（core/angel_mute.slap_words，只读）：没装 → None；按这次运行知道的第一个群读（群模板可能不一样）"""
        star = self._angel()
        if star is None:
            return {"words": None}
        groups = self._known_groups(1)
        if groups:
            pid, _, gid = groups[0].partition(":")
            umo = f"{pid}:GroupMessage:{gid}"
        else:
            umo = "aiocqhttp:GroupMessage:0"  # 不给空的 chat_id（它会记一行 warning），给个没绑模板的：读到的是全局那份
        return {"words": slap_words(star, umo)}

    def _doc_family(self):
        """兄弟插件：认 AI（is_bot 在不在）、活人感（版本、冷场试探 / 收尾开没开 —— 只读它的配置）、掉线补回"""
        ag, al = self._star_md(AIGUARD), self._star_md(ALIVE)
        talks = None
        if al is not None:
            cfg = getattr(al, "config", None)
            if cfg is None:
                cfg = getattr(getattr(al, "star_cls", None), "config", None)
            talks = YT.alive_talks(cfg)
        return {
            "aiguard": {"installed": ag is not None, "api": callable(getattr(getattr(ag, "star_cls", None), "is_bot", None))},
            "alive": {"installed": al is not None, "version": str(getattr(al, "version", "") or "") if al is not None else "",
                      "talks": talks},
            "catchup": {"installed": self._star_md(CATCHUP) is not None},
        }

    def _doc_custom(self):
        keys = [str_list(self.config.get(k)) for k in ("extra_quiet_words", "extra_mute_words", "extra_restore_words")]
        cw = self._custom()
        rep = self._cw_report if any(keys) else {}
        n = sum(len(cw.shown.get(k) or []) for k in ("quiet", "mute", "restore")) if cw else 0
        return {"configured": any(keys), "count": n, "skipped": list(rep.get("skipped") or []),
                "conflicts": list(rep.get("conflicts") or [])}

    def _doc_resident(self):
        tz, w, out = self._tz(), self._mv, []
        for gk in list(self.store.groups):
            res = self.store.resident(gk)
            if res is None:
                continue
            out.append({"show": w.g(gk), "g": self._log_key(gk), "mode": res.get("mode"),
                        "by": f"{res.get('role') or ''}「{w.n(res.get('name'))}」", "t_text": mmdd(res.get("t"), tz)})
            if len(out) >= DOC_GROUPS_MAX:
                break
        return out

    def _doc_tasks(self):
        """今天（按 AstrBot 的时区）静音中放行 / 拦下的定时、后台任务（core/counts：所有群加起来，只有数）"""
        c = self._counts
        if c.day != self._clock.day(time.time()):
            return {"let": 0, "blocked": 0}
        return {"let": sum(int(r.get("let") or 0) for r in c.by.values()),
                "blocked": sum(int((r.get("n") or {}).get("定时任务") or 0) for r in c.by.values())}

    def _doc_react(self):
        """贴表情回执（groupadmin-05）：开没开、这次运行贴上 / 没贴上几次、上次的错、有几个号连着贴不上正停着（体检 own.react 用）"""
        now = time.time()
        paused = 0
        for v in list(self._react_fail.values()):
            try:
                paused += 1 if float(v[1] or 0) > now else 0
            except (TypeError, ValueError, IndexError):
                continue
        return {"on": truthy(self.config.get("react_on_change"), True),
                "muted_on": truthy(self.config.get("react_when_muted_at"), False),
                "ok": int(self._react_stat.get("ok", 0)), "fail": int(self._react_stat.get("fail", 0)),
                "last_err": str(self._react_stat.get("last_err") or "")[:40], "paused": paused}

    def _doctor_facts(self, booting=False):
        """体检要的事实（core/checkup.py 文件头写着每一样的格式）。某一样读不出来 → CK.Err（用到它的那几项变「查不了」）"""

        def safe(fn):
            try:
                return fn()
            except Exception as e:  # noqa: BLE001
                return CK.Err(type(e).__name__)

        now = time.time()
        day = self._clock.day(now)
        return {
            "plugin": PLUGIN_NAME,
            "name": DISPLAY,
            "version": f"v{VERSION}",
            "at": int(now),
            "booting": bool(booting),
            "astrbot": safe(fk.astrbot_version),
            "config": safe(lambda: dict(self.config or {})),
            "schema": self._schema(),
            "platforms": safe(self._doc_platforms),
            "session": safe(self._sess_fact),
            "caps": safe(self._doc_caps),
            "judge": safe(self._doc_judge),
            "store": safe(self._doc_store),
            "tz": safe(self._doc_tz),
            "profiles": safe(self._astr_profiles),
            "stream_seen": sum(1 for d in list(self._stream_day.values()) if d == day),
            "yields": safe(self._doc_yields),
            "angel": safe(self._doc_angel),
            "family": safe(self._doc_family),
            "custom": safe(self._doc_custom),
            "resident": safe(self._doc_resident),
            "tasks": safe(self._doc_tasks),
            "react": safe(self._doc_react),
        }

    def _doctor_now(self, booting=False):
        """现在就体检一遍（不等协议端：QQ 连没连上用上次 _probe_qq 查的）→ 三.2 的结构"""
        try:
            return CK.run_all(self._doctor_facts(booting))
        except Exception as e:  # noqa: BLE001  不该发生（单项出错 run_all 自己兜着）：给一份空的
            self._warn(f"体检出错（不影响使用）：{e!r}")
            return CK.run_all({"plugin": PLUGIN_NAME, "name": DISPLAY, "version": f"v{VERSION}", "at": int(time.time())}, checks=())

    async def _doctor(self, *, force=False, booting=False):
        """体检 → 三.2 的结构。结果缓存 DOC_CACHE_SEC 秒（force=True 不用缓存、QQ 连没连上也重查）；
        booting=True（冷启动开机那一次：平台、模型还没加载）不进缓存"""
        d = self._doc
        if not force and not booting and d and d[2] and time.time() - d[0] < DOC_CACHE_SEC:
            return d[1]
        try:
            await self._probe_qq(max_age=0 if force else DOC_CACHE_SEC)
        except asyncio.CancelledError:
            raise
        except Exception as e:  # noqa: BLE001
            self._log(f"体检：查 QQ 连没连上出错（{type(e).__name__}）", level="debug")
        try:  # 按会话关了本插件 / AI（两版都查：4.30 会话覆盖，4.29.4 sp 里的「自定义规则」，再加 plugin_set、白名单）
            self._sess = await self._doc_sessions_async()
        except asyncio.CancelledError:
            raise
        except Exception as e:  # noqa: BLE001  这一项变「查不了」
            self._sess = CK.Err(type(e).__name__)
        rep = self._doctor_now(booting)
        if not booting:
            self._doc = (time.time(), rep, True)
        return rep

    def _doctor_sync(self):
        """不等协议端的那一版（/说了算 头一行、面板体检条用）：60 秒内有结果就用；没有就现算一份（不查 QQ 连没连上，用上次的）"""
        d = self._doc
        if d and time.time() - d[0] < DOC_CACHE_SEC:
            return d[1]
        rep = self._doctor_now()
        self._doc = (time.time(), rep, False)
        return rep

    def _doc_items(self, rep, gk=None, all_=False):
        """这个人这次能看的那几项：all_（私聊里的 AstrBot 管理员、面板）→ 全部；群里（gk = 这个群）→ 全局项 + 本群的；
        私聊里别人（gk 空）→ 只有全局项（三.2：群里发指令只给 global 和本群的）"""
        items = list((rep or {}).get("items") or [])
        if all_:
            return items
        key = self._log_key(gk) if gk else ""
        return [x for x in items if x.get("scope") == "global" or (key and x.get("_g") == key)]

    def _doc_head(self, gk=None, all_=False):
        """/说了算 头一行后面接的那段（十.1，fishkit.check_status_line）：「 · 体检：正常」/
        「 · 体检：有 1 件事要处理、2 条建议（发 /说了算 体检 看）」；出错 → ''"""
        try:
            items = self._doc_items(self._doctor_sync(), gk, all_)
            return " · " + fk.check_status_line(fk.check_counts(items), f"/{CMD} 体检")
        except Exception as e:  # noqa: BLE001
            self._warn(f"算体检汇总出错（不影响使用）：{e!r}")
            return ""

    def _doc_brief(self):
        """state 里顺带的体检汇总：{error, warn, info, ok, skip, at, headline}（面板外壳的状态块读 doctor 接口；这份给别的地方看）；
        出错 → None"""
        try:
            rep = self._doctor_sync()
            items = list(rep.get("items") or [])
            c = fk.check_counts(items)
            return dict(c, at=int(rep.get("at") or 0), headline=CK.scrub(fk.check_headline(c, items)))
        except Exception:  # noqa: BLE001
            return None

    def _doc_gap(self, key, now):
        """同一个群（私聊：同一个人）DOC_GAP_SEC 秒只回一次 → 这次能不能回（能 → 记下时间）"""
        last = self._doc_said.get(key)
        if last is not None and now - last < DOC_GAP_SEC:
            return False
        self._doc_said[key] = now
        _trim(self._doc_said, CACHE_MAX, lambda t: t)
        return True

    async def _cmd_checkup(self, event):
        """/说了算 体检（groupadmin-10）：只读。AstrBot 管理员哪里都能用（私聊里看全部）；群主 / 群管理员（QQ 给的身份）在本群能用；
        群里发的只给全局项和本群的（三.2，AstrBot 管理员在群里也一样：跨群的只在私聊给）；别人回一句不给看；认 AI 认出来的别家 AI 也不给。
        同一个群 30 秒只回一次（返回 None = 这次不回）；结果缓存 60 秒"""
        gid = str(event.get_group_id() or "")
        priv = (not gid) or bool(event.is_private_chat())
        uid = fk.sender_id_of(event)
        astr = self._astr_admin(event)
        ok = not self._is_ai(uid) and (astr or (not priv and self._role(event) in ("owner", "admin")))
        gk = "" if priv else self._gk(event)
        now = time.time()
        if not ok:
            if not self._doc_gap(("deny", gk, uid), now):
                return None
            return "体检只给群主、群管理员和 AstrBot 管理员看。"
        if not self._doc_gap(("doc", gk or f"p:{uid}"), now):
            return None
        rep = await self._doctor()
        items = self._doc_items(rep, gk or None, all_=priv)
        # 十.1 的聊天格式（fishkit.check_chat）：只列要处理 / 建议，群里最多 6 条；提示、正常只数个数
        return fk.check_chat(dict(rep, items=items), limit=DOC_PRIVATE_MAX if priv else fk.CHECK_CHAT_MAX, panel=self._web_ok,
                             tips=2, panel_at=fk.panel_where(DISPLAY, plugin=PLUGIN_NAME)["text"])

    async def _boot_doctor(self, why="开机", *, booting=False, delay=0.0):
        """开机（initialize 之后）、平台加载完（on_platform_loaded 之后 DOC_BOOT_DELAY 秒）各跑一次体检：只把错误 / 警告写进日志
        （一条一行，再加一行汇总）；同一行 DOC_RELOG_SEC 秒内记过就不再记 → 这次的结果（出错 → None）"""
        try:
            if delay:
                await asyncio.sleep(delay)
            if self._closed:
                return None
            rep = await self._doctor(force=True, booting=booting)
            lines = fk.check_log(rep, cmd=f"/{CMD} 体检", why=why)  # 只写要处理 / 建议（提示不写成警告），最后一行汇总
            now = time.time()
            for ln in lines[:-1]:
                if now - self._doc_logged.get(ln, -1e9) < DOC_RELOG_SEC:
                    continue
                self._doc_logged[ln] = now
                self._log(ln, level="warning")
            _trim(self._doc_logged, CACHE_MAX, lambda t: t)
            self._log(lines[-1])
            return rep
        except asyncio.CancelledError:
            raise
        except Exception as e:  # noqa: BLE001
            self._warn(f"体检出错（不影响使用）：{e!r}")
            return None

    # ───────── 面板（AstrBot WebUI → 插件 → 打开页面；groupadmin-11，统一做法四）─────────
    # 四个接口：state（GET，总览，便宜，轮询用：不打 QQ）、doctor（GET，体检，缓存 60 秒）、spend（GET，花费页）、
    # action（POST {op, …}，op 白名单 WEB_OPS）。返回 {"status": "ok", "data": …} / {"status": "error", "message": "一句人话"}
    # （AstrBot 的桥只把 data 交给页面：要给页面看的那句话另放进 data["msg"]）。
    # 默认打码；带 full=1（「显示完整号码」开着，5 分钟）才在同一条里加原号、原名、完整群名。按钮只传 ref，后端认回群 / 人。
    # 写操作走 AstrBot 自带的鉴权（register_web_api），做完记一笔打码的「最近发生的」（同一行进日志）；都撤得回，不要确认码；
    # 面板不改 AstrBot 和插件的配置（四.6）
    def _register_web(self):
        try:
            if importlib.util.find_spec("astrbot.api.web") is None:  # 4.29 以后才有：老版本就不开面板
                self._web_why = "这个 AstrBot 没有 astrbot.api.web"
                return
        except Exception as e:
            self._web_why = f"astrbot.api.web 找不到（{type(e).__name__}）"
            return
        try:
            self.context.register_web_api(f"/{PLUGIN_NAME}/state", self.web_state, ["GET"], "群管说了算：状态")
            self.context.register_web_api(f"/{PLUGIN_NAME}/action", self.web_action, ["POST"], "群管说了算：面板操作")
        except Exception as e:  # noqa: BLE001  注册不上：不开面板（体检「面板不可用」那一条写原因）
            self._web_why = f"面板接口注册不上（{type(e).__name__}）"
            return
        self._web_ok = True
        for route, fn, what in (("doctor", self.web_doctor, "体检"), ("spend", self.web_spend, "花费")):
            try:  # 体检（groupadmin-10）、花费页（四.5）：注册不上不连累别的
                self.context.register_web_api(f"/{PLUGIN_NAME}/{route}", fn, ["GET"], f"群管说了算：{what}")
            except Exception as e:  # noqa: BLE001
                self._warn(f"面板「{what}」接口没注册上：{e!r}")

    @staticmethod
    def _raw_of(m, keys=(("raw_by", "name"), ("raw_by_id", "by"))):
        """「显示完整号码」开着时，一条记录另给的原名、原号（谁设的；面板里设的写「面板」）"""
        return {k: (one_line(m.get(src), 24) if k == "raw_by" else str(m.get(src) or "")) for k, src in keys}

    def _state_row(self, gk, now, tz, w, full=False):
        """有状态的一个群（安静 / 静音 / 常驻档 / 禁言 / 别接他 / 别理他）→ 面板一行（B5 时的字段原样留着）。
        常驻档（groupadmin-06）：mode 是常驻档时 until = 0、until_text「常驻」、left = 0、resident_only = True；另给 resident
        （{mode, mode_name, by, t_text}，没有 = None）。群管让它别理的人：ignore（跟 hush 一样的写法，ref 是「i:…」）。
        full=True：谁设的、说了别接他的人、被别理的人另加 raw_by / raw_by_id / raw_name / raw_id（resident 里也加）"""
        m = self.store.mode(gk, now)
        b = self.store.ban(gk, now)
        res = self.store.resident(gk)
        only_res = bool(m and m.get("resident"))
        temp = m if m and not only_res else None
        hush, ignore = [], []
        for u, h in self.store.hushed_in(gk, now):
            x = {"name": w.n(h.get("name")), "show": w.u(u), "ref": self.masker.ref("h", f"{gk}|{u}"),
                 "until_text": hhmm(h["until"], now, tz)}
            if full:
                x.update(raw_name=one_line(h.get("name"), 24), raw_id=str(u))
            hush.append(x)
        for u, h in self.store.ignored_in(gk, now):
            x = {"name": w.n(h.get("name")), "show": w.u(u), "ref": self.masker.ref("i", f"{gk}|{u}"),
                 "until_text": hhmm(h["until"], now, tz), "by": f"{h.get('role')}「{w.n(h.get('by_name'))}」"}
            if full:
                x.update(raw_name=one_line(h.get("name"), 24), raw_id=str(u),
                         **self._raw_of(h, (("raw_by", "by_name"), ("raw_by_id", "by"))))
            ignore.append(x)
        row = {
            "show": w.g(gk),
            "ref": self.masker.ref("k", gk),
            "mode": m["mode"] if m else None,
            "mode_name": MODE_NAME[m["mode"]] if m else "正常",
            "until": float(temp["until"]) if temp else 0,
            "until_text": hhmm(temp["until"], now, tz) if temp else ("常驻" if only_res else ""),
            "left": int(temp["until"] - now) if temp else 0,
            "by": f"{m.get('role')}「{w.n(m.get('name'))}」" if m else "",
            "said": fk.clip(mask_ats(m.get("said")), 60) if m and m.get("said") else "",
            "resident_only": only_res,
            "resident": (
                {"mode": res["mode"], "mode_name": MODE_NAME[res["mode"]], "by": f"{res.get('role')}「{w.n(res.get('name'))}」",
                 "t_text": mmdd(res.get("t"), tz)}
                if res
                else None
            ),
            "ban": (
                {"whole": b["whole"], "until_text": "等解除" if b["whole"] else hhmm(b["self_until"], now, tz)}
                if b
                else None
            ),
            "hush": hush,
            "ignore": ignore,
        }
        if full:
            if m:
                row.update(self._raw_of(m))
            if res is not None:
                row["resident"].update(self._raw_of(res))
        return row

    def _blank_row(self, show, ref=""):
        """没有状态的群（群列表里的、今天拦过的）：跟有状态的那一行一样的键"""
        return {"show": show, "ref": ref, "mode": None, "mode_name": "正常", "until": 0, "until_text": "", "left": 0, "by": "",
                "said": "", "resident_only": False, "resident": None, "ban": None, "hush": [], "ignore": []}

    def _bot_roles(self):
        """它在各个群的身份（_cards 缓存里有的才有：查名片时顺手记的；没查过的群没有）→ {「平台:群号」: owner / admin / member}"""
        best = {}
        for k, v in list(self._cards.items()):
            try:
                gk, t, role = str(k).split("|", 1)[0], float(v[0]), str(v[2] or "")
            except Exception:  # noqa: BLE001
                continue
            if role and (gk not in best or t > best[gk][0]):
                best[gk] = (t, role)
        return {g: r for g, (_t, r) in best.items()}

    def _panel_groups(self, rows, now, day, tz, w, full=False):
        """群列表（state 的 groups）：有状态的 + 群列表里的（get_group_list，缓存 10 分钟）+ 今天拦过的；
        排序：有状态的 > 今天拦过的 > 其他（core/panel.sort_groups）。每一行另带：打码的群名 name（前 2 个字 + …）、在不在
        群列表里 known、它在群里的身份 bot_role（有 _cards 缓存才有）、今天各原因拦了几条 blocked / blocked_n / let、
        最近 10 条原因 recent（人、原话存的时候就打过码）。今天拦过、但这次运行对不上是哪个群的（重启以后群列表还没取）：
        只给编号和数，ref 空着（没有按钮），lost = True。full=True：另加 raw_id（群号）/ platform / raw_name（完整群名）。
        → (最多 PANEL_GROUPS_MAX 行, 没列出来的个数)"""
        known = self._known.get("groups") or {}
        roles = self._bot_roles()
        c = self._counts
        listed = list(rows) + [g for g in known if g not in rows]
        lk = {gk: self._log_key(gk) for gk in listed}  # 「平台:群号」→ masker.key（今天的数按群键记）
        lost, have = [], set(lk.values())
        need = [k for k in (list(c.by) if c.day == day else []) if k not in have]
        if need:  # 今天拦过、又不在上面的：在这次运行见过的群里按群键对回是哪个群（每个群只算一次）
            pool = dict.fromkeys(list(self.store.groups) + [h.rpartition("|")[0] for h in list(self.store.hush) + list(self.store.ignore)]
                                 + [k.rpartition("|")[0] for k in list(self._people)] + [str(k).split("|", 1)[0] for k in list(self._cards)])
            keys = {}
            for gk in pool:
                if gk and ":" in gk and gk not in lk:
                    keys.setdefault(self._log_key(gk), gk)
            for key in need:
                gk = keys.get(key)
                if gk is None or gk in lk:
                    lost.append(key)
                else:
                    listed.append(gk)
                    lk[gk] = key
        out, later = [], {}  # later：没有状态的那几行 → 它的群（ref 等排完、截完再发：只给真列出来的登记，不挤掉 Masker 的 ref 表）
        for gk in listed:
            row = rows.get(gk)
            if row is None:
                row = self._blank_row(w.g(gk))
                later[id(row)] = gk
            info = known.get(gk) or {}
            self._row_more(row, lk[gk], info, roles.get(gk, ""), day, now, tz, state=gk in rows, known=gk in known)
            if full:
                pid, _, gid = gk.partition(":")
                row.update(raw_id=gid, platform=pid, raw_name=P.full_group_name(info.get("name")))
            out.append(row)
        for key in lost:
            row = self._blank_row(str((c.by.get(key) or {}).get("show") or "群#?"))
            self._row_more(row, key, {}, "", day, now, tz, state=False, known=False)
            row["lost"] = True
            out.append(row)
        out = P.sort_groups(out)
        shown = out[:PANEL_GROUPS_MAX]
        for row in shown:
            gk = later.get(id(row))
            if gk:
                row["ref"] = self.masker.ref("k", gk)
        return shown, max(0, len(out) - PANEL_GROUPS_MAX)

    def _row_more(self, row, key, info, role, day, now, tz, *, state, known):
        c = self._counts
        n = c.today(key, day)
        try:
            members = int(info.get("members") or 0)
        except (TypeError, ValueError):
            members = 0
        row.update({
            "name": P.mask_group_name(info.get("name")),
            "members": members,
            "known": bool(known),
            "state": bool(state),
            "bot_role": role,
            "bot_role_name": P.bot_role_name(role),
            "blocked": n,
            "blocked_n": sum(n.values()),
            "let": c.let_today(key, day),
            "recent": P.recent_rows(c.group_recent(key), now, tz),
        })

    def _known_meta(self, now):
        k = self._known
        at, t = float(k.get("at") or 0), k.get("task")
        return {"n": len(k.get("groups") or {}), "at": int(at), "age_text": P.ago_text(now - at) if at else "还没取过",
                "busy": bool(t is not None and not t.done()), "why": fk.clip(k.get("why"), 80)}

    def _astrbot_ver(self):
        """AstrBot 的版本（统一做法四.7：在插件进程里读 astrbot.core.config.default.VERSION，两版都有；读不到退回
        astrbot.__version__；都没有 → ''）。读到一次就记住"""
        if self._astr_ver:
            return self._astr_ver
        v = ""
        try:
            from astrbot.core.config.default import VERSION as ASTR_VERSION

            v = str(ASTR_VERSION or "")
        except Exception:  # noqa: BLE001
            v = ""
        if not v:
            try:
                v = str(fk.astrbot_version() or "")
            except Exception:  # noqa: BLE001
                v = ""
        v = fk.clip(v, 24)
        if v:
            self._astr_ver = v
        return v

    def snapshot(self, full=False):
        """面板 state 的数据（统一做法四.2）。默认打码：群给 show（群#k3fa）、打码的群名（前 2 个字 + …）和 ref（按钮用，
        后端认得回原来的群）；人给名字首字、人#xxxx 和 ref；谁设的、原话打码（原话 60 个字）。full=True（「显示完整号码」开着）：
        同一条里另加 raw_id / raw_name / 完整群名（_state_row、_panel_groups）。B5 / B7 时写的字段原样留着；JSON 里不会出现无穷大。
        另给：name / astrbot（顶栏）、cards（今天的数字卡片）、known（群列表取过没有）、groups_more（没列出来的群）"""
        now, tz, w = time.time(), self._tz(), self._mv
        day = self._clock.day(now)
        rows = {gk: self._state_row(gk, now, tz, w, full) for gk in self.store.groups_with_state(now)}
        try:
            raw_left = int(self._raw.left())
        except Exception:  # noqa: BLE001
            raw_left = 0
        c = self._counts
        blocked = {  # 今天拦下了几条（群只给显示编号，人、原话存的时候就打过码）
            "day": day,
            "total": c.total(day),
            "groups": [{"show": r.get("show") or "群#?", "n": c.today(k, day), "let": c.let_today(k, day)}
                       for k, r in (c.by.items() if c.day == day else [])],
            "recent": [{"t": x.get("t"), "show": x.get("show"), "why": x.get("why"), "who": x.get("who"),
                        "said": fk.scrub_digits(x.get("said")), "from": x.get("from")} for x in c.recent_of()],
        }
        groups, more = self._panel_groups(rows, now, day, tz, w, full)
        jv = self._judge_view(now)
        total = blocked["total"]
        cards = {  # 今天的数字卡片（四.3）
            "blocked": {x: n for x, n in total.items() if x != COUNT_LET},
            "blocked_n": sum(n for x, n in total.items() if x != COUNT_LET),
            "let": int(total.get(COUNT_LET, 0)),
            "judge_today": jv["today"],
            "judge_max": jv["max"],
            "judge_on": jv["on"],
            "groups_state": len(rows),
            "quiet": sum(1 for r in rows.values() if r["mode"] == "quiet"),
            "mute": sum(1 for r in rows.values() if r["mode"] == "mute"),
            "resident": sum(1 for r in rows.values() if r["resident"]),
            "banned": sum(1 for r in rows.values() if r["ban"]),
            "hushed": sum(len(r["hush"]) for r in rows.values()),
            "ignored": sum(len(r["ignore"]) for r in rows.values()),
        }
        return {
            "version": VERSION,
            "name": DISPLAY,
            "astrbot": self._astrbot_ver(),
            "enabled": self._on(),
            "allowed": self._allowed_text(),
            "at": int(now),
            "full": bool(full),
            "full_left": max(0, int(self._full_until - now)) if full else 0,
            "cards": cards,
            "groups": groups,
            "groups_more": more,
            "known": self._known_meta(now),
            "log": [{"t": e.get("t"), "text": fk.scrub_digits(e.get("text"))} for e in list(self.store.log)[-40:][::-1]],
            "log_raw_left": raw_left,  # 「日志写完整群号和原话」还剩几秒（0 = 关着 / 过期了）
            "judge": jv,  # 拿不准时问模型：今天几次 / 上限、token、钱、停没停
            "blocked": blocked,
            "store": {"schema": SCHEMA, "health": self._store_health()},  # 存档有没有问题（'' = 正常）
            "config": {
                "quiet_default_min": self._c("quiet_default_min", 30, 1, 1440),
                "max_hours": self._c("max_hours", 24, 0.1, 720),
                "hush_hours": self._c("hush_hours", 24, 0.1, 168),
                "hush_other_on": self._hush_other_on(),
                "hush_other_min": int(self._hush_other_sec() // 60),
                "resident_admin_ok": self._resident_admin_ok(),
                "stop_inflight_on_mute": truthy(self.config.get("stop_inflight_on_mute"), False),
                "mute_blocks_tasks": self._mute_blocks_tasks(),
                "use_llm": truthy(self.config.get("use_llm"), False),
                "judge_daily_max": self._judge_cap(),
                "judge_timeout_sec": self._judge_timeout(),
                "notice": truthy(self.config.get("notice"), False),
                "react_on_change": truthy(self.config.get("react_on_change"), True),
                "react_when_muted_at": truthy(self.config.get("react_when_muted_at"), False),
                "log_raw": truthy(self.config.get("log_raw"), False),
            },
            "react": {"ok": int(self._react_stat.get("ok", 0)), "fail": int(self._react_stat.get("fail", 0)),
                      "last_err": str(self._react_stat.get("last_err") or "")[:40]},  # 这次运行贴表情贴上 / 没贴上几次（体检、面板用）
            "doctor": self._doc_brief(),  # 体检条（四.3）：几项错误 / 警告 / 提示 + 最要紧的 3 条标题；明细走 doctor 接口
            # 「这一阵」（v0.3.0，统一做法十一.3）：现在临时生效的（面板设的）、选群下拉（见过的群 + 群列表）、「别理谁」下拉、时长档
            "holds": self._holds_view(now, w),
            "all": self._all_view(now),
            "seen": self._seen_view(full),
            "people": self._people_view(),
            "hold_cfg": self._hold_cfg(),
            "conf_overridden": self._confedit().overridden(now),  # 面板改过、又被开着的配置弹窗盖回去的（顶上挂一条）
        }

    # ───────── 面板：「这一阵」（统一做法十一.3）─────────
    def _holds_view(self, now, w):
        """「现在临时生效的」：所有群那层（fk.Holds）+ 面板给单个群设的临时安静 / 静音（最上面那层是面板设的）+ 面板设的「别理他」。
        每行 fishkit Holds.view() 的写法，带撤销（所有群 → unhold；单个群 → clear；别理他 → unignore），只有 ref 和打码的编号"""
        rows = [dict(r, where="所有群") for r in self.holds.view(now)["rows"]]
        for gk in list(self.store.groups):
            c = self.store.temp_chain(gk, now)
            if not c or c[0].get("by") != PANEL_BY:
                continue
            m, ref = c[0], self.masker.ref("k", gk)
            rows.append({"id": ref, "kind": m["mode"], "what": MODE_NAME[m["mode"]], "where": w.g(gk), "gk": ref, "show": w.g(gk),
                         "until": int(float(m["until"])), "until_text": fk.until_text(float(m["until"]), now, self._clock),
                         "left": max(0, int(float(m["until"]) - now)), "by": PANEL_BY, "at": int(float(m.get("t") or now)),
                         "undo": {"op": "clear", "ref": ref}})
        for k, h in list(self.store.ignore.items()):
            if not isinstance(h, dict) or h.get("by") != PANEL_BY or float(h.get("until") or 0) <= now:
                continue
            gk, _, uid = k.rpartition("|")
            ref = self.masker.ref("i", k)
            rows.append({"id": ref, "kind": "ignore", "what": "别理" + w.who(h.get("name"), uid), "where": w.g(gk), "gk": ref,
                         "show": w.g(gk), "until": int(float(h["until"])),
                         "until_text": fk.until_text(float(h["until"]), now, self._clock),
                         "left": max(0, int(float(h["until"]) - now)), "by": PANEL_BY, "at": int(float(h.get("t") or now)),
                         "undo": {"op": "unignore", "ref": ref}})
        rows.sort(key=lambda r: (r["until"], r["id"]))
        return {"rows": rows, "n": len(rows)}

    def _all_view(self, now):
        """「所有群」那一层（有状态的群那一块第一行用）→ {"mode", "mode_name", "until_text", "left"} / None"""
        al = self.store.all_mode(now)
        if al is None:
            return None
        return {"mode": al["mode"], "mode_name": MODE_NAME[al["mode"]], "until": int(al["until"]),
                "until_text": fk.until_text(float(al["until"]), now, self._clock), "left": max(0, int(al["until"] - now))}

    def _seen_view(self, full=False):
        """选群下拉：见过的群（fk.SeenGroups，重启不空）+ 群列表里别的群 → [{ref, show, name}]（ref 是面板按钮认的「k:…」）"""
        out = list(self.seen.view(full=full))
        have = {r["ref"] for r in out}
        for gk, info in list((self._known.get("groups") or {}).items())[:300]:
            ref = self.masker.key("k", gk)  # 不登记进 Masker 的 ref 表（不挤掉别的）；按钮带回来 _from_ref 照样认得
            if ref in have:
                continue
            row = {"ref": ref, "show": self._mv.g(gk), "name": P.mask_group_name((info or {}).get("name"))}
            if full:
                row.update(raw_id=gk.partition(":")[2], raw_name=P.full_group_name((info or {}).get("name")))
            out.append(row)
            have.add(ref)
        return out

    def _people_view(self):
        """「别理谁」下拉：这次运行在群里说过话的人（新的在前，最多 PEOPLE_PANEL 个）→ [{ref（「i:…」= 群 + 人）, show, name}]。
        只在内存里（重启后要等他们再说话）；按钮只带 ref"""
        out = []
        for k in reversed(list(self._people)):
            gk, _, uid = k.rpartition("|")
            if not gk or not uid:
                continue
            out.append({"ref": self.masker.ref("i", k), "show": self._mv.who(self._people.get(k), uid), "name": self._mv.g(gk)})
            if len(out) >= PEOPLE_PANEL:
                break
        return out

    def _hold_cfg(self):
        """「这一阵」的时长档（小时）：没说多久时的默认时长 + 1 / 2 / 4 / 8 / 24 小时（超过「安静 / 静音最长几小时」的不列）+ 到明早 8 点"""
        d = self._c("quiet_default_min", 30, 1, 1440) / 60
        mx = self._c("max_hours", 24, 0.1, 720)
        hs = sorted({round(d, 4)} | set(HOLD_HOURS))
        hs = [h for h in hs if h <= mx + 1e-9] or [round(mx, 4)]
        return {"hours": hs + ["morning"], "default": round(min(d, mx), 4), "max": mx}

    # ───────── 面板：群列表（get_group_list，缓存 10 分钟，只在打开面板 / 点「刷新群列表」时取）─────────
    def _known_kick(self, force=False):
        """该取就排上一次（后台跑）→ 正在取的那个任务；缓存还新（force=False：KNOWN_SEC 秒内取过；force=True：KNOWN_GAP 秒内）
        或者没有事件循环 → None。正在取就用那一次，不再排"""
        k = self._known
        t = k.get("task")
        if t is not None and not t.done():
            return t
        if time.time() - float(k.get("at") or 0) < (KNOWN_GAP if force else KNOWN_SEC):
            return None
        t = self._spawn(self._fetch_known())
        k["task"] = t
        return t

    async def _known_refresh(self, force=False, wait=None):
        """打开面板（force=False）/ 点「刷新群列表」（force=True）：该取就取，最多等 wait 秒（默认 KNOWN_WAIT），等不到照样在后台取完
        （下次轮询就有）→ 这次等到取完了没有"""
        t = self._known_kick(force)
        if t is None:
            return False
        try:
            await asyncio.wait_for(asyncio.shield(t), KNOWN_WAIT if wait is None else wait)
            return True
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001  超时 / 取的时候出错（它自己记了原因）
            return False

    async def _fetch_known(self):
        """各个 QQ 平台、各个号的 get_group_list → self._known：群名、人数（最多 KNOWN_MAX 个群，只在内存里）。
        调 OneBot 时带上机器人号（fk.call_onebot：一个适配器连着几个号时才带）。→ 取到几个群"""
        groups, why, asked = {}, [], 0
        plats = self._platforms()
        if not plats:
            why.append("没有 QQ（aiocqhttp）平台：WebUI 左侧「机器人」里加一个")
        for plat in plats:
            try:
                pid = str(plat.meta().id or "")
            except Exception:  # noqa: BLE001
                continue
            bot = self._bot(plat)
            if bot is None or not callable(getattr(bot, "call_action", None)):
                why.append("有个 QQ 平台还没连上：WebUI 左侧「机器人」看看")
                continue
            for sid in fk.connected_self_ids(bot)[:NICK_MAX] or [""]:
                asked += 1
                try:
                    gl = await fk.call_onebot(bot, "get_group_list", self_id=sid, timeout=KNOWN_TIMEOUT)
                except asyncio.CancelledError:
                    raise
                except Exception as e:  # noqa: BLE001
                    why.append(f"取群列表出错（{type(e).__name__}）")
                    continue
                for g in gl if isinstance(gl, list) else []:
                    if not isinstance(g, dict) or len(groups) >= KNOWN_MAX:
                        continue
                    gid = fk.norm_id(g.get("group_id"))
                    if not gid.isdigit():
                        continue
                    e = groups.setdefault(f"{pid}:{gid}", {"name": "", "members": 0, "sids": []})
                    e["name"] = e["name"] or str(g.get("group_name") or "")[:80]
                    try:
                        e["members"] = max(e["members"], int(g.get("member_count") or 0))
                    except (TypeError, ValueError):
                        pass
                    if sid and sid not in e["sids"]:
                        e["sids"].append(sid)
        self._known.update(at=time.time(), groups=groups, why="；".join(dict.fromkeys(why))[:80], asked=asked)
        self._log(f"面板：取了一遍群列表，{len(groups)} 个群" + (f"（{self._known['why']}）" if self._known["why"] else ""))
        return len(groups)

    # ───────── 面板：「显示完整号码」─────────
    def _full_request(self, flag, fresh=None, now=None):
        """这次要不要带原号码（页面「显示完整号码」开着：带 full=1）→ 带不带。开的那一下（页面带 fresh=1，或者离上一回开
        已经过了 FULL_SEC 秒）记一行日志「面板打开了完整号码显示」（不带号码）；开着的那 5 分钟里轮询不再记"""
        if not truthy(flag, False):
            return False
        now = time.time() if now is None else float(now)
        if truthy(fresh, False) or now >= self._full_until:
            self._full_until = now + FULL_SEC
            self._log(f"面板打开了完整号码显示（页面 {FULL_SEC // 60} 分钟后自动关；这一行不带号码）")
        return True

    @staticmethod
    def _query():
        """这次 GET 的参数（astrbot.api.web 的 request.query：request.query.get("full")）；拿不到 → {}"""
        try:
            from astrbot.api.web import request

            q = request.query
        except Exception:  # noqa: BLE001
            return {}
        return q if callable(getattr(q, "get", None)) else {}

    async def web_state(self):
        """面板 state（GET，轮询用，便宜：不打 QQ）。参数：full=1（「显示完整号码」开着）、fresh=1（刚打开那一下）、
        open=1（页面刚打开：群列表超过 10 分钟没取就去 QQ 取一次，最多等 KNOWN_WAIT 秒）"""
        q = self._query()
        try:
            full = self._full_request(q.get("full"), q.get("fresh"))
            if truthy(q.get("open"), False):
                try:
                    await self._known_refresh(force=False)
                except asyncio.CancelledError:
                    raise
                except Exception as e:  # noqa: BLE001  取不到群列表：照样回状态
                    self._warn(f"面板取群列表出错：{e!r}")
            return {"status": "ok", "data": self.snapshot(full=full)}
        except asyncio.CancelledError:
            raise
        except Exception as e:  # noqa: BLE001
            self._warn(f"面板读状态出错：{e!r}")
            return {"status": "error", "message": "读插件状态出错了（看日志：WebUI 左侧「数据与日志」→「日志」）"}

    async def web_doctor(self):
        """面板状态块和「体检明细」（GET，groupadmin-10；十.2）：三.2 的结构（面板是 AstrBot 管理员在用：全部的项）+
        headline（一句话状态，fishkit.check_headline：跟 /说了算 第一行同一句）+ peers（认得 / 装了的同类插件）；
        要处理 / 建议的项带 faq（README「常见问题」里对应那一条）。?refresh=1 =「重新检查」：不用 60 秒的缓存（至少隔 DOC_REFRESH_GAP 秒）"""
        refresh = truthy(self._query().get("refresh"), False)
        d = self._doc
        if refresh and d and time.time() - d[0] < DOC_REFRESH_GAP:
            refresh = False
        try:
            rep = await self._doctor(force=refresh)
            items = list(rep.get("items") or [])
            out = CK.public(rep, headline=fk.check_headline(fk.check_counts(items), items))
            # 十一.2：每一项的「去改」从 ref 推（白名单里的项面板画控件，别的给直达地址 + 点法）；现在的值每次现读，不进缓存
            out = fk.check_attach(out, schema=self._schema(), plugin=PLUGIN_NAME, name=DISPLAY, astrbot=self._astrbot_ver(),
                                  conf=self._confedit(),
                                  models=fk.model_choices(self.context, value=str(self.config.get("judge_provider_id") or "")))
            return {"status": "ok", "data": out}
        except asyncio.CancelledError:
            raise
        except Exception as e:  # noqa: BLE001
            self._warn(f"面板体检出错：{e!r}")
            return {"status": "error", "message": "体检出错了（看日志：WebUI 左侧「数据与日志」→「日志」）"}

    async def web_spend(self):
        """面板花费页（GET，四.5）：只有数字，没有原话"""
        try:
            return {"status": "ok", "data": self._spend_view()}
        except Exception as e:  # noqa: BLE001
            self._warn(f"面板读花费出错：{e!r}")
            return {"status": "error", "message": "读花费出错了（看日志：WebUI 左侧「数据与日志」→「日志」）"}

    def _spend_view(self, now=None):
        """花费表（core/panel.spend_table）：用途 judge 一行一路（决策模型那一路只记次数）、今天 / 7 天 / 30 天、失败 / 熔断"""
        now = time.time() if now is None else now
        tz = self._tz()
        brk = {}
        for route in ("decision", "llm"):
            off = self._brk.open_until(route, now)
            brk[route] = {"fails": self._brk.fails_of(route, now), "until_text": hhmm(off, now, tz) if off else ""}
        prices = {"miss": self._c("price_miss", 0.15, 0, 1000), "hit": self._c("price_hit", 0.003, 0, 1000),
                  "out": self._c("price_out", 0.6, 0, 1000)}
        out = P.spend_table(
            self.ledger.d.get("days") or {}, self._clock.day(now), prices=prices, cap=self._judge_cap(),
            cap_chat=self._judge_cap(chat=True), provider=str(self.config.get("judge_provider_id") or "").strip(),
            on=truthy(self.config.get("use_llm"), False), decision_api=fk.has_decision(self.context), breakers=brk,
        )
        # 面板外壳（十.2）：钱写「约 ¥x」（价格配置是美元，按 fishkit.USD_CNY 折）；没填价格、今天没花 → 不写
        usd = float(out.get("usd_today") or 0)
        priced = P.usd_of({"in": 1, "hit": 1, "out": 1}, prices) > 0
        money = fk.money_cny(usd) if priced and usd > 0 else ""
        out["brief"]["money"] = money
        out["money"] = f"约 {money}" if money else ""
        ver = self._astrbot_ver()
        for r in out.get("rows") or []:  # 去哪改（C8：外壳画在用途下面）：判断模型在模型提供商里加；别的两行是本插件选的模型
            ref = "astrbot:providers.decision" if r.get("key") == "decision" else "plugin:judge_provider_id"
            r["where"] = CK.where_of(ref, self._schema(), ver)
        out["at"] = int(now)
        return out

    async def web_action(self):
        """面板按钮（POST {op, …}，op 白名单见 _web_action）。refresh_groups 要去 QQ 取群列表：在这里等（最多 KNOWN_WAIT 秒）；
        「清掉禁言记录」叫人去 QQ 复查了：等它一会儿再回（_web_settle）"""
        try:
            from astrbot.api.web import request

            body = await request.json({})
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001
            return {"status": "error", "message": "读不到这次操作的内容：刷新一下页面再试"}
        body = body if isinstance(body, dict) else {}
        try:
            if str(body.get("op") or "") == "refresh_groups":
                return await self._web_refresh(body)
            if str(body.get("op") or "") == "hold" and str(body.get("kind") or "") == "ignore":
                return await self._web_ignore(body)
            self._web_wait = None
            out = self._web_action(body)
            task, self._web_wait = self._web_wait, None
            if task is not None and out.get("status") == "ok":
                out = await self._web_settle(task, out, full=bool((out.get("data") or {}).get("full")))
            return out
        except asyncio.CancelledError:
            raise
        except Exception as e:  # noqa: BLE001
            self._warn(f"面板操作出错：{e!r}")
            return {"status": "error", "message": "出错了，没改成（看日志：WebUI 左侧「数据与日志」→「日志」）"}

    async def _web_refresh(self, body):
        """「刷新群列表」：离上次不到 KNOWN_GAP 秒就用刚才那份；正在取就等那一次；最多等 KNOWN_WAIT 秒"""
        full = self._full_request(body.get("full"), body.get("fresh"))
        before = float(self._known.get("at") or 0)
        await self._known_refresh(force=True)
        k = self._known
        t = k.get("task")
        if t is not None and not t.done():
            msg = "群列表还在取（群多的时候慢）：过一会儿页面自己会刷新"
        elif float(k.get("at") or 0) == before and before:
            msg = f"刚取过（{int(KNOWN_GAP)} 秒内）：用的是刚才那份"
        else:
            msg = f"群列表刷新了：{len(k.get('groups') or {})} 个群" + (f"（{k['why']}）" if k.get("why") else "")
        data = self.snapshot(full=full)
        data["msg"] = msg
        return {"status": "ok", "data": data, "message": msg}

    async def _web_settle(self, task, out, full=False):
        """面板「清掉禁言记录」叫人去 QQ 复查了：最多等 WEB_RECHECK_WAIT 秒，等到了就把结果写进 message、数据重新取一份
        （QQ 那边还禁着 → 记录恢复了）；等不到 → 「还在查，过一会儿刷新」（复查照样在后台跑完，记一笔「最近发生的」）"""
        try:
            res = await asyncio.wait_for(asyncio.shield(task), WEB_RECHECK_WAIT)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001  超时 / 复查自己出错（它自己会记一笔）
            res = None
        text = (res or {}).get("text") if isinstance(res, dict) else ""
        msg = text or "清掉了禁言记录；还在去 QQ 复查，过一会儿刷新看看"
        data = self.snapshot(full=full)
        data["msg"] = msg
        return dict(out, data=data, message=msg)

    def _from_ref(self, ref, kind):
        """面板按钮带回来的 ref → 群（k：「平台:群号」）/「别接我的话」那一条（h：「平台:群号|QQ」）/
        群管让它别理的那一条（i：「平台:群号|QQ」）；认不出 → None。
        这次运行里面板读过的 ref 直接认；重启后页面还没刷新的，在现有的记录（和群列表）里按同一个写法找（盐没变，编号就没变）"""
        ref = str(ref or "")
        if not ref.startswith(kind + ":"):
            return None
        v = self.masker.reveal(ref)
        if v is None:
            pool = {"k": list(self.store.groups) + list(self._known.get("groups") or {}) + self.seen.keys(), "h": list(self.store.hush),
                    "i": list(self.store.ignore)}.get(kind) or []
            v = next((x for x in pool if self.masker.key(kind, x) == ref), None)
        return v

    def _stop_inflight_group(self, gk):
        """面板里设了静音、配置「静音时打断正在生成的回复」开着：请求停下这个群的会话正在跑的那几轮（没有事件：按群号拼 umo；
        开了会话隔离、一人一个会话的停不到 —— 那几条靠发送前、工具直发那两道）→ 收到请求的几轮（-1 = 拿不到接口；0 = 没开）"""
        if not truthy(self.config.get("stop_inflight_on_mute"), False):
            return 0
        pid, _, gid = str(gk).partition(":")
        try:
            n = int(fk.request_stop_turns(f"{pid}:GroupMessage:{gid}"))
        except Exception:  # noqa: BLE001
            n = -1
        if n > 0:
            self._log(lambda w: f"{w.g(gk)} 面板里设了静音 → 叫停了这个会话正在跑的 {n} 轮（配置「静音时打断正在生成的回复」开着）")
        return n

    def _web_span(self, minutes):
        """面板「安静 / 静音」带的分钟数 → (秒数, 看不懂时的那句话 / '')。没给 → 默认时长（quiet_default_min）；
        按 max_hours 截；最少 1 分钟"""
        default, cap = self._c("quiet_default_min", 30, 1, 1440) * 60, self._c("max_hours", 24, 0.1, 720) * 3600
        if minutes is None or (isinstance(minutes, str) and not minutes.strip()):
            return clamp_span(None, default, cap), ""
        if isinstance(minutes, bool):
            return 0, "时长看不懂：写分钟数（比如 30）"
        try:
            m = float(minutes)
        except (TypeError, ValueError):
            return 0, "时长看不懂：写分钟数（比如 30）"
        if m != m or m <= 0:
            return 0, "时长要大于 0 分钟"
        return clamp_span(min(m, 10 ** 7) * 60, default, cap), ""

    def _web_reveal(self, body):
        """「显示完整号码」的另一条路：POST {op: reveal, refs: [...]} → {"ids": {ref: 原来的}}（k →「平台:群号」，
        h / i →「平台:群号|QQ」）。只认这次运行发出去过的 ref（fk.panel_reveal），一次最多 50 个；原号不写进日志"""
        self._full_request(True, body.get("fresh"))
        r = fk.panel_reveal(self.masker, body)
        if not r.get("ok"):
            return {"status": "error", "message": "refs 要是一串 ref（列表）"}
        return {"status": "ok", "data": {"ids": dict(r.get("ids") or {})}}

    def _web_action(self, body):
        """面板按钮：{op, ref, …}。只认 ref，不收原号码（老页面带 gk / uid 的一律「页面过期了」）。op（白名单 WEB_OPS）：
          clear（解除安静 / 静音：只撤临时层，常驻档不动；真撤了一层 → 顺手清天使之心在这个群的静默）/ unban（清掉禁言记录，
          马上去 QQ 复查：那边还禁着就恢复，web_action 等它一会儿再回）/ unhush（撤「别接我的话」）/ unignore（撤「别理他」，ref 是「i:…」）/
          set（{mode: quiet|mute, minutes}：按 AstrBot 管理员 rank 3 记、谁设的写「面板」；时长按 max_hours 截，没给用默认时长）/
          resident（{mode: quiet|mute|off}：设 / 撤常驻档；unresident = resident off，老页面用的）/
          reveal（{refs}：fk.panel_reveal）/ refresh_groups（重新取群列表：web_action 里等它；直接调这里只排上，不等）。
        面板是 AstrBot 的管理员在用：哪层都能撤；都撤得回，不要确认码。改了东西就记一笔打码的「最近发生的」（同一行进日志）；不改配置。
        带 full=1 时回的数据带原号（跟 state?full=1 一样）。
        → 成功 {"status": "ok", "data": state}（要说一句的：data["msg"]，老的那几句另放一份在 message）；出错 {"status": "error", "message"}"""
        op, ref = str(body.get("op") or ""), str(body.get("ref") or "")
        if op not in WEB_OPS:
            return {"status": "error", "message": "不认识的操作"}
        if op == "reveal":
            return self._web_reveal(body)
        full = self._full_request(body.get("full"), body.get("fresh"))
        now, tz, msg, note = time.time(), self._tz(), "", ""
        w = self._mv
        undo = None
        if op == "set_conf":  # 面板就地改配置（白名单 CONF_PANEL；fk.ConfEdit：按 schema 校验、save_config，不重载插件）
            r = self._confedit().set(str(body.get("key") or ""), body.get("value"))
            if not r.get("ok"):
                return {"status": "error", "message": r.get("msg") or "没改成"}
            data = self.snapshot(full=full)
            data["msg"] = r["msg"]
            if r.get("undo"):
                data["undo"] = r["undo"]
            return {"status": "ok", "data": data}
        if op == "conf_ack":
            self._confedit().ack(body.get("key"))
            self._save()
            data = self.snapshot(full=full)
            data["msg"] = "好，这一项不再提示。"
            return {"status": "ok", "data": data}
        if op == "hold":  # 「这一阵」：所有群 → fk.Holds；单个群 → 跟「安静 / 静音」按钮一样（set）
            kind, scope = str(body.get("kind") or ""), str(body.get("scope") or "*")
            if kind not in MODE_NAME:
                return {"status": "error", "message": "不认识的操作"}
            if not self._on():
                return {"status": "error", "message": OFF_PANEL}
            if scope == "*":
                r = self.holds.add(kind, "*", hours=body.get("hours"), until=body.get("until"), show="所有群", now=now,
                                   max_h=self._c("max_hours", 24, 0.1, 720))
                if not r.get("ok"):
                    return {"status": "error", "message": r.get("msg") or "没设上"}
                self._save()
                data = self.snapshot(full=full)
                data["msg"] = r["msg"] + "群主、群管理员在群里撤不掉；要撤点「这一阵」里的「撤销」。"
                data["undo"] = r["undo"]
                return {"status": "ok", "data": data}
            if str(body.get("until") or "") == "morning":
                minutes = (fk.next_morning(self._clock, 8, now) - now) / 60
            else:
                try:
                    minutes = float(body.get("hours")) * 60
                except (TypeError, ValueError):
                    return {"status": "error", "message": "时长看不懂：写小时数（比如 2）"}
            body = dict(body, op="set", ref=scope, mode=kind, minutes=minutes)
            op, ref = "set", scope
            gk0 = self._from_ref(ref, "k")
            if gk0 and not self.store.temp_chain(gk0, now):
                undo = {"op": "clear", "ref": ref}  # 原来没有临时的：撤销 = 解除
        if op == "unhold":  # 「这一阵」列表里的撤销
            hid = str(body.get("id") or "")
            if hid.startswith(tuple(k + "|" for k in HOLD_KINDS)):
                r = self.holds.undo(hid, now=now)
                self._save()
                data = self.snapshot(full=full)
                data["msg"] = r["msg"]
                return {"status": "ok", "data": data}
            if hid.startswith("k:"):
                op, ref = "clear", hid
            elif hid.startswith("i:"):
                op, ref = "unignore", hid
            else:
                return {"status": "error", "message": STALE}
        if op == "refresh_groups":
            note = "群列表在后台取（群多的时候慢）：过一会儿刷新" if self._known_kick(force=True) else "刚取过：用的是刚才那份"
        elif op in ("unhush", "unignore"):
            hk = self._from_ref(ref, "h" if op == "unhush" else "i")
            if not hk:
                return {"status": "error", "message": STALE}
            gk, _, uid = hk.rpartition("|")
            if op == "unhush":
                old = self.store.clear_hush(gk, uid)
                if old:
                    self._emit(lambda x: f"{x.g(gk)} 面板里撤了{x.who(old.get('name'), uid)}的「别接我的话」", gk, now)
                    note = f"撤了{w.who(old.get('name'), uid)}的「别接我的话」"
                else:
                    note = "他的「别接我的话」已经没了（到点了，或者撤过了）"
            else:
                old = self.store.clear_ignore(gk, uid, 99, now).get("old")
                if old:
                    self._emit(lambda x: f"{x.g(gk)} 面板里撤了群管让它别理{x.who(old.get('name'), uid)}的那条", gk, now)
                    note = f"又会接{w.who(old.get('name'), uid)}的话了"
                else:
                    note = "那条「别理他」已经没了（到点了，或者撤过了）"
        else:
            gk = self._from_ref(ref, "k")
            if not gk:
                return {"status": "error", "message": STALE}
            mode = str(body.get("mode") or "")
            if op == "resident" and mode not in RESIDENT_MODES:
                return {"status": "error", "message": "常驻档要选 quiet（安静）、mute（静音）或 off（撤）"}
            if op == "set" and mode not in MODE_NAME:
                return {"status": "error", "message": "要选 quiet（安静）或 mute（静音）"}
            if op in ("set", "resident") and mode != "off" and not self._on():
                return {"status": "error", "message": OFF_PANEL}
            if op == "clear":
                r = self.store.clear_mode(gk, 99, now)  # 面板是 AstrBot 的管理员在用：哪层临时层都能撤
                old = r.get("old")
                if r["how"] == "all":  # 这个群自己没有临时的，只有「所有群」那层（面板「这一阵」设的）
                    msg = (f"这个群自己没设；是「所有群」那层「{MODE_NAME[old['mode']]}」（到 {hhmm(old['until'], now, tz)}）："
                           "要撤点「这一阵」里的「撤销」")
                elif r["how"] == "resident":
                    msg = f"这个群是常驻「{MODE_NAME[old['mode']]}」：「解除」只撤临时的；要撤常驻档用「更多 ▾」里的「撤常驻」"
                elif old:
                    self._emit(lambda x: f"{x.g(gk)} 面板里解除了「{MODE_NAME[old['mode']]}」"
                               + (f"，回到{_by_layer(x, r['now'])}" if (r.get("now") or {}).get("resident") else ""), gk, now)
                    nw = r.get("now") or {}
                    note = f"解除了「{MODE_NAME[old['mode']]}」" + (f"，回到{_by_layer(w, nw)}" if nw.get("resident") else "") + (
                        f"；「所有群」那层「{MODE_NAME[nw['mode']]}」还在（到 {hhmm(nw['until'], now, tz)}），要撤点「这一阵」里的「撤销」"
                        if nw.get("all") else "")
                else:
                    note = "这个群本来就是正常的"
                if r["how"] in ("cleared", "partial"):
                    # 真撤了一层：顺手清天使之心的静默（C1；面板没有消息：只清本群共享的那份，不用过一拍）
                    self._clear_angel(gk, now, why="面板里解除了")
            elif op == "unresident" or (op == "resident" and mode == "off"):
                old = self.store.clear_base(gk, 99).get("old")
                if old:
                    self._emit(lambda x: f"{x.g(gk)} 面板里撤了常驻档（原来是{_by_layer(x, old)}）", gk, now)
                    note = f"撤了常驻档（原来是{_by_layer(w, old)}）"
                else:
                    note = "这个群没有常驻档"
            elif op == "resident":
                r = self.store.put_base(gk, mode, RANK[PANEL_ROLE], PANEL_BY, PANEL_BY, PANEL_ROLE, "", now)
                old = r.get("old")
                if r["how"] in ("set", "replaced"):
                    self._emit(lambda x: f"{x.g(gk)} 面板里设了常驻「{MODE_NAME[mode]}」（不会自己到点"
                               + (f"；原来是{_by_layer(x, old)}" if old else "") + "）", gk, now)
                    top = self.store.mode(gk, now)
                    over = (f"；上面还有临时的那层（{_by_layer(w, top)}，到 {hhmm(top['until'], now, tz)}），到点以后回到常驻档"
                            if top and not top.get("resident") else "")
                    msg = (f"设好了：{w.g(gk)} 常驻「{MODE_NAME[mode]}」，不会自己到点{over}。「可以说话了」、/{CMD} 解除 只撤临时的；"
                           "要撤点「撤常驻」")
                    if mode == "mute":
                        self._stop_inflight_group(gk)
                elif r["how"] == "same":
                    msg = f"没改：{w.g(gk)} 本来就是常驻「{MODE_NAME[mode]}」"
                else:  # denied：按 AstrBot 管理员（最高）记，不会发生；万一照实说
                    return {"status": "error", "message": f"没改：现在是{_by_layer(w, old or {})}"}
            elif op == "set":
                sec, bad = self._web_span(body.get("minutes"))
                if bad:
                    return {"status": "error", "message": bad}
                until = now + sec
                old = self.store.mode(gk, now)
                r = self.store.put_mode(gk, mode, until, RANK[PANEL_ROLE], PANEL_BY, PANEL_BY, PANEL_ROLE, "", now)
                if r["how"] in ("denied", "kept"):  # 按 AstrBot 管理员（最高）记：不会发生；万一（以后加了更高的身份）照实说
                    return {"status": "error", "message": f"没改：现在是{_by_layer(w, r.get('base') or {})}"}
                res = r.get("resident")
                capped = body.get("minutes") not in (None, "") and sec + 1 < self._web_span_asked(body.get("minutes"))

                def line(x):
                    return (f"{x.g(gk)} 面板里设了「{MODE_NAME[mode]}」{span_text(sec)}（到 {hhmm(until, now, tz)}）"
                            + (f"，原来是{_by_layer(x, old)}" if old and not old.get("resident") else "")
                            + (f"；到点回到{_by_layer(x, res)}" if res else ""))

                self._emit(line, gk, now)
                msg = (f"设好了：{w.g(gk)}「{MODE_NAME[mode]}」到 {hhmm(until, now, tz)}（{span_text(sec)}"
                       + ("，按「安静 / 静音最长几小时」截了" if capped else "") + "）"
                       + (f"；到点回到{_by_layer(w, res)}" if res else "；到点自己恢复"))
                if mode == "mute":
                    self._stop_inflight_group(gk)
            elif self.store.lift_ban(gk, None, now):
                self._emit(lambda x: f"{x.g(gk)} 面板里清掉了 QQ 禁言的记录", gk, now)
                # 马上去 QQ 复查一次（08④）：那边还禁着就把记录恢复；web_action 等它一会儿，结果写进 message
                self._web_wait = self._recheck_after_clear(None, gk, "面板里")
                msg = "清掉了禁言记录；正在去 QQ 复查：那边还禁着会把记录恢复（看「最近发生的」）"
            else:
                note = "这个群没有 QQ 禁言的记录"
        self._save()
        data = self.snapshot(full=full)
        if msg or note:
            data["msg"] = msg or note
        if undo:
            data["undo"] = undo
        out = {"status": "ok", "data": data}
        if msg:
            out["message"] = msg
        return out

    async def _panel_role(self, gk, uid):
        """面板「别理他」：这个人在那个群的身份（没有事件：按「平台:群号」找机器人）→ "astrbot" / "owner" / "admin" / "member" / ""（查不到）"""
        pid, _, gid = str(gk).partition(":")
        try:
            cfg = self.context.get_config(umo=f"{pid}:GroupMessage:{gid}") or {}
            if fk.norm_id(uid) in {str(x).strip() for x in (cfg.get("admins_id") or [])}:
                return "astrbot"
        except Exception:  # noqa: BLE001
            pass
        bot = None
        for plat in self._platforms():
            try:
                if str(plat.meta().id or "") == pid:
                    bot = self._bot(plat)
                    break
            except Exception:  # noqa: BLE001
                continue
        if bot is None:
            return ""
        sids = list(((self._known.get("groups") or {}).get(gk) or {}).get("sids") or []) or fk.connected_self_ids(bot)
        try:
            return str(await self._roles.get(bot, gid, uid, self_id=sids[0] if sids else None, no_cache=True) or "")
        except Exception:  # noqa: BLE001
            return ""

    async def _web_ignore(self, body):
        """面板「这一阵」→「别理他」N 小时：人只传 ref（「i:…」= 群 + 人，state 的 people 里给的）。跟群里说「别理他」一样的规矩：
        不对群主 / 群管理员 / AstrBot 管理员用，查不到身份就不设；按面板的身份（AstrBot 管理员）记，到点自己恢复，
        最长按「群友「别接我的话」管几小时」那项；撤销 = unignore"""
        full = self._full_request(body.get("full"), body.get("fresh"))
        if not self._on():
            return {"status": "error", "message": OFF_PANEL}
        if not self._hush_other_on():
            return {"status": "error", "message": "「群管能让它别理某个群友（默认开）」在配置里关着（插件卡片上的齿轮，先打开「显示高级项」）"}
        hk = self._from_ref(str(body.get("who") or ""), "i")
        if not hk:
            return {"status": "error", "message": STALE}
        gk, _, uid = hk.rpartition("|")
        now, tz, w = time.time(), self._tz(), self._mv
        if str(body.get("until") or "") == "morning":
            sec = fk.next_morning(self._clock, 8, now) - now
        else:
            try:
                sec = float(body.get("hours")) * 3600
            except (TypeError, ValueError):
                return {"status": "error", "message": "时长看不懂：写小时数（比如 2）"}
        if sec != sec or sec <= 0:
            return {"status": "error", "message": "时长要大于 0"}
        sec = clamp_span(sec, self._hush_other_sec(), self._c("hush_hours", 24, 0.1, 168) * 3600)
        trole = await self._panel_role(gk, uid)
        name = self._name_hint(gk, uid)
        if trole in ROLE_TARGET:
            return {"status": "error", "message": f"没设：{w.who(name, uid)} 是{ROLE_TARGET[trole]}（不对群主 / 群管理员 / AstrBot 管理员用）"}
        if trole != "member":
            return {"status": "error", "message": "没设：查不到他在群里的身份（QQ 连上了吗？查不到就不设）"}
        until = now + sec
        r = self.store.set_ignore(gk, uid, until, RANK[PANEL_ROLE], PANEL_BY, PANEL_BY, PANEL_ROLE, name, "", now)
        if r["how"] == "kept":
            return {"status": "error", "message": "没改：已经有人设了别理他"}
        self._emit(lambda x: f"{x.g(gk)} 面板里让它别理{x.who(name, uid)}，到 {hhmm(until, now, tz)}（{span_text(sec)}）", gk, now)
        self._save()
        data = self.snapshot(full=full)
        data["msg"] = (f"好了：{w.g(gk)} 先不理{w.who(name, uid)}（他的话 @ 它也不交给模型），到 {hhmm(until, now, tz)}"
                       f"（{span_text(sec)}）自己恢复。")
        data["undo"] = {"op": "unignore", "ref": self.masker.ref("i", hk)}
        return {"status": "ok", "data": data}

    @staticmethod
    def _web_span_asked(minutes):
        """面板要的是多少秒（截之前；看不懂 → 0）"""
        try:
            m = float(minutes)
        except (TypeError, ValueError):
            return 0.0
        return max(0.0, min(m, 10 ** 7) * 60) if m == m else 0.0
