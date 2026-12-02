#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
端到端测试（二）：这一轮新加的东西，在真的 AstrBot（测过 4.29.4、4.30.0b2）+ 这个插件 + 假 QQ 端（假 NapCat 反向 WebSocket）
+ 假模型（OpenAI 兼容，能慢回、回工具调用、报错、流式）里跑一遍。tests/e2e_astrbot.py 管原来那套流程，这里管：
  K 禁言字段兼容：假 QQ 的群列表不带 group_all_shut → 插件补调 get_group_info；shut_up_time 给的是剩余秒数也认得；
    /说了算 解除时 QQ 那边还禁着 → 马上复查、记录恢复（日志和面板里看得到）；被禁言的群改了状态不贴表情
  A 指令：群主 /说了算 安静 30分钟 → 安静到 30 分钟后、没 @ 的不接；群友 /说了算 静音 → 没权限；
    /说了算 我 群里只说 QQ 身份和算不算、私聊才说 AstrBot 管理员；/群管说了算 别名能用
  C 自定义说法、唤醒词：插件配置 extra_quiet_words ['退下'] → 群主 @ 它「退下」→ 安静（贴了 124 号表情），「我也想退下了」不算；
    群管理员撤不掉群主的（没改成的不贴表情）；AstrBot 的 wake_prefix 加上「小鱼」（插件配置里不填名字）→ 群主不 @ 说「小鱼 安静点」→ 安静
  R 常驻档：群主 /说了算 常驻 安静 → 群管理员设常驻被拒 → 群主「可以说话了」以后仍然安静（模型请求里写着常驻）→
    /说了算 常驻 取消 → 恢复
  I 别理某人：群主 @ 它「别理他 @老王」→ 老王 @ 它不回、别人照回；对群管理员用被拒；「可以理他了 @老王」撤掉
  W 定时任务（AstrBot 自带的 cron：用面板接口建一个、马上跑；再让模型自己用 future_task 约一个 10 秒后的）：
    安静的群照常说；被禁言的群拦下；静音的群默认放行并计数；
    重启后开了 mute_blocks_tasks 才拦（4.30 走消息入口 / 要叫模型之前；4.29.4 只走工具钩子 —— 同一张表）
  M 静音中被 @：默认不贴表情
  F 追加输入：静音群里群主那一轮还在跑（慢模型），普通群友 @ 它 → 不并进那一轮（模型请求数不变、请求里没有他的话 ——
    4.30 并进去的话会打断重新生成，带着他这句再问一次模型）、不回；群主那一轮照回
  S 发送时复查：假模型对一句慢回，这期间群主 @ 它「闭嘴」→ 那条不发出去；群主这句照回；同一时刻的 /说了算 照发
  T 工具直发：假模型回 send_message_to_user → 正常群照发；叫模型之后群主让它静音了 → messages 清空、假 QQ 什么都没收到；
    目标写别的群（AstrBot 管理员才发得了别的会话）→ 按目标群的状态判：那个群在安静就清掉，正常就照发
  X 报错识别：模型报错（402）→ 正常群里 AstrBot 的报错照发；叫模型之后群主让它静音了 → 报错那条也不发
  J 问模型熔断：use_llm 开着、没配决策模型 → 退到对话模型；假模型连着报错 5 次 → 停 10 分钟，第 6 句不再问；
    spend / doctor 看得到失败次数、停到几点
  V 重启（SIGINT）+ 开流式（provider_settings.streaming_response）：开机日志只有问题行、报「流式输出」开着；
    /说了算 体检 群主看得到（警告写着流式）、群友被拒；回复照常（假模型按 SSE 流式回）；常驻档重启还在；没有 Traceback
  最后：state.json 带 schema 2、backups/ 有当天的备份；盐在本插件目录、data/plugin_data 下没多出别的（没建 fatfish_common）；
    隐私守护（本插件的日志行、面板接口的 JSON、它在群里 / 私聊发的字里，测试用的号码、名字、群名一个都没有）
用法：python tests/e2e_features.py [插件目录 默认上一层] [--alone] [--keep]
  需要装了 astrbot 的 Python（astrbot 命令先找 python 旁边的，没有再找 PATH）；aiohttp、pyjwt、websockets 装 astrbot 时都会带上
  只在临时文件夹里跑：模型、QQ 端都是假的，不连外网；端口随机；--alone：没有兄弟插件（本来就不装）
  等回复、等「什么都没发生」都乘 E2E_SLOW（默认 1；机器忙、CI 设 2）；按条数等、不按时间比（WSL 的钟会往回跳）
"""

import asyncio
import importlib
import importlib.util
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

import aiohttp
from aiohttp import web
import jwt
import websockets

PLUGIN_SRC = Path(
    sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else Path(__file__).resolve().parent.parent
).resolve()
KEEP = "--keep" in sys.argv
PNAME = PLUGIN_SRC.name
BIN = Path(sys.executable).parent
ASTRBOT = str(BIN / "astrbot") if (BIN / "astrbot").exists() else (shutil.which("astrbot") or "astrbot")
PID = "napcat"  # 平台 id（umo 的第一段）
SELF = 99999
OWNER, ADMIN2, ORANGE, WANG, ASTR = 10001, 10002, 20002, 30003, 40004  # 号都是编的
G1, G2, G3, G4 = 7001, 7002, 7003, 7004  # G4 不开主动回复
GNAME = {G4: "四"}  # 工具直发写别的群：消息里写「【工具:四】」，不把群号写进群友的话（日志里的原话预览只打 5 位以上的数字）
SECRET = "e2e-secret-uvwxyzabcdefghijkmnopqrs"
NAMES = ("阿木", "阿珍", "小橙", "老王", "大刘", "测试鱼")  # 群友和它自己的名字（都是编的）：隐私守护按这些搜（群名「群7001」按号码搜）
SLOW = max(1.0, float(os.environ.get("E2E_SLOW") or 1))
RES = []


def _import_from(path_text):
    """插件里不 import astrbot 的那几个模块（core/*）；导不进来 → None"""
    sys.path.insert(0, str(PLUGIN_SRC.parent))
    try:
        return importlib.import_module(f"{PNAME}.{path_text}")
    except Exception:  # noqa: BLE001
        return None
    finally:
        sys.path.remove(str(PLUGIN_SRC.parent))


def _notes_head():
    """给模型的段头：读插件 core/notes.py 的 HEAD（不写死）"""
    mod = _import_from("core.notes")
    if mod is not None and getattr(mod, "HEAD", ""):
        return mod.HEAD
    text = (PLUGIN_SRC / "core" / "notes.py").read_text(encoding="utf-8")
    return re.search(r'^HEAD = "([^"]+)"', text, re.M).group(1)


def _judge_mark():
    """插件问模型时 system 里的第一句（core/judge.py 的 JUDGE_SYSTEM 开头），假模型按它认出「这是在问拿不准的那句」"""
    text = (PLUGIN_SRC / "core" / "judge.py").read_text(encoding="utf-8")
    m = re.search(r'JUDGE_SYSTEM = """([^：:\n]{6,40})', text)
    return m.group(1) if m else "你在帮 QQ 群里的一个聊天机器人看一条消息"


HEAD = _notes_head()
JUDGE_MARK = _judge_mark()


def _load_fishkit():
    """插件自带的 fishkit.py（拿它的 Masker 按同一份盐算「群#xxxx」、拿 core_error_head 认 AstrBot 的报错文案）。
    载入时不让它 import astrbot（一 import 就会在当前目录建 data/：统一做法五.1）"""
    block = [k for k in ("astrbot", "astrbot.api") if k not in sys.modules]
    for k in block:
        sys.modules[k] = None
    try:
        spec = importlib.util.spec_from_file_location("fishkit_e2e2", PLUGIN_SRC / "fishkit.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        for k in block:
            sys.modules.pop(k, None)
    return mod


FK = _load_fishkit()
_MK = []


def masker():
    """插件在自己的数据目录（data/plugin_data/<插件名>/，v0.2.1 起只在这里）建的那份盐 → 同样的 Masker（只读、不建）"""
    if not _MK:
        p = ROOT / "data" / "plugin_data" / PNAME / "fishkit_mask_salt.txt"
        if p.exists() and len(p.read_text(encoding="utf-8").strip()) >= 16:
            _MK.append(FK.Masker(p.read_text(encoding="utf-8").strip()))
    return _MK[0] if _MK else None


PD_BEFORE = []  # 插件起来之前 data/plugin_data 下有什么（跑完比一比：除了本插件目录不许多出别的）


def plugin_data_names():
    d = ROOT / "data" / "plugin_data"
    return sorted(x.name for x in d.iterdir()) if d.is_dir() else []


def G(gid):
    m = masker()
    return m.gid(gid, remember=False) if m else "群#?"


def leaks(text):
    """这段字里出现了哪些测试用的原号码、原名字（号码前后不挨着别的数字才算）"""
    s = str(text or "")
    out = [str(x) for x in (OWNER, ADMIN2, ORANGE, WANG, ASTR, SELF, G1, G2, G3, G4) if re.search(rf"(?<!\d){x}(?!\d)", s)]
    out += [n for n in NAMES if n in s]
    return out


def check(cond, msg, why=""):
    RES.append((bool(cond), msg))
    print(("  [过]   " if cond else "  [没过] ") + msg + ("" if cond or not why else f"\n           {str(why)[:900]}"), flush=True)
    return bool(cond)


PLUGIN_LINE = re.compile(r"\[群管说了算\]|\[astrbot_plugin_fatfish_groupadmin[\].]")


def plugin_lines(text):
    return [ln for ln in text.splitlines() if PLUGIN_LINE.search(ln)]


def boot_doctor_ok(text):
    lines = [ln for ln in plugin_lines(text) if "体检【" in ln or "体检（开机）" in ln or "体检（平台加载完）" in ln]
    bad = [ln for ln in lines if not ("体检【要处理】" in ln or "体检【建议】" in ln or "体检（开机）：" in ln or "体检（平台加载完）：" in ln)]
    return lines, bad


LOG_REC = re.compile(r"\n\[\d\d:\d\d:\d\d")  # 下一条日志的开头


def real_tracebacks(text):
    """日志里不该有的 Traceback（每段到下一条日志为止）。只放过两种 AstrBot 自己记的：
    ① 自带「主动回复」被别的插件拦下时它打的那段（builtin_stars/astrbot/main.py 里的 GeneratorExit）；
    ② 这个测试故意让假模型报错（X 段的 402 Insufficient Balance）时，AstrBot 记「Chat Model … request error」带的那段
    （loguru 连调用它的那几层一起打，最后一行是那个 402）。别的一律算（本插件的当然也在里面）"""
    out = []
    for chunk in text.split("Traceback (most recent call last):")[1:]:
        body = LOG_REC.split(chunk, 1)[0]
        lines = [ln for ln in body.strip().splitlines() if ln.strip()]
        last = lines[-1].strip() if lines else ""
        if last == "GeneratorExit" and "builtin_stars/astrbot/main.py" in body:
            continue
        if last.startswith("openai.APIStatusError") and "402 - Insufficient Balance" in last:
            continue
        out.append(body[:1200])
    return out


def bj_day(ts=None):
    return time.strftime("%Y%m%d", time.gmtime((time.time() if ts is None else ts) + 8 * 3600))


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


LLM_PORT, WS_PORT, DASH_PORT = free_port(), free_port(), free_port()
ROOT = Path(tempfile.mkdtemp(prefix="astrbot-e2e-ga2-"))
T0 = time.time()
LOGS = [ROOT / "astrbot_stdout.log"]  # 每起一次 AstrBot 一个日志文件
calls = []  # 对话请求：[(第几个, 最后一条的字)]
judge_calls = []  # 插件问模型「这句是不是让它安静」的那几次
cron_calls = []  # 定时任务那一轮（按 note 里的 E2ECRON-xxx 认）
HOLD = {}  # 慢回：标记 → asyncio.Event（测试放行）
HELD = []  # 已经到了、正在压着的标记
JUDGE_FAIL = {"on": False}  # 问模型的那几次一律回 402
SHUT = {}  # 群 -> 它被禁言到几点（假 QQ 回剩余秒数 shut_up_time，不给 shut_up_timestamp）
ALL_SHUT = {}


# ───────────── 假模型 ─────────────
def text_of(m):
    c = (m or {}).get("content")
    if isinstance(c, str):
        return c
    if isinstance(c, list):
        return "".join(str(p.get("text") or "") for p in c if isinstance(p, dict))
    return "" if c is None else json.dumps(c, ensure_ascii=False)


def after_tool(msgs):
    """这一次是工具跑完以后的那一问（最后一个 tool 结果在最后一条 user 之后）"""
    last_user = max((i for i, m in enumerate(msgs) if m.get("role") == "user"), default=-1)
    last_tool = max((i for i, m in enumerate(msgs) if m.get("role") == "tool"), default=-1)
    return last_tool > last_user


def send_tool(text, session=""):
    args = {"messages": [{"type": "plain", "text": text}]}
    if session:
        args["session"] = session
    return {"name": "send_message_to_user", "arguments": json.dumps(args, ensure_ascii=False)}


def reply(body, text=None, tool=None):
    if body.get("stream"):
        return ("sse", text, tool)
    msg = {"role": "assistant", "content": text}
    fin = "stop"
    if tool:
        msg = {"role": "assistant", "content": None, "tool_calls": [
            {"id": f"call_{int(time.time() * 1000)}", "type": "function", "function": tool}]}
        fin = "tool_calls"
    return web.json_response({
        "id": "x", "object": "chat.completion", "created": int(time.time()), "model": body.get("model", "fake"),
        "choices": [{"index": 0, "message": msg, "finish_reason": fin}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
    })


async def sse(request, body, text=None, tool=None):
    """流式请求（OpenAI 兼容的 SSE）：字分两块发；工具调用一块发完；最后一块带 finish_reason 和 usage"""
    resp = web.StreamResponse(headers={"Content-Type": "text/event-stream", "Cache-Control": "no-cache"})
    await resp.prepare(request)
    base = {"id": "x", "object": "chat.completion.chunk", "created": int(time.time()), "model": body.get("model", "fake")}

    async def put(delta, fin=None, usage=None):
        d = dict(base, choices=[{"index": 0, "delta": delta, "finish_reason": fin}])
        if usage:
            d["usage"] = usage
        await resp.write(("data: " + json.dumps(d, ensure_ascii=False) + "\n\n").encode())

    if tool:
        await put({"role": "assistant", "content": None, "tool_calls": [
            {"index": 0, "id": f"call_{int(time.time() * 1000)}", "type": "function", "function": tool}]})
        fin = "tool_calls"
    else:
        t = str(text or "")
        half = max(1, len(t) // 2)
        await put({"role": "assistant", "content": t[:half]})
        await put({"content": t[half:]})
        fin = "stop"
    await put({}, fin, {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15})
    await resp.write(b"data: [DONE]\n\n")
    await resp.write_eof()
    return resp


def _err(body):
    return web.json_response({"error": {"message": "Insufficient Balance", "type": "invalid_request_error"}}, status=402)


async def chat_completions(request):
    out = await _answer(request)
    if isinstance(out, tuple) and out and out[0] == "sse":
        body = await request.json()
        return await sse(request, body, out[1], out[2])
    return out


async def _answer(request):
    body = await request.json()
    msgs = body.get("messages") or []
    last = text_of(msgs[-1]) if msgs else ""
    sysmsg = " ".join(text_of(m) for m in msgs if m.get("role") == "system")
    if JUDGE_MARK in sysmsg:
        judge_calls.append(last)
        if JUDGE_FAIL["on"]:  # 402：AstrBot 不重试
            return _err(body)
        return reply(body, json.dumps({"target": "me", "action": "quiet", "minutes": None, "confidence": 90}))
    if after_tool(msgs):
        return reply(body, "工具发完了")
    m = re.search(r"E2ECRON-([a-z]+)", last)
    if m:
        cron_calls.append(m.group(1))
        return reply(body, tool=send_tool(f"定时提醒{m.group(1)}"))
    calls.append((len(calls) + 1, last))
    n = len(calls)
    ft = re.search(r"【定时:([a-z]+)】", last)
    if ft:  # 模型自己用 future_task 约一个 10 秒以后的提醒（note 里带 E2ECRON-xxx：到点那一轮上面认得出）
        run_at = datetime.fromtimestamp(time.time() + 10, timezone.utc).isoformat()
        return reply(body, tool={"name": "future_task", "arguments": json.dumps(
            {"action": "create", "name": f"e2e {ft.group(1)}", "note": f"E2ECRON-{ft.group(1)} 提醒大家喝水", "run_once": True,
             "run_at": run_at}, ensure_ascii=False)})
    hold = re.search(r"【慢:([a-z]+)】", last)
    tag = hold.group(1) if hold else ""
    if tag:
        HELD.append(tag)
        ev = HOLD.setdefault(tag, asyncio.Event())
        try:
            await asyncio.wait_for(ev.wait(), 60 * SLOW)
        except asyncio.TimeoutError:
            pass
    if "【错】" in last:
        return _err(body)
    t = re.search(r"【工具(?::([^】]+))?】", last)
    if t:
        target = next((g for g, nm in GNAME.items() if nm == t.group(1)), None) if t.group(1) else None
        return reply(body, tool=send_tool("工具直发：好的", f"{PID}:GroupMessage:{target}" if target else ""))
    return reply(body, f"慢的那条回复{tag}" if tag else f"收到第{n}句")


async def models(request):
    return web.json_response({"object": "list", "data": [{"id": "fake-model", "object": "model"}]})


# ───────────── 假 QQ 端（NapCat 反向 WebSocket）─────────────
class FakeQQ:
    def __init__(self, sent=None, acts=None, mid=1000):
        self.ws = None
        self.mid = mid
        self.sent = sent if sent is not None else []  # (群 / ("p", QQ), 文字, 时间)
        self.acts = acts if acts is not None else []  # (动作, 参数, 时间)：它调了哪些 OneBot 接口
        self.store = {}
        self.names = {SELF: "测试鱼", OWNER: "阿木", ADMIN2: "阿珍", ORANGE: "小橙", WANG: "老王", ASTR: "大刘"}
        self.roles = {OWNER: "owner", ADMIN2: "admin"}
        self.new_sent = asyncio.Event()

    async def connect(self):
        for _ in range(240):
            try:
                self.ws = await websockets.connect(
                    f"ws://127.0.0.1:{WS_PORT}/ws/",
                    additional_headers={"X-Self-ID": str(SELF), "X-Client-Role": "Universal"},
                )
                break
            except Exception:
                await asyncio.sleep(0.5)
        if not self.ws:
            raise RuntimeError("连不上 AstrBot 的反向 WebSocket")
        asyncio.create_task(self.loop())
        await self.ws.send(json.dumps({"post_type": "meta_event", "meta_event_type": "lifecycle", "sub_type": "connect",
                                       "self_id": SELF, "time": int(time.time())}))

    async def loop(self):
        try:
            async for raw in self.ws:
                try:
                    d = json.loads(raw)
                except Exception:
                    continue
                if "action" in d:
                    await self.on_action(d)
        except websockets.exceptions.ConnectionClosed:
            pass

    async def on_action(self, d):
        act, p, echo = d["action"], d.get("params") or {}, d.get("echo")
        self.acts.append((act, dict(p), time.time()))
        data = {}
        if act in ("send_group_msg", "send_msg", "send_private_msg"):
            self.mid += 1
            msg = p.get("message")
            text = ("".join((s.get("data") or {}).get("text", "") for s in msg if isinstance(s, dict) and s.get("type") == "text")
                    if isinstance(msg, list) else str(msg))
            where = int(p.get("group_id") or 0) or ("p", int(p.get("user_id") or 0))
            self.sent.append((where, text, time.time()))
            self.store[self.mid] = {
                "message_id": self.mid, "message_type": "group", "group_id": p.get("group_id"),
                "sender": {"user_id": SELF, "nickname": self.names[SELF]}, "user_id": SELF, "self_id": SELF,
                "time": int(time.time()), "message": msg if isinstance(msg, list) else [{"type": "text", "data": {"text": text}}],
            }
            data = {"message_id": self.mid}
            self.new_sent.set()
        elif act == "get_group_member_info":
            uid, gid = int(p.get("user_id") or 0), int(p.get("group_id") or 0)
            data = {"user_id": uid, "group_id": gid, "nickname": self.names.get(uid, "某人"), "card": self.names.get(uid, ""),
                    "role": self.roles.get(uid, "member")}
            if uid == SELF:  # 这个协议端给的是剩余秒数（shut_up_time），没有 shut_up_timestamp（groupadmin-08①）
                data["shut_up_time"] = max(0, int(SHUT.get(gid, 0) - time.time()))
        elif act == "get_group_info":
            gid = int(p.get("group_id") or 0)
            data = {"group_id": gid, "group_name": f"群{gid}", "member_count": 10, "group_all_shut": -1 if ALL_SHUT.get(gid) else 0}
        elif act == "get_group_list":  # 这个协议端的群列表不带全员禁言的字段（groupadmin-08③：插件要补调 get_group_info）
            data = [{"group_id": g, "group_name": f"群{g}", "member_count": 10} for g in (G1, G2, G3, G4)]
        elif act == "get_stranger_info":
            uid = int(p.get("user_id") or 0)
            data = {"user_id": uid, "nickname": self.names.get(uid, "某人")}
        elif act == "get_msg":
            data = self.store.get(int(p.get("message_id") or 0)) or {}
        elif act == "get_login_info":
            data = {"user_id": SELF, "nickname": self.names[SELF]}
        await self.ws.send(json.dumps({"status": "ok", "retcode": 0, "data": data, "echo": echo}))

    async def say(self, gid, uid, text, at_bot=False, quote=None, ats=()):
        """群里说一句 → 这条的 message_id。ats：句子后面再 @ 这几个人（「别理他 @老王」）"""
        self.mid += 1
        segs = []
        if quote:
            segs.append({"type": "reply", "data": {"id": str(quote)}})
        if at_bot:
            segs.append({"type": "at", "data": {"qq": str(SELF)}})
            segs.append({"type": "text", "data": {"text": " " + text}})
        else:
            segs.append({"type": "text", "data": {"text": text}})
        for a in ats:
            segs.append({"type": "at", "data": {"qq": str(a)}})
        ev = {
            "post_type": "message", "message_type": "group", "sub_type": "normal", "message_id": self.mid,
            "group_id": gid, "user_id": uid, "self_id": SELF, "time": int(time.time()), "message": segs,
            "raw_message": text, "font": 0,
            "sender": {"user_id": uid, "nickname": self.names.get(uid, "某人"), "card": self.names.get(uid, ""),
                       "role": self.roles.get(uid, "member")},
        }
        self.store[self.mid] = dict(ev)
        await self.ws.send(json.dumps(ev, ensure_ascii=False))
        return self.mid

    async def say_private(self, uid, text):
        self.mid += 1
        ev = {
            "post_type": "message", "message_type": "private", "sub_type": "friend", "message_id": self.mid,
            "user_id": uid, "self_id": SELF, "time": int(time.time()), "message": [{"type": "text", "data": {"text": text}}],
            "raw_message": text, "font": 0, "sender": {"user_id": uid, "nickname": self.names.get(uid, "某人")},
        }
        await self.ws.send(json.dumps(ev, ensure_ascii=False))
        return self.mid

    async def notice(self, **kw):
        ev = {"post_type": "notice", "self_id": SELF, "time": int(time.time())}
        ev.update(kw)
        await self.ws.send(json.dumps(ev, ensure_ascii=False))

    async def wait_reply(self, where, start, timeout=8.0, pred=None):
        """从 sent[start:] 起它在这个地方发的（按条数算）；pred 给了就等到有一条满足它。等 timeout × E2E_SLOW 秒"""
        end = time.monotonic() + timeout * SLOW
        while True:
            got = [s for s in self.sent[start:] if s[0] == where]
            if got and (pred is None or any(pred(s[1]) for s in got)):
                return got
            if time.monotonic() >= end:
                return got if pred is None else []
            self.new_sent.clear()
            try:
                await asyncio.wait_for(self.new_sent.wait(), max(0.05, end - time.monotonic()))
            except asyncio.TimeoutError:
                pass


def setup_root():
    env = dict(os.environ, ASTRBOT_ROOT=str(ROOT))
    subprocess.run([ASTRBOT, "init", "-y"], cwd=ROOT, env=env, check=True, capture_output=True)
    shutil.copytree(PLUGIN_SRC, ROOT / "data" / "plugins" / PNAME, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".git", "tests", ".ruff_cache"))
    code = f"from astrbot.core.config.astrbot_config import AstrBotConfig;AstrBotConfig(config_path=r'{ROOT / 'data' / 'cmd_config.json'}')"
    subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, check=True, capture_output=True)
    p = ROOT / "data" / "cmd_config.json"
    cfg = json.loads(p.read_text(encoding="utf-8-sig"))
    cfg["platform"] = [{"id": PID, "type": "aiocqhttp", "enable": True, "ws_reverse_host": "127.0.0.1", "ws_reverse_port": WS_PORT, "ws_reverse_token": ""}]
    cfg["provider"] = [{
        "id": "fake", "type": "openai_chat_completion", "provider_type": "chat_completion", "enable": True,
        "key": ["sk-fake"], "api_base": f"http://127.0.0.1:{LLM_PORT}/v1", "model": "fake-model", "timeout": 30, "modalities": ["text", "tool_use"],
    }]
    cfg.setdefault("provider_settings", {})["default_provider_id"] = "fake"
    cfg["provider_settings"]["streaming_response"] = False
    cfg["admins_id"] = [str(ASTR)]
    cfg["wake_prefix"] = ["/", "小鱼"]  # 2 个字以上的唤醒词也当它的名字（groupadmin-C2）；插件配置里不填名字
    cfg["provider_ltm_settings"]["active_reply"] = {
        "enable": True, "method": "possibility_reply", "possibility_reply": 1.0, "whitelist": [str(G1), str(G2), str(G3)],
    }
    cfg["platform_settings"]["rate_limit"]["count"] = 1000
    cfg.setdefault("dashboard", {})["port"] = DASH_PORT
    cfg["dashboard"]["host"] = "127.0.0.1"
    cfg["dashboard"]["jwt_secret"] = SECRET
    p.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    cdir = ROOT / "data" / "config"
    cdir.mkdir(parents=True, exist_ok=True)
    (cdir / f"{PNAME}_config.json").write_text(
        json.dumps({"names": [], "use_llm": True, "extra_quiet_words": ["退下"]}, ensure_ascii=False), encoding="utf-8")
    PD_BEFORE[:] = plugin_data_names()


def edit_json(path, fn):
    p = Path(path)
    d = json.loads(p.read_text(encoding="utf-8-sig"))
    fn(d)
    p.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")


def log_text(i=None):
    files = LOGS if i is None else [LOGS[i]]
    return "\n".join(f.read_text(encoding="utf-8", errors="replace") for f in files if f.exists())


def start_astrbot(log_path):
    env = dict(os.environ, ASTRBOT_ROOT=str(ROOT), DASHBOARD_PORT=str(DASH_PORT), PYTHONUNBUFFERED="1")
    log = open(log_path, "w", encoding="utf-8")
    return subprocess.Popen([ASTRBOT, "run"], cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT), log


def stop_astrbot(proc, sig=signal.SIGINT, wait=25):
    """先 SIGINT（AstrBot 收尾、插件 terminate 写盘），等不到再 kill"""
    try:
        proc.send_signal(sig)
        proc.wait(wait)
    except Exception:  # noqa: BLE001
        proc.kill()
        try:
            proc.wait(10)
        except Exception:  # noqa: BLE001
            pass


async def wait_for(pred, timeout):
    """等 pred() 为真（每 0.2 秒看一次），最多 timeout × E2E_SLOW 秒 → 等到了没有"""
    end = time.monotonic() + timeout * SLOW
    while time.monotonic() < end:
        try:
            if pred():
                return True
        except Exception:  # noqa: BLE001
            pass
        await asyncio.sleep(0.2)
    try:
        return bool(pred())
    except Exception:  # noqa: BLE001
        return False


async def main():
    setup_root()
    app = web.Application()
    app.router.add_post("/v1/chat/completions", chat_completions)
    app.router.add_get("/v1/models", models)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", LLM_PORT).start()
    proc, logf = start_astrbot(LOGS[0])
    qq = FakeQQ()
    token = jwt.encode({"username": "astrbot", "exp": int(time.time()) + 7200}, SECRET, algorithm="HS256")
    hdr = {"Authorization": f"Bearer {token}"}
    dash = f"http://127.0.0.1:{DASH_PORT}"
    base = f"{dash}/api/v1/plugins/extensions/{PNAME}"
    panel = []  # 面板接口回的 JSON：隐私守护要看

    async def ask(gid, uid, text, at_bot=False, timeout=8.0, quote=None, ats=(), pred=None):
        """说一句 → (这之后它在这个群发的, 这之后模型收到的对话请求的字, 这条的 message_id)"""
        n0, s0 = len(calls), len(qq.sent)
        mid = await qq.say(gid, uid, text, at_bot=at_bot, quote=quote, ats=ats)
        got = await qq.wait_reply(gid, s0, timeout, pred=pred)
        await asyncio.sleep(0.3 * SLOW)
        return got, [c[1] for c in calls[n0:]], mid

    async def silent(gid, uid, text, at_bot=False, wait=4.0, ats=()):
        """说一句、等一会儿 → (它在这个群发了什么, 模型收到的请求, message_id)：应该什么都没有"""
        n0, s0 = len(calls), len(qq.sent)
        mid = await qq.say(gid, uid, text, at_bot=at_bot, ats=ats)
        await asyncio.sleep(wait * SLOW)
        return [s for s in qq.sent[s0:] if s[0] == gid], [c[1] for c in calls[n0:]], mid

    async def private(uid, text):
        s0 = len(qq.sent)
        await qq.say_private(uid, text)
        return await qq.wait_reply(("p", uid), s0)

    def emoji_on(mid):
        """假 QQ 收到的、贴在这条消息上的表情（set_msg_emoji_like）→ [emoji_id]"""
        return [str(p.get("emoji_id")) for a, p, _t in qq.acts if a == "set_msg_emoji_like" and str(p.get("message_id")) == str(mid)]

    async def state():
        async with aiohttp.ClientSession() as s:
            async with s.get(f"{base}/state", headers=hdr) as r:
                d = await r.json(content_type=None)
        panel.append(json.dumps(d, ensure_ascii=False))
        return (d or {}).get("data") or {}

    async def api_get(path, params=None):
        async with aiohttp.ClientSession() as s:
            async with s.get(f"{base}/{path}", headers=hdr, params=params or {}) as r:
                d = await r.json(content_type=None)
        panel.append(json.dumps(d, ensure_ascii=False))
        return (d or {}).get("data") or {}

    def row_of(st, gid):
        return next((g for g in st.get("groups") or [] if g.get("show") == G(gid)), {})

    async def cron_run(gid, tag):
        """用 AstrBot 面板的定时任务接口（两版一样：/api/cron/jobs）建一个只跑一次的任务（不启用、不会自己到点），再马上跑它 →
        (建成了没有, 跑起来没有)。note 里带 E2ECRON-tag：假模型认出这一轮，回一个 send_message_to_user「定时提醒tag」"""
        run_at = datetime.fromtimestamp(time.time() + 3600, timezone.utc).isoformat()
        body = {"name": f"e2e {tag}", "note": f"E2ECRON-{tag} 到点提醒一下大家", "session": f"{PID}:GroupMessage:{gid}",
                "run_once": True, "run_at": run_at, "enabled": False}
        async with aiohttp.ClientSession() as s:
            async with s.post(f"{dash}/api/cron/jobs", headers=hdr, json=body) as r:
                d = await r.json(content_type=None)
            job = (d or {}).get("data") or {}
            jid = str(job.get("job_id") or job.get("id") or "")
            if not jid:
                return False, d
            async with s.post(f"{dash}/api/cron/jobs/{jid}/run", headers=hdr) as r:
                d2 = await r.json(content_type=None)
        return True, ((d2 or {}).get("status") == "ok", jid)

    async def held(tag, timeout=10.0):
        return await wait_for(lambda: tag in HELD, timeout)

    def mark():
        """日志现在写到哪了：后面只看这之后新写的（同一句话前面几段也写过，不能拿老的那行当这次的）"""
        return len(log_text())

    def since(m):
        return log_text()[m:]

    def release(tag):
        HOLD.setdefault(tag, asyncio.Event()).set()

    try:
        await qq.connect()
        await asyncio.sleep(4 * SLOW)
        text = log_text()
        check(PNAME in text and "[群管说了算] v" in text and not real_tracebacks(text), "AstrBot 起来了、插件加载了、没有报错", text[-1500:])
        check(masker() is not None, "（准备）插件建好了打码用的盐（测试按同一份盐算「群#xxxx」）")

        # ═════════ K 禁言字段兼容 ═════════
        print("\n[K 禁言字段兼容（这个假 QQ：群列表不带 group_all_shut，它的禁言给剩余秒数 shut_up_time）]")
        ok = await wait_for(lambda: {int(p.get("group_id") or 0) for a, p, _t in qq.acts if a == "get_group_info"} >= {G1, G2, G3, G4}
                            and "查了一遍各个群的禁言" in log_text(), 30)  # 那行日志在最后一个 get_group_info 回来以后才写：一起等
        check(ok and any(a == "get_group_list" for a, _p, _t in qq.acts) and "查了一遍各个群的禁言" in log_text(),
              "查所有群的禁言时，群列表不带全员禁言的字段 → 每个群补调了一次 get_group_info", [a for a, _p, _t in qq.acts][:20])
        got, _, _ = await ask(G2, WANG, "你好", at_bot=True)
        check(got, "（准备）有人 @ 它：回了")
        SHUT[G2] = time.time() + 3600  # 它在 G2 被禁言 1 小时（假 QQ 只回剩余秒数）
        await qq.notice(notice_type="group_ban", sub_type="ban", group_id=G2, user_id=SELF, operator_id=OWNER, duration=0)
        ok = await wait_for(lambda: f"{G(G2)} 它被禁言了：查到它被禁言到" in log_text(), 8)
        check(ok, "禁言通知没带时长 → 去查 QQ：shut_up_time 是剩余秒数也认得（查到它被禁言到几点）", log_text()[-600:])
        got, req, _ = await silent(G2, WANG, "在吗在吗", at_bot=True, wait=3)
        check(not got and not req, "被禁言着：@ 它不回、模型都不叫", (got, req[-1:]))
        got, req, mid = await silent(G2, OWNER, "安静点", at_bot=True, wait=3)
        check(not emoji_on(mid) and "群主「阿*」让它安静" in log_text(), "被禁言的群里群主让它安静：状态照改，但不贴表情（贴了也贴不上）", emoji_on(mid))
        n_said = len(qq.sent)
        await qq.say(G2, OWNER, "/说了算 解除")
        ok = await wait_for(lambda: f"{G(G2)} 群主「阿*」用指令解除了" in log_text()
                            and "用指令清了禁言记录，去 QQ 复查：它还被 QQ 禁言到" in log_text() and "记录恢复了" in log_text(), 10)
        st = await state()
        g2 = row_of(st, G2)
        check(ok and g2.get("ban") and any("记录恢复了" in str(e.get("text")) for e in st.get("log") or []),
              "/说了算 解除时 QQ 那边还禁着 → 马上去 QQ 复查、禁言记录恢复了（日志、面板「最近发生的」里都看得到，面板这个群还是禁言）",
              (g2.get("ban"), [e.get("text") for e in (st.get("log") or [])[:3]], log_text()[-500:]))
        await asyncio.sleep(1 * SLOW)
        check(not [s for s in qq.sent[n_said:] if s[0] == G2 and "收到第" in s[1]], "这期间 G2 没有模型的回复发出去", qq.sent[n_said:])

        # ═════════ A 指令 ═════════
        print("\n[A 指令：/说了算 安静|静音 [时长]、/说了算 我、/群管说了算]")
        got, _, _ = await ask(G1, WANG, "大家好", at_bot=True)
        check(got, "（准备）有人 @ 它：回了（这个群有了对话，主动回复才接得上）")
        await asyncio.sleep(1)
        got, _, _ = await ask(G1, OWNER, "/说了算 安静 30分钟")
        r = got[-1][1] if got else ""
        check(got and "本群安静到" in r and "（群主「阿*」设的，30 分钟）" in r and not leaks(r),
              "群主 /说了算 安静 30分钟 → 安静到 30 分钟后（回一行，名字打码）", got)
        got, req, _ = await silent(G1, WANG, "今天中午吃啥")
        check(not got and not req, "安静中：没 @ 的话主动回复不接（连模型都没叫）", (got, req[-1:]))
        got, _, _ = await ask(G1, WANG, "/说了算 静音")
        check(got and "你说的不算" in got[-1][1] and "只有" in got[-1][1], "群友 /说了算 静音 → 没权限", got)
        got, _, _ = await ask(G1, WANG, "/说了算 我")
        r = got[-1][1] if got else ""
        check(got and "你在本群是群员（QQ 给的身份）" in r and "不算" in r and "AstrBot 管理员：" not in r,
              "/说了算 我（群里）：只说 QQ 给的身份和算不算", got)
        got, _, _ = await ask(G1, ASTR, "/说了算 我")
        r = got[-1][1] if got else ""
        check(got and "你在本群是群员（QQ 给的身份）" in r and "AstrBot 管理员：是" not in r and not leaks(r),
              "AstrBot 管理员在群里发 /说了算 我：群里也不说他是 AstrBot 管理员", got)
        got = await private(ASTR, "/说了算 我")
        r = got[-1][1] if got else ""
        check(got and "AstrBot 管理员：是" in r and not leaks(r), "私聊 /说了算 我：才说「AstrBot 管理员：是」", got)
        got, _, _ = await ask(G1, OWNER, "/群管说了算 解除")
        check(got and "恢复正常了" in got[-1][1], "别名 /群管说了算 解除 能用 → 恢复", got)
        await asyncio.sleep(1)
        got, _, _ = await ask(G1, WANG, "那现在呢")
        check(got, "恢复以后没 @ 的话又接了")

        # ═════════ C 自定义说法、唤醒词 ═════════
        print("\n[C 自定义说法「退下」、AstrBot 唤醒词「小鱼」]")
        got, _, _ = await ask(G3, WANG, "嗨", at_bot=True)
        check(got, "（准备）G3 有人 @ 它：回了")
        await asyncio.sleep(1)
        got, req, mid = await ask(G3, OWNER, "我也想退下了", at_bot=True)
        check(got and req and "让你在这个群安静" not in req[-1], "群主 @ 它「我也想退下了」：不算（只认整句说「退下」）", (req or [""])[-1][-300:])
        got, _, _ = await ask(G3, WANG, "/说了算")
        check(got and "现在：正常" in got[-1][1], "状态还是正常", got)
        got, req, mid = await ask(G3, OWNER, "退下", at_bot=True)
        check(got and req and "群主「阿木」刚才这句是让你在这个群安静：到 " in req[-1], "群主 @ 它「退下」（配置里的自定义说法）→ 安静", (req or [""])[-1][-300:])
        ok = await wait_for(lambda: emoji_on(mid), 5)
        check(ok and emoji_on(mid) == ["124"], "改了状态：假 QQ 收到 set_msg_emoji_like（message_id 是那条「退下」、emoji_id 124）", qq.acts[-5:])
        got, req, _ = await silent(G3, WANG, "随便聊聊")
        check(not got and not req, "安静中：没 @ 的不接", (got, req[-1:]))
        got, req, mid = await ask(G3, ADMIN2, "可以说话了", at_bot=True)
        check(got and req and "群管理员撤不掉，状态没变" in req[-1], "群管理员「可以说话了」撤不掉群主的（照回，请求里写着撤不掉）", (req or [""])[-1][-300:])
        await asyncio.sleep(2 * SLOW)
        check(not emoji_on(mid), "没改成的那句不贴表情", emoji_on(mid))
        got, _, _ = await ask(G3, OWNER, "/说了算 解除")
        check(got and "恢复正常了" in got[-1][1], "群主 /说了算 解除 → 恢复", got)
        got, req, mid = await ask(G4, OWNER, "小鱼 安静点")
        check(got and req and "群主「阿木」刚才这句是让你在这个群安静：到 " in req[-1],
              "群主不 @、用 AstrBot 唤醒词说「小鱼 安静点」→ 安静（插件配置里没填名字：唤醒词当它的名字；G4 没开主动回复）",
              (got, (req or [""])[-1][-300:]))
        got, req, _ = await ask(G4, OWNER, "小鱼 可以说话了")
        check(got and req and "群主「阿木」刚才这句是让你恢复正常说话" in req[-1], "「小鱼 可以说话了」→ 恢复", (req or [""])[-1][-300:])

        # ═════════ R 常驻档 ═════════
        print("\n[R 常驻档]")
        got, _, _ = await ask(G1, OWNER, "/说了算 常驻 安静")
        r = got[-1][1] if got else ""
        check(got and "本群常驻「安静」" in r and "不会自己到点" in r and "群主「阿*」" in r and not leaks(r), "群主 /说了算 常驻 安静 → 设上了", got)
        got, _, _ = await ask(G1, ADMIN2, "/说了算 常驻 静音")
        check(got and "能设、撤常驻档" in got[-1][1] and "本群常驻「静音」" not in got[-1][1], "群管理员设常驻档：被拒（默认只给群主、AstrBot 管理员）", got)
        got, req, _ = await ask(G1, OWNER, "可以说话了", at_bot=True)
        check(got and req and "这个群是常驻「安静」" in req[-1] and "只撤临时的，状态没变" in req[-1],
              "群主「可以说话了」→ 还是常驻安静（模型请求里写着常驻、「可以说话了」只撤临时的）", (req or [""])[-1][-400:])
        await asyncio.sleep(1)
        got, req, _ = await silent(G1, WANG, "还安静着吗")
        check(not got and not req, "常驻安静中：没 @ 的不接", (got, req[-1:]))
        got, _, _ = await ask(G1, OWNER, "/说了算 常驻 取消")
        check(got and "撤了常驻档" in got[-1][1], "/说了算 常驻 取消 → 撤了", got)
        await asyncio.sleep(1)
        got, _, _ = await ask(G1, WANG, "那现在呢")
        check(got, "撤了常驻档以后：没 @ 的话又接了")

        # ═════════ I 别理某人 ═════════
        print("\n[I 群管让它别理某个群友]")
        got, req, mid = await ask(G3, OWNER, "别理他", at_bot=True, ats=(WANG,))
        check(got and req and "刚才这句是让你别接" in req[-1] and "他的话（@ 你、引用你的也算）不会交给你" in req[-1],
              "群主 @ 它「别理他 @老王」→ 设上了（模型请求里写着谁让你别接谁、到几点）", (req or [""])[-1][-400:])
        ok = await wait_for(lambda: emoji_on(mid), 5)
        check(ok, "设上了：在群主那条上贴了表情", qq.acts[-5:])
        got, req, _ = await silent(G3, WANG, "在吗", at_bot=True)
        check(not got and not req, "老王 @ 它：不回（模型都不叫）", (got, req[-1:]))
        got, _, _ = await ask(G3, ORANGE, "那我呢", at_bot=True)
        check(got, "别人 @ 它照回")
        got, req, _ = await ask(G3, OWNER, "别理他", at_bot=True, ats=(ADMIN2,))
        check(got and req and "这件事不对群主、群管理员、AstrBot 管理员用，没设" in req[-1], "对群管理员用 → 被拒（没设）", (req or [""])[-1][-400:])
        got, _, _ = await ask(G3, ADMIN2, "我还能说话吧", at_bot=True)
        check(got, "群管理员 @ 它照回")
        got, req, _ = await ask(G3, OWNER, "可以理他了", at_bot=True, ats=(WANG,))
        check(got and req and "刚才这句是让你又可以接" in req[-1], "「可以理他了 @老王」→ 撤掉", (req or [""])[-1][-300:])
        got, _, _ = await ask(G3, WANG, "现在理我了吗", at_bot=True)
        check(got, "撤掉以后老王 @ 它照回")

        # ═════════ W 定时任务（AstrBot 自带的 cron）═════════
        print("\n[W 定时任务：安静照常说、被禁言拦下、静音默认放行并计数]")
        await ask(G1, OWNER, "/说了算 安静 2小时")
        s0 = len(qq.sent)
        made, ran = await cron_run(G1, "qa")
        got = await qq.wait_reply(G1, s0, 15, pred=lambda t: "定时提醒qa" in t)
        check(made and got, "安静的群：定时任务照常说（假 QQ 收到了 send_message_to_user 发的那句）", (made, ran, cron_calls))
        s0 = len(qq.sent)
        got, _, _ = await ask(G1, WANG, "【定时:ft】过一会儿提醒大家喝水", at_bot=True, pred=lambda t: "工具发完了" in t)
        got2 = await qq.wait_reply(G1, s0, 40, pred=lambda t: "定时提醒ft" in t)
        check(got and got2, "模型用 future_task 约的提醒（群友 @ 它约的）：到点那一轮在安静的群里照常说", (got[-2:], cron_calls))
        s0, m0 = len(qq.sent), mark()
        b0 = int(row_of(await state(), G2).get("blocked_n") or 0)
        made, ran = await cron_run(G2, "ba")
        await asyncio.sleep(6 * SLOW)
        lt = since(m0)
        b1 = int(row_of(await state(), G2).get("blocked_n") or 0)
        # 日志「同一个群同一个原因一分钟只记一行」：K 段刚记过「它被禁言着」不到一分钟时这一行不出 → 看「今天拦下」多了一条也算
        check(made and not [x for x in qq.sent[s0:] if x[0] == G2]
              and (f"{G(G2)} 它被禁言着 → 定时任务这一轮不跑" in lt or f"{G(G2)} 它被禁言着 → 模型用 send_message_to_user 要发的那条清掉了" in lt
                   or b1 > b0),
              "被禁言的群：定时任务拦下（4.30 在入口就不跑；4.29.4 定时任务只走工具钩子，发的那条清掉）：日志里有，或者「今天拦下」多了一条",
              (made, ran, b0, b1, lt[-600:]))
        await ask(G3, OWNER, "/说了算 静音 2小时")
        s0 = len(qq.sent)
        made, ran = await cron_run(G3, "ma")
        got = await qq.wait_reply(G3, s0, 15, pred=lambda t: "定时提醒ma" in t)
        await asyncio.sleep(1 * SLOW)
        st = await state()
        g3 = row_of(st, G3)
        check(made and got and int(g3.get("let") or 0) >= 1 and int((st.get("cards") or {}).get("let") or 0) >= 1
              and f"{G(G3)} 在静音" in log_text() and "定时任务照常跑（只记一笔" in log_text(),
              "静音的群：定时任务默认照常说，只记一笔（面板「今天」里计数了；mute_blocks_tasks 关着）", (made, got[-1:], g3.get("let"), st.get("cards")))

        # ═════════ M 静音中被 @：默认不贴表情 ═════════
        print("\n[M 静音中被 @]")
        got, req, mid = await silent(G3, WANG, "在吗", at_bot=True)
        check(not got and not req and not emoji_on(mid), "静音中普通群友 @ 它：不回，也不贴表情（react_when_muted_at 默认关）", (got, emoji_on(mid)))

        # ═════════ F 追加输入 ═════════
        print("\n[F 追加输入：静音群里群主那一轮还在跑，普通群友 @ 它]")
        s0 = len(qq.sent)
        await qq.say(G3, OWNER, "【慢:fa】讲个长一点的", at_bot=True)
        check(await held("fa"), "（准备）群主 @ 它，模型那边压着这一轮（还在跑）", HELD)
        n0 = len(calls)
        await qq.say(G3, WANG, "我也想听", at_bot=True)
        await asyncio.sleep(3 * SLOW)
        check(len(calls) == n0 and not any("我也想听" in c[1] for c in calls),
              "普通群友这句没被并进群主那一轮（模型没收到新请求、请求里没有他的话 —— 4.30 并进去会打断重新生成、带着这句再问一次）",
              [c[1][-120:] for c in calls[n0:]])
        release("fa")
        got = await qq.wait_reply(G3, s0, 10, pred=lambda t: "慢的那条回复fa" in t)
        await asyncio.sleep(1.5 * SLOW)
        rest = [x[1] for x in qq.sent[s0:] if x[0] == G3]
        check(got and rest == ["慢的那条回复fa"], "群主那一轮照回；普通群友那句什么都没回", rest)

        # ═════════ S 发送时复查 ═════════
        print("\n[S 发送时复查：叫模型之后群主才说「闭嘴」]")
        await ask(G1, OWNER, "/说了算 解除")
        s0 = len(qq.sent)
        await qq.say(G1, WANG, "【慢:sa】慢慢讲讲", at_bot=True)
        check(await held("sa"), "（准备）老王 @ 它，模型慢回（压着）", HELD)
        n_owner, m0 = len(calls), mark()
        await qq.say(G1, OWNER, "闭嘴", at_bot=True)
        ok = await wait_for(lambda: f"{G(G1)} 群主「阿*」让它静音" in since(m0), 8)
        check(ok, "群主 @ 它「闭嘴」→ 静音（这时候老王那条还在生成）")
        await qq.say(G1, ORANGE, "/说了算")
        got = await qq.wait_reply(G1, s0, 8, pred=lambda t: "现在：静音" in t)
        check(got, "同一时刻的 /说了算 照发（指令回复安静 / 静音不管）", qq.sent[s0:])
        release("sa")
        ok = await wait_for(lambda: any("刚才这句是让你在这个群静音" in c[1] for c in calls[n_owner:]), 12)
        own = [c[0] for c in calls[n_owner:] if "刚才这句是让你在这个群静音" in c[1]]
        got = await qq.wait_reply(G1, s0, 10, pred=lambda t: bool(own) and t == f"收到第{own[0]}句")
        await asyncio.sleep(2 * SLOW)
        texts = [x[1] for x in qq.sent[s0:] if x[0] == G1]
        check(own and got, "群主「闭嘴」这句照回（4.30 上它等老王那一轮收尾再开自己的一轮）", (own, texts))
        check("慢的那条回复sa" not in texts and "模型刚生成的这条不发（叫模型之后状态改了）" in since(m0),
              "老王那条生成完时已经静音 → 发送前复查拦下，假 QQ 收不到", (texts, since(m0)[-500:]))

        # ═════════ T 工具直发 ═════════
        print("\n[T 工具直发 send_message_to_user]")
        await ask(G1, OWNER, "/说了算 解除")
        s0 = len(qq.sent)
        got, _, _ = await ask(G1, WANG, "【工具】帮我发一下", at_bot=True, pred=lambda t: "工具直发：好的" in t)
        check(got, "正常的群：模型用 send_message_to_user 发的照发", qq.sent[s0:])
        await asyncio.sleep(1.5 * SLOW)
        s0 = len(qq.sent)
        await qq.say(G1, WANG, "【慢:ta】【工具】再帮我发一下", at_bot=True)
        check(await held("ta"), "（准备）老王 @ 它，模型慢回（等会儿回一个工具调用）", HELD)
        n_owner, m0 = len(calls), mark()
        await qq.say(G1, OWNER, "闭嘴", at_bot=True)
        ok = await wait_for(lambda: f"{G(G1)} 群主「阿*」让它静音" in since(m0), 8)
        release("ta")
        await wait_for(lambda: any("刚才这句是让你在这个群静音" in c[1] for c in calls[n_owner:]), 12)
        await asyncio.sleep(4 * SLOW)
        texts = [x[1] for x in qq.sent[s0:] if x[0] == G1]
        own = [c[0] for c in calls[n_owner:] if "刚才这句是让你在这个群静音" in c[1]]
        check(ok and "工具直发：好的" not in texts and "工具发完了" not in texts and own and f"收到第{own[0]}句" in texts
              and "模型用 send_message_to_user 要发的那条清掉了" in since(m0),
              "叫模型之后群主让它静音了：工具要发的 messages 清空了、工具跑完后那句也拦了，假 QQ 什么都没收到（群主那句照回）",
              (texts, since(m0)[-400:]))
        await ask(G1, OWNER, "/说了算 解除")
        await ask(G4, OWNER, "/说了算 安静 30分钟")
        s0, m0 = len(qq.sent), mark()
        got, _, _ = await ask(G1, ASTR, "【工具:四】把这句发到那个群", at_bot=True, timeout=8, pred=lambda t: "工具发完了" in t)
        await asyncio.sleep(1.5 * SLOW)
        check(not [x for x in qq.sent[s0:] if x[0] == G4] and f"{G(G4)} 在安静" in since(m0)
              and "从别处发到这个群，清掉了（这个群里没人找它）" in since(m0),
              "目标写别的群（AstrBot 管理员发的）：那个群在安静 → 清掉，那个群什么都没收到", (qq.sent[s0:], since(m0)[-400:]))
        await ask(G4, OWNER, "/说了算 解除")
        s0 = len(qq.sent)
        await qq.say(G1, ASTR, "【工具:四】再发一次到那个群", at_bot=True)
        got = await qq.wait_reply(G4, s0, 10, pred=lambda t: "工具直发：好的" in t)
        check(got, "那个群正常了 → 照发到那个群", qq.sent[s0:])

        # ═════════ X 报错识别 ═════════
        print("\n[X 报错识别：模型报错（402）]")
        s0 = len(qq.sent)
        got, _, _ = await ask(G4, WANG, "【错】你出个错", at_bot=True)
        errs = [x[1] for x in qq.sent[s0:] if x[0] == G4 and FK.core_error_head(x[1])]
        check(errs, "正常的群：AstrBot 的报错照发（插件认得出这是报错，没拦）", qq.sent[s0:])
        s0 = len(qq.sent)
        await qq.say(G4, WANG, "【慢:xa】【错】再出个错", at_bot=True)
        check(await held("xa"), "（准备）老王 @ 它，模型慢回（等会儿报错）", HELD)
        n_owner, m0 = len(calls), mark()
        await qq.say(G4, OWNER, "闭嘴", at_bot=True)
        ok = await wait_for(lambda: f"{G(G4)} 群主「阿*」让它静音" in since(m0), 8)
        release("xa")
        await wait_for(lambda: any("刚才这句是让你在这个群静音" in c[1] for c in calls[n_owner:]), 12)
        await asyncio.sleep(3 * SLOW)
        texts = [x[1] for x in qq.sent[s0:] if x[0] == G4]
        own = [c[0] for c in calls[n_owner:] if "刚才这句是让你在这个群静音" in c[1]]
        check(ok and own and f"收到第{own[0]}句" in texts and not [t for t in texts if FK.core_error_head(t)]
              and f"{G(G4)} 在静音" in since(m0) and "模型刚生成的这条不发" in since(m0),
              "叫模型之后群主让它静音了：AstrBot 的报错那条也按发出时的状态拦下（群主那句照回）", (texts, since(m0)[-400:]))
        await ask(G4, OWNER, "/说了算 解除")

        # ═════════ J 问模型熔断 ═════════
        print("\n[J 问模型：连着失败 5 次熔断]")
        JUDGE_FAIL["on"] = True
        n0 = len(judge_calls)
        phrases = ["你是不是该闭嘴了？", "要不你先别说话？", "你咋还不闭嘴", "你为什么不安静", "你怎么不闭嘴"]
        for p in phrases:
            await ask(G4, OWNER, p, at_bot=True)
        check(len(judge_calls) == n0 + 5, f"群主说了 5 句拿不准的话 → 问了 5 次模型（都失败：402），状态都没改", len(judge_calls) - n0)
        ok = await wait_for(lambda: "问模型连续 5 次没问成 → 先停 10 分钟" in log_text(), 5)
        check(ok, "连续 5 次没问成 → 先停 10 分钟（日志说一次）", log_text()[-600:])
        got, req, _ = await ask(G4, OWNER, "你干嘛还不闭嘴", at_bot=True)
        check(len(judge_calls) == n0 + 5 and got, "第 6 句拿不准的：停着，不再问模型（照常回）", len(judge_calls) - n0)
        JUDGE_FAIL["on"] = False
        sp = await api_get("spend")
        row = next((x for x in sp.get("rows") or [] if x.get("key") == "llm"), {})
        check((row.get("today") or {}).get("fail", 0) >= 5 and "停到" in str(row.get("fail_text")) and not leaks(panel[-1]),
              "spend：失败次数记上了、写着停到几点（失败的不占名额）", row)
        doc = await api_get("doctor", {"refresh": "1"})
        it = next((x for x in doc.get("items") or [] if x.get("id") == "spend.judge"), {})
        check(it.get("status") == "warn" and "连续失败" in str(it.get("title")), "体检：「问模型连续失败，先停一会儿」（建议，黄）", it)

        # ═════════ 重启前：设一个常驻档，看重启以后还在 ═════════
        await ask(G4, OWNER, "/说了算 常驻 静音")
        sf = ROOT / "data" / "plugin_data" / PNAME / "state.json"

        def resident_saved():
            d = json.loads(sf.read_text(encoding="utf-8"))
            return any(isinstance(g, dict) and (g.get("base") or {}).get("mode") == "mute" for k, g in (d.get("groups") or {}).items()
                       if str(k).endswith(f":{G4}"))

        check(await wait_for(resident_saved, 5), "（准备）常驻档写进了 state.json（攒着写的那几秒等它写完）")

        # ═════════ V 重启 + 开流式 ═════════
        print("\n[V 重启（SIGINT）+ 打开流式输出；插件配置打开 mute_blocks_tasks]")
        stop_astrbot(proc)
        logf.close()
        edit_json(ROOT / "data" / "cmd_config.json", lambda c: c.setdefault("provider_settings", {}).update(streaming_response=True))
        edit_json(ROOT / "data" / "config" / f"{PNAME}_config.json", lambda c: c.update(mute_blocks_tasks=True))
        LOGS.append(ROOT / "astrbot_stdout2.log")
        proc, logf = start_astrbot(LOGS[1])
        qq = FakeQQ(sent=qq.sent, acts=qq.acts, mid=qq.mid + 100)
        await qq.connect()
        ok = await wait_for(lambda: "[群管说了算] v" in log_text(1), 30)
        check(ok, "（准备）重启以后插件又加载了")
        ok = await wait_for(lambda: "体检（平台加载完）：" in log_text(1), 45)
        lines, badb = boot_doctor_ok(log_text(1))
        check(ok and any("体检【建议】「流式输出」开着" in ln for ln in lines) and not badb,
              "开机日志只有问题行（【错误】/【警告】和一行汇总），报了「流式输出」开着", badb[:3] or lines[:4])
        check(any("体检【建议】问模型连续失败，先停一会儿" in ln for ln in lines), "问模型连续失败先停的记录落了盘：重启以后还停着（开机体检照样报）", lines[:4])
        got, _, _ = await ask(G1, OWNER, "/说了算 体检")
        r = got[-1][1] if got else ""
        check(got and "「流式输出」开着" in r and "体检（AstrBot" in r and not leaks(r), "群主 /说了算 体检：看得到流式那条警告，回复里没有测试号码", got)
        got, _, _ = await ask(G1, ORANGE, "/说了算 体检")
        check(got and "体检只给群主、群管理员和 AstrBot 管理员看" in got[-1][1], "群友 /说了算 体检：不给看", got)
        got, _, _ = await ask(G1, WANG, "流式开着你还能回吗", at_bot=True, timeout=12)
        check(got and any("收到第" in x[1] for x in got), "开了流式：@ 它照常回（假模型按 SSE 流式回）", got)
        got, _, _ = await ask(G4, WANG, "/说了算")
        check(got and "常驻「静音」中" in got[-1][1], "常驻档重启以后还在（存档在 data/plugin_data）", got)
        s0 = len(qq.sent)
        made, ran = await cron_run(G3, "mb")
        await asyncio.sleep(8 * SLOW)
        lt = log_text(1)
        check(made and not [x for x in qq.sent[s0:] if x[0] == G3] and "开着「静音时也拦定时 / 后台任务」" in lt,
              "打开 mute_blocks_tasks 以后：静音的群里定时任务拦下（假 QQ 什么都没收到）", (made, ran, lt[-600:]))
        check(not real_tracebacks(log_text(1)), "开着流式跑了这几条：没有 Traceback", real_tracebacks(log_text(1))[:1])

        # ═════════ 最后：存档、日志、隐私守护 ═════════
        print("\n[存档、日志、隐私守护]")
        st_file = {}
        try:
            st_file = json.loads(sf.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            pass
        check(st_file.get("schema") == 2 and all(re.fullmatch(r"[^|:]+:\d+\|\d+", k) for k in list(st_file.get("hush") or {}) + list(st_file.get("ignore") or {})),
              "state.json 带 schema 2；「群|QQ」那几样的键照旧", (st_file.get("schema"), list(st_file.get("ignore") or {})[:2]))
        bdir = sf.parent / "backups"
        baks = sorted(p.name for p in bdir.glob("state.bak-*.json")) if bdir.exists() else []
        check(any(b.startswith(f"state.bak-{d}") for b in baks for d in {bj_day(), bj_day(T0)}), "backups/ 里有当天的备份", baks)
        extra = sorted(set(plugin_data_names()) - set(PD_BEFORE) - {PNAME})
        check(PNAME in plugin_data_names() and not extra and not (ROOT / "data" / "plugin_data" / "fatfish_common").exists()
              and (sf.parent / "fishkit_mask_salt.txt").is_file(),
              "两次开机跑完：盐在本插件目录里；data/plugin_data 下除了本插件目录没多出别的（没建 fatfish_common）", (PD_BEFORE, plugin_data_names()))
        await state()
        await api_get("doctor")
        await api_get("spend")
        lines, badb = boot_doctor_ok(log_text(0))
        check(lines and not badb, "第一次开机的日志也只有问题行", badb[:3])
        whole = log_text()
        check("[群管说了算] 处理这条消息出错" not in whole and "出错（这条照常）" not in whole and "入口闸门出错" not in whole,
              "插件自己没报过错", [ln for ln in plugin_lines(whole) if "出错" in ln][:3])
        bad = real_tracebacks(whole)
        check(not bad, "整个过程（两次开机）日志里没有 Traceback（AstrBot 自带主动回复被拦时打的 GeneratorExit、X 段故意让模型 402 时"
              "AstrBot 自己记的那段不算）", bad[:1] or "")
        mine = plugin_lines(whole)
        said = [t for _w, t, _t in qq.sent]
        bad = [x for x in mine + panel + said if leaks(x)]
        check(len(mine) > 10 and not bad, f"隐私守护：本插件的 {len(mine)} 行日志、{len(panel)} 次面板接口的 JSON（state / doctor / spend）、"
              f"它在群里和私聊发的 {len(said)} 条字（指令、体检回复都在里面）里，测试用的号码、名字、群名一个都没有",
              [(leaks(x), x[:200]) for x in bad[:3]])
    finally:
        for t in HOLD.values():
            t.set()
        stop_astrbot(proc, signal.SIGTERM, 15)
        await runner.cleanup()
        logf.close()

    ok = sum(1 for c, _ in RES if c)
    bad = [m for c, m in RES if not c]
    print("\n" + "=" * 60)
    print(f"  结果：{ok} 项过了" + (f"，{len(bad)} 项没过" if bad else "，全过"))
    for m in bad:
        print("    -", m)
    print("=" * 60)
    if KEEP or bad:
        print("AstrBot 目录留着：", ROOT)
    else:
        shutil.rmtree(ROOT, ignore_errors=True)
    sys.exit(1 if bad else 0)


asyncio.run(main())
