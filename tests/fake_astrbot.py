# -*- coding: utf-8 -*-
"""单测用的假 astrbot（不用装 AstrBot）：test_store、test_judge_cost、test_gate_flow 共用（文件名不是 test_ 开头，不会被当成单测单独跑）。

跟 test_words 的 G 段、test_privacy 的桩一样薄：装几个假模块进 sys.modules，再 import 真的 main.py。
另外给：收日志的 Logger（记级别）、假 Context（假模型、可选的假决策模型）、假事件、假的 DecisionError。
test_gate_flow 另用文件后半的几样（Ev / Ctx 本身没改，老测试照旧）：FullEv（有 should_call_llm）、伪造的主动消息、
4.30 的唤醒事件 WakeEv、4.29.4 的 CronMessageEvent、假结果 Result、假 sp（会话开关）、假 context.agent（正在跑的那一轮）、
假的天使之心 work_ledger、FlowCtx（认得几个插件、可以带 agent 和 provider_settings）。
号码都是编的（5 位以内），名字也是编的。
"""

import asyncio
import importlib
import sys
import types
from pathlib import Path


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


class Logger:
    """收每一行日志：lines = [(级别, 那一行)]"""

    name = "astrbot.plugin.astrbot_plugin_fatfish_groupadmin"

    def __init__(self):
        self.lines, self.filters = [], []

    def addFilter(self, f):
        self.filters.append(f)

    def removeFilter(self, f):
        if f in self.filters:
            self.filters.remove(f)

    def _mk(level):
        def emit(self, msg, *a, **k):
            self.lines.append((level, str(msg)))

        return emit

    debug, info, warning, error, exception = _mk("debug"), _mk("info"), _mk("warning"), _mk("error"), _mk("error")
    del _mk

    def said(self, levels=("info", "warning", "error")):
        return [s for lv, s in self.lines if lv in levels]

    def clear(self):
        self.lines.clear()


class TextPart:
    def __init__(self, text=""):
        self.text, self.temp = text, False

    def mark_as_temp(self):
        self.temp = True
        return self


class DecisionError(RuntimeError):
    """名字跟 AstrBot 的一样（fishkit 按类名 + 「not configured」认「没配决策模型」）"""


class Decision:
    """假的 context.decision：choose 回 answer=(选项, 概率)；exc 不空就抛它。yes_no 也得有（fishkit 的 has_decision 看它）"""

    def __init__(self, answer=("quiet", 0.9), exc=None):
        self.answer, self.exc, self.calls, self.asked = answer, exc, 0, []

    async def yes_no(self, question, **k):
        return True

    async def choose(self, question, criteria, *, state=None, provider_id=None):
        self.calls += 1
        self.asked.append({"question": question, "criteria": dict(criteria), "state": state, "provider_id": provider_id})
        if self.exc is not None:
            raise self.exc
        c, p = self.answer
        return types.SimpleNamespace(choice=c, probability=p, probabilities={c: p}, confidence=p)


class Ctx:
    """假 Context。llm：llm_generate 每次怎么回 —— 一个列表，每次取一个（取完了一直用最后一个）：
    {"target":…} 这种 dict → 回这一段 JSON；"timeout" → 抛 TimeoutError；"error" → 抛 RuntimeError；"err" → role=err 的回复；
    "garbage" → 回一句看不懂的话。
    delay：每次先等这么多秒（看并发时用）"""

    def __init__(self, decision=None, llm=None, admins=(), chat_pid="p", delay=0.0):
        if decision is not None:
            self.decision = decision
        self.llm = list(llm or [{"target": "me", "action": "quiet", "minutes": None, "confidence": 95}])
        self.llm_calls, self.llm_kw, self.sent = 0, [], []
        self.admins, self.chat_pid, self.delay = list(admins), chat_pid, float(delay)

    def register_web_api(self, *a, **k):
        pass

    def get_config(self, **k):
        return {"admins_id": self.admins, "wake_prefix": ["/"]}

    def get_registered_star(self, n):
        return None

    async def send_message(self, umo, chain):
        self.sent.append("".join(str(x) for x in getattr(chain, "chain", [])))

    async def get_current_chat_provider_id(self, umo):
        if not self.chat_pid:
            raise RuntimeError("Provider not found")
        return self.chat_pid

    async def llm_generate(self, **k):
        import json

        self.llm_calls += 1
        self.llm_kw.append(k)
        out = self.llm[min(self.llm_calls, len(self.llm)) - 1]
        if self.delay:
            await asyncio.sleep(self.delay)
        if out == "timeout":
            raise asyncio.TimeoutError()
        if out == "error":
            raise RuntimeError("model down")
        if out == "err":
            return types.SimpleNamespace(completion_text="LLM 响应错误", role="err", usage=None)
        if out == "garbage":
            return types.SimpleNamespace(completion_text="我觉得是吧", role="assistant", usage=None)
        return types.SimpleNamespace(completion_text=json.dumps(out), role="assistant",
                                     usage={"prompt_tokens": 120, "completion_tokens": 20})


class Ev:
    """假的群消息事件（跟 test_privacy 的一样）"""

    bot = None

    def __init__(self, comp, uid, text="", at_me=True, group="7001", role="member", admin=False, name="阿木", self_id="10000"):
        self.uid, self.group, self.admin, self.name, self.self_id = uid, group, admin, name, self_id
        self.message_str, self.is_at_or_wake_command = text, at_me
        self.unified_msg_origin = f"napcat:GroupMessage:{group}" if group else f"napcat:FriendMessage:{uid}"
        raw = {"post_type": "message", "message_type": "group" if group else "private",
               "sender": {"user_id": int(uid), "role": role, "card": name, "nickname": name}}
        self.message_obj = types.SimpleNamespace(message_str=text, raw_message=raw)
        self._m = ([comp.At(qq=self_id)] if at_me else []) + ([comp.Plain(text=text)] if text else [])
        self._x, self.stopped, self._res = {}, False, None

    def get_sender_id(self):
        return self.uid

    def get_self_id(self):
        return self.self_id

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


# ───────── 下面这些给 test_gate_flow 用（入口闸门、发送前复查、工具直发、唤醒事件）：上面的 Ev / Ctx 一个字没改 ─────────
class FullEv(Ev):
    """比 Ev 多几样：should_call_llm（记下每次调用）、call_llm、get_platform_name（aiocqhttp）、get_message_str、
    message_obj.self_id / message_id；cmd=True：这条触发了某个插件的指令（handlers_parsed_params 不空）"""

    def __init__(self, comp, uid, text="", *, cmd=False, platform="aiocqhttp", **kw):
        super().__init__(comp, uid, text, **kw)
        self.call_llm, self.llm_calls, self.platform = False, [], platform
        self.message_obj.self_id, self.message_obj.message_id = self.self_id, "m1"
        if cmd:
            self._x["handlers_parsed_params"] = {"astrbot_plugin_x.main_cmd": {}}

    def should_call_llm(self, v):
        self.llm_calls.append(v)
        self.call_llm = v

    def get_platform_name(self):
        return self.platform

    def get_message_str(self):
        return self.message_str


class ProactiveMessageEvent(FullEv):
    """别的插件伪造的主动消息（类名带 proactive、raw_message 是 None）"""

    def __init__(self, comp, uid, text="", **kw):
        super().__init__(comp, uid, text, **kw)
        self.message_obj.raw_message = None


class WakeEv:
    """假的 4.30 AgentWakeupEvent：event_kind=agent_wakeup，source = cron / background_task / plugin。
    定时唤醒没有 group_id（群号只在 umo 里）、发送人是 astrbot；后台任务唤醒复制了当初那个人的发送人和群（copy_group=True）。
    消息只有一段 Plain（AstrBot 拼的提示），raw_message 就是那段字，is_at_or_wake_command=True"""

    event_kind = "agent_wakeup"
    bot = None

    def __init__(self, comp, source, text, group="7001", sender="astrbot", copy_group=False, admin=False, name="System",
                 source_id=None):
        self.source, self.source_id, self.uid, self.admin, self.name = source, source_id, sender, admin, name
        self.group = group if copy_group else ""
        self.unified_msg_origin = f"napcat:GroupMessage:{group}"
        self.message_str, self.is_at_or_wake_command = text, True
        self.message_obj = types.SimpleNamespace(message_str=text, raw_message=text, self_id="", message_id="w1")
        self._m = [comp.Plain(text=text)]
        self._x, self.stopped, self._res = {"enable_streaming": False}, False, None
        self.call_llm, self.llm_calls = False, []

    def get_sender_id(self):
        return self.uid

    def get_self_id(self):
        return ""

    def get_group_id(self):
        return self.group

    def get_platform_id(self):
        return "napcat"

    def get_platform_name(self):
        return "aiocqhttp"

    def get_sender_name(self):
        return self.name

    def get_messages(self):
        return self._m

    def get_message_str(self):
        return self.message_str

    def is_private_chat(self):
        return False

    def is_admin(self):
        return self.admin

    def set_extra(self, k, v):
        self._x[k] = v

    def get_extra(self, k=None, d=None):
        return self._x.get(k, d)

    def stop_event(self):
        self.stopped = True

    def should_call_llm(self, v):
        self.llm_calls.append(v)
        self.call_llm = v

    def get_result(self):
        return self._res

    def set_result(self, r):
        self._res = r


class CronMessageEvent(WakeEv):
    """假的 4.29.4 CronMessageEvent：平台名 cron，extras 带 cron_job（后台任务回来是 background_task_result）；
    没有 event_kind、没有群信息（群号只在 umo 里）、发送人是会话号。4.29.4 上它只走 agent 钩子（on_using_llm_tool 那一道）"""

    event_kind = "message"

    def __init__(self, comp, text, group="7001", background=False):
        super().__init__(comp, "", text, group=group, sender=group)
        self._x = {"background_task_result": {"ok": True}} if background else {"cron_job": {"id": "j1", "name": "喝水"},
                                                                             "cron_payload": {}}

    def get_platform_name(self):
        return "cron"


class Result:
    """假的 MessageEventResult：chain 里是 Plain，result_content_type.name 是 LLM_RESULT / GENERAL_RESULT / …"""

    def __init__(self, comp, text="", kind="LLM_RESULT"):
        self.chain = [comp.Plain(text=text)] if text else []
        self.result_content_type = types.SimpleNamespace(name=kind)

    def is_llm_result(self):
        return self.result_content_type.name == "LLM_RESULT"

    def is_model_result(self):
        return self.result_content_type.name in ("LLM_RESULT", "AGENT_RUNNER_ERROR")


class Tool:
    def __init__(self, name):
        self.name = name


class Sp:
    """假的 SharedPreferences（fishkit.hook_allows 读 4.29.4 的 session_plugin_config）：off = {umo: [这个会话关掉的插件]}"""

    def __init__(self, off=None):
        self.off, self.reads = dict(off or {}), 0

    async def get_async(self, scope, umo, key, default=None):
        self.reads += 1
        if key == "session_plugin_config" and umo in self.off:
            return {umo: {"disabled_plugins": list(self.off[umo])}}
        return default


class Runtime:
    """假的 4.30 agent runtime：active_turn(umo) 在 busy_for 秒之内返回一个对象（还在跑），之后返回 None"""

    def __init__(self, busy_for=0.0):
        import time

        self._mono = time.monotonic
        self.until, self.calls = self._mono() + float(busy_for), 0

    def active_turn(self, umo):
        self.calls += 1
        return object() if self._mono() < self.until else None


class Agent:
    """假的 4.30 context.agent：_runtimes = {名字: runtime}（AgentService 的私有字段）"""

    def __init__(self, runtimes=None):
        self._runtimes = runtimes


class AngelLedger:
    """假的天使之心 work_ledger：记下 complete_work 的每次调用"""

    def __init__(self):
        self.done = []

    def complete_work(self, chat_id, work_id, status="done", result_summary=""):
        self.done.append((chat_id, work_id, status, result_summary))


def angel_star(ledger):
    return types.SimpleNamespace(activated=True, star_cls=types.SimpleNamespace(angel_context=types.SimpleNamespace(work_ledger=ledger)))


class FlowCtx(Ctx):
    """假 Context 多三样：stars（get_registered_star 认得的插件）、agent（给了 = 4.30）、provider_settings（看流式）"""

    def __init__(self, *a, stars=None, agent=None, provider_settings=None, **k):
        super().__init__(*a, **k)
        self.stars, self.ps = dict(stars or {}), dict(provider_settings or {})
        if agent is not None:
            self.agent = agent

    def get_config(self, **k):
        d = super().get_config(**k)
        d["provider_settings"] = dict(self.ps)
        return d

    def get_registered_star(self, n):
        return self.stars.get(n)


class Req:
    def __init__(self):
        self.extra_user_content_parts = []


def install(data_dir):
    """装好假的 astrbot 模块、import 真的 main.py → (main 模块, 收日志的 logger, 消息组件模块)。
    data_dir：一个返回目录的函数（StarTools.get_data_dir 用：每一段换个目录，存档互不影响）"""
    root = Path(__file__).resolve().parent.parent
    log = Logger()

    def mod(name, **attrs):
        m = types.ModuleType(name)
        m.__dict__.update(attrs)
        sys.modules[name] = m
        return m

    comp = mod("astrbot.api.message_components", Plain=type("Plain", (_Part,), {}), At=type("At", (_Part,), {}),
               Reply=type("Reply", (_Part,), {}), Image=type("Image", (_Part,), {}))
    mod("astrbot")
    mod("astrbot.api", AstrBotConfig=dict, logger=log, message_components=comp)
    mod("astrbot.api.event", AstrMessageEvent=object, MessageChain=_Chain, MessageEventResult=_Chain, filter=_Deco())
    mod("astrbot.api.provider", ProviderRequest=object)
    mod("astrbot.api.star", Context=object,
        Star=type("Star", (), {"__init__": lambda self, context=None: setattr(self, "context", context)}),
        StarTools=type("StarTools", (), {"get_data_dir": staticmethod(lambda name: data_dir() / name)}))
    mod("astrbot.core")
    mod("astrbot.core.agent")
    mod("astrbot.core.agent.message", TextPart=TextPart)
    sys.path.insert(0, str(root.parent))
    main = importlib.import_module(root.name + ".main")
    return main, log, comp
