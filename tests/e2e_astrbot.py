#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
端到端测试：真的 AstrBot（测过 4.29.4）+ 这个插件 + 假 QQ 端（假 NapCat 反向 WebSocket）+ 假模型（OpenAI 兼容）
几个群都开了 AstrBot 自带的「主动回复」（概率 1 = 没 @ 的每句都想接），看插件拦不拦得住：
  A 群主 @ 它「安静点，半小时」→ 模型回这一句（请求里带着：谁、让你安静、到几点）→ 之后没 @ 的不接、@ 的照回（请求里带着「这个群在安静」）；
    普通群友 @ 它「闭嘴」→ 不算（请求里写着他说的不算、状态没变）；/说了算 看得到；/说了算 体检 群主看得到（没有测试号码）、群友不给看；
    群主「可以说话了」→ 没 @ 的又接了
  B 群管理员不 @、叫它名字「小鱼 闭嘴十分钟」→ 认出来、叫醒模型回一句；静音中普通群友 @ 它不回、群管理员 @ 照回；
    普通群友 /说了算 解除 → 没权限；AstrBot 管理员（群里是普通群友）@ 它「恢复」→ 恢复
  B2 分高低（v0.1.0 复查）：群主让它安静 → 群管理员撤不掉（模型知道撤不掉）→ 群管理员往严了加「闭嘴」→ 他撤自己加的那层 → 回到群主的安静；
     静音中普通群友 @ 它「别理我」→ 不回（以前改状态的那句一律放行）
  C 群友 @ 它「别接我的话」→ 只对他：他没 @ 的不接、别人没 @ 的照接、他 @ 的照回（请求里写着这条他 @ 了你）→「可以理我了」撤掉
  D QQ 禁言通知：它被禁言 → @ 也不回、模型都不叫、指令回复也不发 → 解禁通知 → 马上恢复；
    全员禁言（它是普通群员）→ 群管理员 @ 也不回 → 普通群友说话了（全员禁言肯定解了）→ 恢复；
    通知没带时长 → 去查 QQ 的 shut_up_timestamp（不按 30 天算）；解禁通知漏了 → NapCat 重新连上时查一遍 → 恢复
  E 面板接口：读得到各个群的状态（打码：按「群#xxxx」认群、按 ref 点按钮）；能解除；doctor / spend 读得到（没有测试号码）；
    没登录 state / doctor / spend / action 都是 401/403；op=set 安静 30 分钟 → 没 @ 的不接；op=resident 设 / 撤常驻档；reveal 只认 ref
  G 规则拿不准时问模型（这个测试里打开了）：群主 @ 它「你怎么还不安静」→ 问了一次模型 → 安静；改不改还是按身份卡；
    没配决策模型 → 退到对话模型：spend 写着 judge 1 / 30，体检标黄「问的是这个群的对话模型」
  H 只重载本插件以后（WebUI 保存本插件配置就会这样）：群主不 @、叫名字「小鱼 可以说话了」照样恢复，请求里带着刚改了什么
    （入口排在 AstrBot 自带「主动回复」前面；以前重载以后它先跑、request_llm 被按安静拦掉，这句的恢复跑不到）
  F 私聊 /说了算：普通人只看到自己的，AstrBot 管理员看得到各个群；存档在 plugin_data（schema 2、hush 的键照旧「群|QQ」、backups/ 有当天的备份）；
    盐只在本插件目录（当它从 v0.2.0 升上来：fatfish_common 里那份老盐不读、不删、不改），data/plugin_data 下没多出别的；
    开机日志只有问题行；整个过程没有 Traceback（AstrBot 主动回复被拦时它自己打的 GeneratorExit 不算）；
    隐私守护：本插件的日志行、面板接口（state / doctor / spend / action）的 JSON、它在群里 / 私聊发的字（含体检回复）里，
    测试用的号码、名字、群名一个都没有（带原号的 reveal 那次除外）
  这一轮别的新东西（指令、自定义说法、唤醒词、常驻档、别理某人、贴表情、禁言字段、定时任务、发送时复查、工具直发、追加输入、
    报错识别、熔断、流式）在 tests/e2e_features.py
  打码（统一做法一.2）：日志、回复、面板里群写「群#xxxx」、人写「人#xxxx」、名字只留第一个字 —— 断言按插件同一份盐算出来的编号比，
  同时断言原号、原名一个都搜不到。给模型的段头读 core/notes.py 的 HEAD（不写死）
用法：python tests/e2e_astrbot.py [插件目录 默认上一层] [--alone] [--keep]
  需要装了 astrbot 的 Python（astrbot 命令在同一个 bin 里或 PATH 里）；aiohttp、pyjwt、websockets 装 astrbot 时都会带上
  只在临时文件夹里跑：模型是假的、QQ 端是假的，不连外网；端口随机（几个测试同时跑互不打架）；--alone：没有兄弟插件（本来就不装）
  等回复、等「什么都没发生」都乘 E2E_SLOW（默认 1；机器忙、CI 设 2）。按条数等、不按时间比（WSL 的钟会往回跳）
"""

import asyncio
import importlib
import importlib.util
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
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
ASTRBOT = str(BIN / "astrbot") if (BIN / "astrbot").exists() else "astrbot"
SELF = 99999
OWNER, ADMIN2, ORANGE, WANG, ASTR = 10001, 10002, 20002, 30003, 40004  # 号都是编的
G1, G2, G3, G4 = 7001, 7002, 7003, 7004  # G4 不开主动回复
SECRET = "e2e-secret-klmnopqrstabcdefklmnopqrst"
NAMES = ("阿木", "阿珍", "小橙", "老王", "大刘", "测试鱼")  # 群友和它自己的名字（都是编的）：隐私守护按这些搜（群名「群7001」按号码搜）
SLOW = max(1.0, float(os.environ.get("E2E_SLOW") or 1))  # 机器忙时（几个 e2e 一起跑、CI）等回复 / 等「什么都没发生」都乘它
RES = []


def _notes_head():
    """给模型的段头：读插件 core/notes.py 的 HEAD（不写死 —— 段头改过一次，写死的老段头让这条红过）"""
    sys.path.insert(0, str(PLUGIN_SRC.parent))
    try:
        return importlib.import_module(f"{PNAME}.core.notes").HEAD
    except Exception:  # noqa: BLE001  导不进来（目录名不是合法的包名之类）：从源码里抠
        text = (PLUGIN_SRC / "core" / "notes.py").read_text(encoding="utf-8")
        return re.search(r'^HEAD = "([^"]+)"', text, re.M).group(1)
    finally:
        sys.path.remove(str(PLUGIN_SRC.parent))


HEAD = _notes_head()


def _load_fishkit():
    """插件自带的 fishkit.py：拿它的 Masker 按同一份盐算「群#xxxx」「人#xxxx」。
    载入时不让它 import astrbot（fishkit 开头会懒加载 astrbot.api 的 logger；在测试进程里一 import astrbot，就会在当前目录建
    data/、写 cmd_config.json —— 统一做法五.1）：先把 astrbot 占成 None（import 直接失败，fishkit 退回不打日志），载完再拿掉"""
    block = [k for k in ("astrbot", "astrbot.api") if k not in sys.modules]
    for k in block:
        sys.modules[k] = None
    try:
        spec = importlib.util.spec_from_file_location("fishkit_e2e", PLUGIN_SRC / "fishkit.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        for k in block:
            sys.modules.pop(k, None)
    return mod


FK = _load_fishkit()
_MK = []


def masker():
    """插件起来以后在自己的数据目录（data/plugin_data/<插件名>/，v0.2.1 起只在这里）建的那份盐 → 同样的 Masker。
    只读盐文件、不建（建了就跟插件的对不上）；不看 fatfish_common（那是老版本的，插件不读）"""
    if not _MK:
        p = ROOT / "data" / "plugin_data" / PNAME / "fishkit_mask_salt.txt"
        if p.exists() and len(p.read_text(encoding="utf-8").strip()) >= 16:
            _MK.append(FK.Masker(p.read_text(encoding="utf-8").strip()))
    return _MK[0] if _MK else None


OLD_SALT = "oldsharedsaltfromvzerotwozero"  # 装过 v0.2.0 的人 plugin_data/fatfish_common 里留着的那份（测试里编的）
PD_BEFORE = []  # 插件起来之前 data/plugin_data 下有什么（跑完比一比：除了本插件目录不许多出别的）


def plugin_data_names():
    d = ROOT / "data" / "plugin_data"
    return sorted(x.name for x in d.iterdir()) if d.is_dir() else []


def G(gid):
    """群号 → 日志、回复、面板里写的「群#xxxx」"""
    m = masker()
    return m.gid(gid, remember=False) if m else "群#?"


def leaks(text):
    """这段字里出现了哪些测试用的原号码、原名字（号码前后不挨着别的数字才算，免得撞上时间戳里的一截）"""
    s = str(text or "")
    out = [str(x) for x in (OWNER, ADMIN2, ORANGE, WANG, ASTR, SELF, G1, G2, G3, G4) if re.search(rf"(?<!\d){x}(?!\d)", s)]
    out += [n for n in NAMES if n in s]
    return out


def check(cond, msg, why=""):
    RES.append((bool(cond), msg))
    print(("  [过]   " if cond else "  [没过] ") + msg + ("" if cond or not why else f"\n           {str(why)[:900]}"), flush=True)
    return bool(cond)


PLUGIN_LINE = re.compile(r"\[群管说了算\]|\[astrbot_plugin_fatfish_groupadmin[\].]")  # 本插件（含它自带的 fishkit）写的日志行


def plugin_lines(text):
    """本插件写的日志行（AstrBot 自己的行里本来就带着原号，比如「Prepare to send - 老王/30003」，不归本插件管）"""
    return [ln for ln in text.splitlines() if PLUGIN_LINE.search(ln)]


def boot_doctor_ok(text):
    """开机 / 平台加载完那两次体检：日志里只有问题行（【要处理】【建议】，提示不写）和一行汇总 → (行, 不合规的行)"""
    lines = [ln for ln in plugin_lines(text) if "体检【" in ln or "体检（开机）" in ln or "体检（平台加载完）" in ln]
    bad = [ln for ln in lines if not ("体检【要处理】" in ln or "体检【建议】" in ln or "体检（开机）：" in ln or "体检（平台加载完）：" in ln)]
    return lines, bad


def bj_day(ts=None):
    """北京时间的「年月日」（AstrBot 默认时区 Asia/Shanghai：备份文件名里的日期按它）"""
    return time.strftime("%Y%m%d", time.gmtime((time.time() if ts is None else ts) + 8 * 3600))


def real_tracebacks(text):
    """日志里的 Traceback，去掉 AstrBot 自带「主动回复」被别的插件拦下时它自己打的那段（它把 GeneratorExit 当出错记了一笔）"""
    out = []
    for chunk in text.split("Traceback (most recent call last):")[1:]:
        head = chunk[:1500]
        if "GeneratorExit" in head and "主动回复失败" in head:
            continue
        out.append(chunk[:1200])
    return out


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


LLM_PORT, WS_PORT, DASH_PORT = free_port(), free_port(), free_port()
ROOT = Path(tempfile.mkdtemp(prefix="astrbot-e2e-ga-"))
T0 = time.time()
calls = []  # 模型收到的每个请求的最后一条（转成字符串）
SHUT = {}  # 群 -> 它被禁言到几点（假 QQ 的 shut_up_timestamp；重新连上以后接着用）
ALL_SHUT = {}  # 群 -> 是不是在全员禁言
judge_calls = []  # 插件问模型「这句是不是让它安静」的那几次


# ───────────── 假模型 ─────────────
async def chat_completions(request):
    body = await request.json()
    msgs = body.get("messages") or []
    last = msgs[-1].get("content") if msgs else ""
    last = last if isinstance(last, str) else json.dumps(last, ensure_ascii=False)
    sysmsg = " ".join(m.get("content") if isinstance(m.get("content"), str) else "" for m in msgs if m.get("role") == "system")
    if "你在帮 QQ 群里的一个聊天机器人看一条消息" in sysmsg:
        judge_calls.append(last)
        text = json.dumps({"target": "me", "action": "quiet", "minutes": None, "confidence": 90})
        return web.json_response({
            "id": "j", "object": "chat.completion", "created": int(time.time()), "model": body.get("model", "fake"),
            "choices": [{"index": 0, "message": {"role": "assistant", "content": text}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
        })
    calls.append(last)
    return web.json_response(
        {
            "id": "x",
            "object": "chat.completion",
            "created": int(time.time()),
            "model": body.get("model", "fake"),
            "choices": [{"index": 0, "message": {"role": "assistant", "content": f"收到第{len(calls)}句"}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
        }
    )


async def models(request):
    return web.json_response({"object": "list", "data": [{"id": "fake-model", "object": "model"}]})


# ───────────── 假 QQ 端（NapCat 反向 WebSocket） ─────────────
class FakeQQ:
    def __init__(self):
        self.ws = None
        self.mid = 1000
        self.sent = []  # (群, 文字, 时间)
        self.store = {}
        self.names = {SELF: "测试鱼", OWNER: "阿木", ADMIN2: "阿珍", ORANGE: "小橙", WANG: "老王", ASTR: "大刘"}
        self.roles = {OWNER: "owner", ADMIN2: "admin"}  # 别的都是 member（它自己也是）
        self.new_sent = asyncio.Event()

    async def connect(self):
        for _ in range(120):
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
        await self.ws.send(json.dumps({"post_type": "meta_event", "meta_event_type": "lifecycle", "sub_type": "connect", "self_id": SELF, "time": int(time.time())}))

    async def loop(self):
        try:
            await self._loop()
        except websockets.exceptions.ConnectionClosed:
            pass  # AstrBot 关了

    async def _loop(self):
        async for raw in self.ws:
            try:
                d = json.loads(raw)
            except Exception:
                continue
            if "action" not in d:
                continue
            act, p, echo = d["action"], d.get("params") or {}, d.get("echo")
            data = {}
            if act in ("send_group_msg", "send_msg", "send_private_msg"):
                self.mid += 1
                msg = p.get("message")
                text = (
                    "".join((s.get("data") or {}).get("text", "") for s in msg if isinstance(s, dict) and s.get("type") == "text")
                    if isinstance(msg, list) else str(msg)
                )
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
                data = {"user_id": uid, "nickname": self.names.get(uid, str(uid)), "card": self.names.get(uid, ""), "role": self.roles.get(uid, "member"),
                        "shut_up_timestamp": int(SHUT.get(gid, 0)) if uid == SELF else 0}
            elif act == "get_group_info":
                gid = int(p.get("group_id") or 0)
                data = {"group_id": gid, "group_name": f"群{gid}", "group_all_shut": -1 if ALL_SHUT.get(gid) else 0}
            elif act == "get_group_list":
                data = [{"group_id": g, "group_name": f"群{g}", "group_all_shut": -1 if ALL_SHUT.get(g) else 0} for g in (G1, G2, G3, G4)]
            elif act == "get_stranger_info":
                uid = int(p.get("user_id") or 0)
                data = {"user_id": uid, "nickname": self.names.get(uid, str(uid))}
            elif act == "get_msg":
                data = self.store.get(int(p.get("message_id") or 0)) or {}
            elif act == "get_login_info":
                data = {"user_id": SELF, "nickname": self.names[SELF]}
            await self.ws.send(json.dumps({"status": "ok", "retcode": 0, "data": data, "echo": echo}))

    async def say(self, gid, uid, text, at_bot=False, quote=None):
        self.mid += 1
        segs = []
        if quote:
            segs.append({"type": "reply", "data": {"id": str(quote)}})
        if at_bot:
            segs.append({"type": "at", "data": {"qq": str(SELF)}})
            segs.append({"type": "text", "data": {"text": " " + text}})
        else:
            segs.append({"type": "text", "data": {"text": text}})
        ev = {
            "post_type": "message", "message_type": "group", "sub_type": "normal", "message_id": self.mid,
            "group_id": gid, "user_id": uid, "self_id": SELF, "time": int(time.time()), "message": segs,
            "raw_message": text, "font": 0,
            "sender": {"user_id": uid, "nickname": self.names.get(uid, str(uid)), "card": self.names.get(uid, ""), "role": self.roles.get(uid, "member")},
        }
        self.store[self.mid] = dict(ev)
        await self.ws.send(json.dumps(ev, ensure_ascii=False))
        return self.mid

    async def say_private(self, uid, text):
        self.mid += 1
        ev = {
            "post_type": "message", "message_type": "private", "sub_type": "friend", "message_id": self.mid,
            "user_id": uid, "self_id": SELF, "time": int(time.time()), "message": [{"type": "text", "data": {"text": text}}],
            "raw_message": text, "font": 0, "sender": {"user_id": uid, "nickname": self.names.get(uid, str(uid))},
        }
        await self.ws.send(json.dumps(ev, ensure_ascii=False))

    async def notice(self, **kw):
        ev = {"post_type": "notice", "self_id": SELF, "time": int(time.time())}
        ev.update(kw)
        await self.ws.send(json.dumps(ev, ensure_ascii=False))

    async def wait_reply(self, gid, start, timeout=8.0):
        """它从 sent[start:] 起在这个地方发的（按条数算、不按时间比：WSL 的钟会往回跳，按时间比会把上一句的回复算进下一句）；
        等 timeout × E2E_SLOW 秒"""
        end = time.monotonic() + timeout * SLOW
        while time.monotonic() < end:
            got = [s for s in self.sent[start:] if s[0] == gid]
            if got:
                return got
            self.new_sent.clear()
            try:
                await asyncio.wait_for(self.new_sent.wait(), max(0.05, end - time.monotonic()))
            except asyncio.TimeoutError:
                pass
        return []


def setup_root():
    env = dict(os.environ, ASTRBOT_ROOT=str(ROOT))
    subprocess.run([ASTRBOT, "init", "-y"], cwd=ROOT, env=env, check=True, capture_output=True)
    shutil.copytree(PLUGIN_SRC, ROOT / "data" / "plugins" / PNAME, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".git", "tests", ".ruff_cache"))
    code = f"from astrbot.core.config.astrbot_config import AstrBotConfig;AstrBotConfig(config_path=r'{ROOT / 'data' / 'cmd_config.json'}')"
    subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, check=True, capture_output=True)
    p = ROOT / "data" / "cmd_config.json"
    cfg = json.loads(p.read_text(encoding="utf-8-sig"))
    cfg["platform"] = [{"id": "napcat", "type": "aiocqhttp", "enable": True, "ws_reverse_host": "127.0.0.1", "ws_reverse_port": WS_PORT, "ws_reverse_token": ""}]
    cfg["provider"] = [{
        "id": "fake", "type": "openai_chat_completion", "provider_type": "chat_completion", "enable": True,
        "key": ["sk-fake"], "api_base": f"http://127.0.0.1:{LLM_PORT}/v1", "model": "fake-model", "timeout": 30, "modalities": ["text"],
    }]
    cfg.setdefault("provider_settings", {})["default_provider_id"] = "fake"
    cfg["admins_id"] = [str(ASTR)]
    # 主动回复（概率 1：没 @ 的每句都想接）：看插件拦不拦得住；G4 不开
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
    (cdir / f"{PNAME}_config.json").write_text(json.dumps({"names": ["小鱼"], "use_llm": True}, ensure_ascii=False), encoding="utf-8")
    # 当它是从 v0.2.0 升上来的：老版本的共用盐还在 plugin_data/fatfish_common（新版本不读、不删、不改）
    old = ROOT / "data" / "plugin_data" / "fatfish_common" / "fishkit_mask_salt.txt"
    old.parent.mkdir(parents=True, exist_ok=True)
    old.write_text(OLD_SALT, encoding="utf-8")
    PD_BEFORE[:] = plugin_data_names()


def log_text():
    return (ROOT / "astrbot_stdout.log").read_text(encoding="utf-8", errors="replace")


async def main():
    setup_root()
    app = web.Application()
    app.router.add_post("/v1/chat/completions", chat_completions)
    app.router.add_get("/v1/models", models)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", LLM_PORT).start()
    env = dict(os.environ, ASTRBOT_ROOT=str(ROOT), DASHBOARD_PORT=str(DASH_PORT), PYTHONUNBUFFERED="1")
    log = open(ROOT / "astrbot_stdout.log", "w", encoding="utf-8")
    proc = subprocess.Popen([ASTRBOT, "run"], cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT)
    qq = FakeQQ()

    async def ask(gid, uid, text, at_bot=False, timeout=8.0, quote=None):
        """说一句 → (这之后它在这个群发的, 这之后模型收到的请求)"""
        n0, s0 = len(calls), len(qq.sent)
        await qq.say(gid, uid, text, at_bot=at_bot, quote=quote)
        got = await qq.wait_reply(gid, s0, timeout)
        await asyncio.sleep(0.3 * SLOW)
        return got, calls[n0:]

    async def silent(gid, uid, text, at_bot=False, wait=4.0):
        """说一句、等一会儿（× E2E_SLOW）→ (它发了什么, 模型收到的请求)：应该什么都没有"""
        n0, s0 = len(calls), len(qq.sent)
        await qq.say(gid, uid, text, at_bot=at_bot)
        await asyncio.sleep(wait * SLOW)
        return [s for s in qq.sent[s0:] if s[0] == gid], calls[n0:]

    async def private(uid, text):
        """私聊说一句 → 它私聊回的"""
        s0 = len(qq.sent)
        await qq.say_private(uid, text)
        return await qq.wait_reply(("p", uid), s0)

    try:
        await qq.connect()
        await asyncio.sleep(4 * SLOW)
        text = log_text()
        check(PNAME in text and "Traceback" not in text and "[群管说了算] v" in text, "AstrBot 起来了、插件加载了、没有报错", text[-1500:])
        check(masker() is not None, "（准备）插件建好了打码用的盐（测试按同一份盐算「群#xxxx」）")

        # ═════════ A 群主让它安静 ═════════
        print("\n[A 群主 @ 它「安静点，半小时」]")
        got, _ = await ask(G1, WANG, "大家好", at_bot=True)
        check(got, "（准备）有人 @ 它：回了（这个群有了对话，主动回复才接得上）")
        await asyncio.sleep(1)
        got, _ = await ask(G1, WANG, "今天天气不错")
        check(got, "（对照）没 @ 的普通话：AstrBot 主动回复照常接")
        await asyncio.sleep(1)
        t_set = time.time()
        got, req = await ask(G1, OWNER, "安静点，半小时", at_bot=True)
        check(got, "群主 @ 它「安静点，半小时」：它回了这一句（怎么回由模型定）", got)
        r = req[-1] if req else ""
        check(HEAD in r and "群主「阿木」刚才这句是让你在这个群安静：到 " in r and "还有 30 分钟" in r,
              "给模型的状态：谁、让你安静、到几点（只写事实）", r[-500:])
        check("你可以说" not in r and "语气" not in r, "没给模型写台词", r[-300:])
        await asyncio.sleep(1)
        got, req = await silent(G1, WANG, "今天中午吃什么")
        check(not got and not req, "安静中：没 @ 的话主动回复不接（连模型都没叫）", (got, req[-1:]))
        got, req = await ask(G1, WANG, "你还在吗", at_bot=True)
        check(got, "安静中：@ 它的照回")
        check(req and "这个群现在是「安静」：群主「阿木」" in req[-1] and "只有 @ 你、引用你的话会交给你" in req[-1], "请求里带着「这个群在安静、到几点、只有 @ 和引用它的会交给它」", (req or [""])[-1][-500:])
        quoted = qq.mid - 1  # 它刚回的那条在假 QQ 里的编号（回复先发出去，再收到这句）
        bot_mid = max(k for k, v in qq.store.items() if v.get("user_id") == SELF)
        got, _ = await ask(G1, WANG, "那我引用你一下", quote=bot_mid)
        check(got, "安静中：引用它的话照回")
        got, req = await ask(G1, ORANGE, "闭嘴", at_bot=True)
        check(got and req and "「小橙」不算能管你的人" in req[-1] and "这个群的状态没变" in req[-1],
              "普通群友 @ 它「闭嘴」：照回，请求里写着他说的不算、状态没变", (req or [""])[-1][-400:])
        got, _ = await ask(G1, WANG, "/说了算")
        check(got and "现在：安静" in got[-1][1] and "群主「阿*」" in got[-1][1] and "还有" in got[-1][1] and not leaks(got[-1][1]),
              "/说了算：看得到现在安静、谁设的（名字打码）、还有多久（普通群友说的「闭嘴」没把它改成静音）", got)
        got, _ = await ask(G1, OWNER, "/说了算 体检")
        r = got[-1][1] if got else ""
        check(got and "体检（AstrBot" in r and "只读，没改任何设置" in r and not leaks(r),
              "群主 /说了算 体检：回了（只读：全局项和本群的），回复里没有测试用的号码、名字", got)
        got, _ = await ask(G1, WANG, "/说了算 体检")
        check(got and "体检只给群主、群管理员和 AstrBot 管理员看" in got[-1][1], "普通群友 /说了算 体检：不给看", got)
        got, req = await ask(G1, OWNER, "可以说话了", at_bot=True)
        check(got and req and "让你恢复正常说话" in req[-1], "群主「可以说话了」→ 恢复（请求里写着撤了）", (req or [""])[-1][-300:])
        await asyncio.sleep(1)
        got, _ = await ask(G1, WANG, "晚上吃火锅吧")
        check(got, "恢复以后：没 @ 的话主动回复又接了")
        check(f"{G(G1)} 群主「阿*」让它安静 → 到" in log_text() and "按「半小时」" in log_text(),
              "日志写清楚了：谁让它安静、到几点、按他说的多久（群写「群#xxxx」、名字打码）")

        # ═════════ B 叫名字的静音 ═════════
        print("\n[B 群管理员不 @、叫它名字「小鱼 闭嘴十分钟」]")
        got, req = await ask(G4, ADMIN2, "小鱼 闭嘴十分钟")
        check(got and req and "群管理员「阿珍」刚才这句是让你在这个群静音：到 " in req[-1] and "还有 10 分钟" in req[-1],
              "没 @、叫名字也认：叫醒模型回了这一句（G4 没开主动回复，回它的只能是插件叫醒的）", (got, (req or [""])[-1][-300:]))
        got, req = await silent(G4, WANG, "在吗在吗", at_bot=True)
        check(not got and not req, "静音中：普通群友 @ 它也不回（模型都不叫）", (got, req[-1:]))
        got, req = await ask(G4, ADMIN2, "你还在吗", at_bot=True)
        check(got and req and "这个群现在是「静音」" in req[-1], "静音中：群管理员 @ 它照回（请求里带着「静音」）", (req or [""])[-1][-300:])
        got, req = await silent(G4, WANG, "别理我", at_bot=True)
        check(not got and not req, "静音中普通群友 @ 它「别理我」：不回（改状态的那句只给群管放行，不然谁都能让它开口、还能来回刷）", (got, req[-1:]))
        got, _ = await ask(G4, WANG, "/说了算 解除")
        check(got and "只有" in got[-1][1] and "能解除" in got[-1][1], "普通群友 /说了算 解除：没权限", got)
        got, req = await ask(G4, ASTR, "恢复", at_bot=True)
        check(got and req and "AstrBot 管理员「大刘」刚才这句是让你恢复正常说话" in req[-1],
              "AstrBot 管理员（在群里是普通群友）@ 它「恢复」→ 恢复", (req or [""])[-1][-300:])
        got, _ = await ask(G4, WANG, "现在能说话了吗", at_bot=True)
        check(got, "恢复以后普通群友 @ 它照回")
        got, _ = await ask(G4, OWNER, "安静", at_bot=True)
        got, _ = await ask(G4, OWNER, "/说了算 解除")
        check(got and "恢复正常了" in got[-1][1], "群主 /说了算 解除：马上恢复", got)

        # ═════════ B2 分高低 ═════════
        print("\n[B2 分高低：群主设的，群管理员撤不掉；往严了加得了]")
        await ask(G4, OWNER, "安静一小时", at_bot=True)
        got, req = await ask(G4, ADMIN2, "可以说话了", at_bot=True)
        check(got and req and "群主「阿木」设的「安静」" in req[-1] and "群管理员撤不掉，状态没变" in req[-1],
              "群管理员「可以说话了」→ 撤不掉群主设的（它照回，请求里写着撤不掉、状态没变）", (req or [""])[-1][-400:])
        got, _ = await ask(G4, ADMIN2, "/说了算 解除")
        check(got and "撤不掉" in got[-1][1], "群管理员 /说了算 解除 → 也撤不掉", got)
        got, req = await ask(G4, ADMIN2, "闭嘴", at_bot=True)
        check(got and req and "让你在这个群静音" in req[-1] and "到点以后回到群主「阿木」设的「安静」" in req[-1],
              "群管理员「闭嘴」→ 往严了加得了：静音（请求里写着到点回到群主的安静）", (req or [""])[-1][-400:])
        got, req = await silent(G4, WANG, "在吗", at_bot=True)
        check(not got and not req, "静音中普通群友 @ 它不回")
        got, req = await ask(G4, ADMIN2, "可以说话了", at_bot=True)
        check(got and req and "撤了上面那层「静音」" in req[-1] and "回到群主「阿木」设的「安静」" in req[-1],
              "群管理员撤自己加的那层 → 回到群主的安静", (req or [""])[-1][-400:])
        got, _ = await ask(G4, WANG, "现在呢", at_bot=True)
        check(got, "回到安静：普通群友 @ 它照回")
        got, req = await ask(G4, OWNER, "可以说话了", at_bot=True)
        check(got and req and "让你恢复正常说话：这个群的「安静」撤了" in req[-1], "群主自己撤 → 恢复正常", (req or [""])[-1][-300:])

        # ═════════ C 别接我的话 ═════════
        print("\n[C 群友「别接我的话」]")
        await ask(G3, WANG, "嗨", at_bot=True)
        await asyncio.sleep(1)
        got, req = await ask(G3, ORANGE, "别接我的话", at_bot=True)
        check(got and req and "「小橙」刚才这句是让你别主动接他的话" in req[-1] and "他 @ 你、引用你的话不受影响" in req[-1],
              "小橙 @ 它「别接我的话」：它回了这一句，请求里写着到几点、@ 照回", (req or [""])[-1][-400:])
        await asyncio.sleep(1)
        got, req = await silent(G3, ORANGE, "我自己说说而已")
        check(not got and not req, "小橙没 @ 的话：不接（主动回复被拦）", (got, req[-1:]))
        got, _ = await ask(G3, WANG, "我也随便说说")
        check(got, "老王没 @ 的话：照接（只对小橙）")
        got, req = await ask(G3, ORANGE, "问你个事", at_bot=True)
        check(got and req and "这条他 @ 了你或者引用了你的话" in req[-1] and "照回" not in req[-1], "小橙 @ 它：照回（请求里只写事实：这条他 @ 了你）", (req or [""])[-1][-400:])
        got, req = await ask(G3, ORANGE, "可以理我了", at_bot=True)
        check(got and req and "让你又可以接他的话" in req[-1], "小橙「可以理我了」→ 撤掉", (req or [""])[-1][-300:])
        await asyncio.sleep(1)
        got, _ = await ask(G3, ORANGE, "那我继续说")
        check(got, "撤掉以后小橙没 @ 的话又接了")

        # ═════════ D QQ 禁言 ═════════
        print("\n[D QQ 禁言通知]")
        await ask(G2, WANG, "你好", at_bot=True)
        await qq.notice(notice_type="group_ban", sub_type="ban", group_id=G2, user_id=SELF, operator_id=OWNER, duration=600)
        await asyncio.sleep(1.5 * SLOW)
        got, req = await silent(G2, WANG, "在吗", at_bot=True)
        check(not got and not req, "它被禁言了：@ 它也不回、模型都不叫", (got, req[-1:]))
        got, req = await silent(G2, WANG, "/说了算", wait=3)
        check(not got, "被禁言时指令回复也不发", got)
        check(f"{G(G2)} 它被禁言了 10 分钟" in log_text(), "日志写了：被禁言 10 分钟、到几点之前什么都不发（群写「群#xxxx」）")
        await qq.notice(notice_type="group_ban", sub_type="lift_ban", group_id=G2, user_id=SELF, operator_id=OWNER, duration=0)
        await asyncio.sleep(1.5 * SLOW)
        got, req = await ask(G2, WANG, "现在呢", at_bot=True)
        check(got and req and "你在这个群被禁言了" in req[-1], "解禁通知一来马上恢复（请求里写着刚被禁言过）", (got, (req or [""])[-1][-300:]))
        await qq.notice(notice_type="group_ban", sub_type="ban", group_id=G2, user_id=0, operator_id=OWNER, duration=0)
        await asyncio.sleep(1.5 * SLOW)
        got, req = await silent(G2, ADMIN2, "全员禁言了你还在吗", at_bot=True)
        check(not got and not req, "全员禁言（它是普通群员）：群管理员 @ 它也不回", (got, req[-1:]))
        await qq.notice(notice_type="group_ban", sub_type="lift_ban", group_id=G2, user_id=0, operator_id=OWNER, duration=0)
        await asyncio.sleep(1.5 * SLOW)
        got, _ = await ask(G2, ADMIN2, "解了吗", at_bot=True)
        check(got, "全员禁言解除通知 → 恢复")
        await qq.notice(notice_type="group_ban", sub_type="ban", group_id=G2, user_id=0, operator_id=OWNER, duration=0)
        await asyncio.sleep(1.5 * SLOW)
        got, _ = await ask(G2, WANG, "我能说话了诶", at_bot=True)
        check(got, "全员禁言、解除通知漏了：普通群友能说话了（全员禁言肯定解了）→ 自己恢复")
        SHUT[G2] = int(time.time()) + 300
        await qq.notice(notice_type="group_ban", sub_type="ban", group_id=G2, user_id=SELF, operator_id=OWNER, duration=0)
        await asyncio.sleep(2 * SLOW)
        got, req = await silent(G2, WANG, "禁言了吗", at_bot=True, wait=3)
        check(not got and not req and "查到它被禁言到" in log_text(), "禁言通知没带时长 → 去查 QQ（查到 5 分钟）→ 不回（不再按 30 天算）", log_text()[-600:])
        SHUT[G2] = 0  # QQ 那边解了，但解禁通知漏了
        await qq.ws.close()
        await asyncio.sleep(2 * SLOW)
        mid0 = qq.mid
        sent0 = list(qq.sent)  # 换了一个假 QQ：它发过的照样留着（隐私守护要看）
        qq = FakeQQ()
        qq.mid = mid0 + 100
        qq.sent = sent0
        await qq.connect()
        await asyncio.sleep(10 * SLOW)
        got, _ = await ask(G2, WANG, "现在能说了吧", at_bot=True)
        check(got and "查到它的禁言已经解了" in log_text(), "解禁通知漏了：NapCat 重新连上时查了一遍 → 恢复", log_text()[-600:])

        # ═════════ E 面板接口 ═════════
        print("\n[E 面板接口]")
        await ask(G1, OWNER, "安静一小时", at_bot=True)
        token = jwt.encode({"username": "astrbot", "exp": int(time.time()) + 3600}, SECRET, algorithm="HS256")
        hdr = {"Authorization": f"Bearer {token}"}
        base = f"http://127.0.0.1:{DASH_PORT}/api/v1/plugins/extensions/{PNAME}"
        panel = []  # 面板接口回的 JSON（没带 full=1 的）：隐私守护要看
        async with aiohttp.ClientSession() as s:
            async with s.get(f"{base}/state", headers=hdr) as r:
                d = await r.json(content_type=None)
            panel.append(json.dumps(d, ensure_ascii=False))
            st = (d or {}).get("data") or {}
            g1 = next((g for g in st.get("groups", []) if g.get("show") == G(G1)), {})
            check(r.status == 200 and g1.get("mode") == "quiet" and g1.get("by") == "群主「阿*」" and g1.get("ref", "").startswith("k:")
                  and not leaks(panel[-1]), "GET state：按「群#xxxx」认得出 7001 在安静、谁设的（打码；带着按钮用的 ref，没有原号原名）",
                  str(d)[:400])
            async with s.post(f"{base}/action", headers=hdr, json={"op": "clear", "ref": g1.get("ref", "")}) as r:
                d = await r.json(content_type=None)
            panel.append(json.dumps(d, ensure_ascii=False))
            g1b = next((g for g in ((d or {}).get("data") or {}).get("groups", []) if g.get("show") == G(G1)), {})
            check(r.status == 200 and (d or {}).get("status") == "ok" and not g1b.get("mode"), "POST action（按 ref）：面板里解除", str(d)[:300])
            async with s.get(f"{base}/state") as r:
                check(r.status in (401, 403), f"没登录读不到（{r.status}）")
            async with s.get(f"http://127.0.0.1:{DASH_PORT}/api/v1/plugins/{PNAME}/views/panel", headers=hdr) as r:
                entry = await r.json(content_type=None)
                raw = json.dumps(entry, ensure_ascii=False)
            check(r.status == 200 and "/_t/" in raw, "面板页 panel 认出来了（插件页面里能打开）", raw[:300])
            # 共用的面板外壳是 index.html 旁边的 fishkit_panel.js（相对路径）：从 AstrBot 发页面的那个带 token 的地址拿，两个文件都要拿得到
            m = re.search(r'(/api/v1/plugins/[^"\s]+?/views/panel/_t/[^"\s/]+/)', raw)
            page_url = f"http://127.0.0.1:{DASH_PORT}{m.group(1)}" if m else ""
            html = js = ""
            st_html = st_js = 0
            ctype = ""
            if page_url:
                async with s.get(page_url) as r:
                    st_html, html = r.status, await r.text()
                async with s.get(page_url + "fishkit_panel.js") as r:
                    st_js, js, ctype = r.status, await r.text(), r.headers.get("Content-Type", "")
            local = (PLUGIN_SRC / "views" / "panel" / "fishkit_panel.js").read_text(encoding="utf-8")
            check(st_html == 200 and '<script src="fishkit_panel.js"></script>' in html and "FishPanel.mount(" in html
                  and "bridge-sdk.js" in html,
                  "从 AstrBot 的面板地址拿 index.html：200，引着同目录的 fishkit_panel.js、调 FishPanel.mount，AstrBot 插上了桥",
                  (st_html, page_url[-60:], html[:200]))
            check(st_js == 200 and js == local and "javascript" in ctype,
                  "同一个带 token 的地址拿 fishkit_panel.js（相对路径）：200、内容跟插件里的一模一样、按脚本发", (st_js, ctype, len(js), len(local)))
        await asyncio.sleep(1)
        got, _ = await ask(G1, WANG, "面板解除了吧")
        check(got, "面板解除以后没 @ 的话又接了")
        ref1 = g1.get("ref", "")
        async with aiohttp.ClientSession() as s:
            async with s.get(f"{base}/doctor", headers=hdr) as r:
                d, code = await r.json(content_type=None), r.status
            panel.append(json.dumps(d, ensure_ascii=False))
            items = ((d or {}).get("data") or {}).get("items") or []
            check(code == 200 and items and ((d or {}).get("data") or {}).get("summary") and not leaks(panel[-1]),
                  f"GET doctor：体检 {len(items)} 项（三.2 的结构）读得到，里面没有测试号码、名字、群名", str(d)[:300])
            async with s.get(f"{base}/spend", headers=hdr) as r:
                d, code = await r.json(content_type=None), r.status
            panel.append(json.dumps(d, ensure_ascii=False))
            sp = (d or {}).get("data") or {}
            check(code == 200 and sp.get("rows") and "today_calls" in sp and not leaks(panel[-1]),
                  "GET spend：花费页读得到（拿不准时问模型那一路），里面没有测试号码", str(d)[:300])
            no_auth = []
            for path, body in (("doctor", None), ("spend", None), ("action", {"op": "clear", "ref": ref1})):
                req_ = s.get(f"{base}/{path}") if body is None else s.post(f"{base}/{path}", json=body)
                async with req_ as r:
                    no_auth.append((path, r.status))
            check(all(c in (401, 403) for _p, c in no_auth), "没登录：doctor / spend / action 也都是 401 / 403", no_auth)
            async with s.post(f"{base}/action", headers=hdr, json={"op": "set", "ref": ref1, "mode": "quiet", "minutes": 30}) as r:
                d, code = await r.json(content_type=None), r.status
            panel.append(json.dumps(d, ensure_ascii=False))
            g1c = next((g for g in ((d or {}).get("data") or {}).get("groups", []) if g.get("show") == G(G1)), {})
            check(code == 200 and (d or {}).get("status") == "ok" and g1c.get("mode") == "quiet"
                  and 1500 <= int(g1c.get("left") or 0) <= 1800 and g1c.get("by") == "AstrBot 管理员「面板」",
                  "POST action op=set（安静 30 分钟，按 ref）：设上了，到点 30 分钟后，谁设的写「面板」", str(d)[:400])
        await asyncio.sleep(1)
        got, req = await silent(G1, WANG, "面板设了安静吧")
        check(not got and not req, "面板设的安静：没 @ 的话主动回复不接（连模型都没叫）", (got, req[-1:]))
        async with aiohttp.ClientSession() as s:
            async with s.post(f"{base}/action", headers=hdr, json={"op": "clear", "ref": ref1}) as r:
                d = await r.json(content_type=None)
            panel.append(json.dumps(d, ensure_ascii=False))
            async with s.post(f"{base}/action", headers=hdr, json={"op": "resident", "ref": ref1, "mode": "quiet"}) as r:
                d, code = await r.json(content_type=None), r.status
            panel.append(json.dumps(d, ensure_ascii=False))
            g1d = next((g for g in ((d or {}).get("data") or {}).get("groups", []) if g.get("show") == G(G1)), {})
            check(code == 200 and g1d.get("mode") == "quiet" and g1d.get("resident_only") and (g1d.get("resident") or {}).get("mode") == "quiet",
                  "POST action op=resident（quiet）：设了常驻「安静」（不会自己到点）", str(d)[:400])
        got, _ = await ask(G1, WANG, "/说了算")
        check(got and "常驻「安静」中" in got[-1][1] and not leaks(got[-1][1]), "/说了算 头一行写着常驻（面板设的）", got)
        async with aiohttp.ClientSession() as s:
            async with s.post(f"{base}/action", headers=hdr, json={"op": "resident", "ref": ref1, "mode": "off"}) as r:
                d = await r.json(content_type=None)
            panel.append(json.dumps(d, ensure_ascii=False))
            g1e = next((g for g in ((d or {}).get("data") or {}).get("groups", []) if g.get("show") == G(G1)), {})
            check((d or {}).get("status") == "ok" and not g1e.get("mode") and not g1e.get("resident"), "POST action op=resident（off）：撤了常驻档", str(d)[:300])
            # reveal：只认这次运行发出去过的 ref（这一次的返回带原号，跟 full=1 一样不进隐私守护）
            async with s.post(f"{base}/action", headers=hdr, json={"op": "reveal", "refs": [ref1]}) as r:
                ok_ids = (((await r.json(content_type=None)) or {}).get("data") or {}).get("ids") or {}
            async with s.post(f"{base}/action", headers=hdr, json={"op": "reveal", "refs": [f"napcat:{G1}", str(G1), "k:abcdefghijkl"]}) as r:
                d = await r.json(content_type=None)
            panel.append(json.dumps(d, ensure_ascii=False))
            check(ok_ids.get(ref1) == f"napcat:{G1}" and not ((d or {}).get("data") or {}).get("ids"),
                  "POST action op=reveal：ref 认得回原来的群；原号、编的 ref 一个都不认", (ok_ids == {ref1: f"napcat:{G1}"}, d))

        # ═════════ E2 统一做法十一：面板改配置不重载、「这一阵」所有群安静 ═════════
        print("\n[E2 面板改配置（set_conf：save_config，不重载插件）、「这一阵」所有群安静（真生效、撤销、重载后还在）]")
        cfg_file = ROOT / "data" / "config" / f"{PNAME}_config.json"
        n_boot = log_text().count("[群管说了算] v")
        async with aiohttp.ClientSession() as s:
            async with s.get(f"{base}/state", headers=hdr, params={"open": "1"}) as r:  # 打开面板：取一次群列表（内存里的缓存，重载就没了）
                st0 = ((await r.json(content_type=None)) or {}).get("data") or {}
            async with s.post(f"{base}/action", headers=hdr, json={"op": "set_conf", "key": "judge_daily_max", "value": 77}) as r:
                d = await r.json(content_type=None)
            panel.append(json.dumps(d, ensure_ascii=False))
            dd = (d or {}).get("data") or {}
            check((d or {}).get("status") == "ok" and str(dd.get("msg", "")).startswith("改好了：「拿不准时问模型：每天最多几次」100 → 77")
                  and dd.get("undo") == {"op": "set_conf", "key": "judge_daily_max", "value": 100},
                  "POST action op=set_conf：改好了（回执写原来是多少、带撤销）", str(d)[:300])
            await asyncio.sleep(1.5 * SLOW)
            try:
                on_disk = json.loads(cfg_file.read_text(encoding="utf-8-sig"))
            except Exception as e:  # noqa: BLE001
                on_disk = {"err": repr(e)}
            check(on_disk.get("judge_daily_max") == 77, "配置文件 data/config/<插件名>_config.json 里是新值（AstrBot 自己的 save_config 写的）",
                  {k: on_disk.get(k) for k in ("judge_daily_max", "err")})
            async with s.get(f"http://127.0.0.1:{DASH_PORT}/api/v1/plugins/config", headers=hdr, params={"plugin_id": PNAME}) as r:
                wd, wcode = await r.json(content_type=None), r.status
            wcfg = ((wd or {}).get("data") or {}).get("config") or {}
            check(wcode == 200 and wcfg.get("judge_daily_max") == 77,
                  "WebUI 读本插件配置的接口（配置弹窗打开时读的就是它）拿到的也是新值", (wcode, str(wd)[:300]))
            async with s.get(f"{base}/state", headers=hdr) as r:
                st1 = ((await r.json(content_type=None)) or {}).get("data") or {}
            check(log_text().count("[群管说了算] v") == n_boot
                  and (st1.get("known") or {}).get("at") == (st0.get("known") or {}).get("at") and (st0.get("known") or {}).get("at"),
                  "插件没重载：开机那一行没再出现，内存里的群列表缓存还是同一份（同一个实例）",
                  (log_text().count("[群管说了算] v"), n_boot, (st0.get("known") or {}).get("at"), (st1.get("known") or {}).get("at")))
            check("面板里改了配置「拿不准时问模型：每天最多几次」：100 → 77" in log_text(), "审计：日志里记了改了什么、原来是什么")
            async with s.post(f"{base}/action", headers=hdr, json=dd.get("undo") or {}) as r:
                d = await r.json(content_type=None)
            panel.append(json.dumps(d, ensure_ascii=False))
            await asyncio.sleep(1.5 * SLOW)
            on_disk = json.loads(cfg_file.read_text(encoding="utf-8-sig"))
            check((d or {}).get("status") == "ok" and on_disk.get("judge_daily_max") == 100, "撤销：改回 100（后面「问模型」那段按默认上限算）", on_disk.get("judge_daily_max"))

            async with s.post(f"{base}/action", headers=hdr, json={"op": "hold", "kind": "quiet", "scope": "*", "hours": 1}) as r:
                d = await r.json(content_type=None)
            panel.append(json.dumps(d, ensure_ascii=False))
            dd = (d or {}).get("data") or {}
            rows = (dd.get("holds") or {}).get("rows") or []
            check((d or {}).get("status") == "ok" and str(dd.get("msg", "")).startswith("好了：所有群安静，到 ") and rows and rows[0].get("where") == "所有群"
                  and (dd.get("all") or {}).get("mode") == "quiet" and not leaks(panel[-1]),
                  "POST action op=hold（所有群安静 1 小时）：设上了，「现在临时生效的」列出来", str(dd.get("msg"))[:200])
        await asyncio.sleep(1)
        got, req = await silent(G1, WANG, "所有群都安静了吗")
        check(not got and not req, "所有群安静：7001（自己没设）没 @ 的话主动回复不接（连模型都没叫）", (got, req[-1:]))
        got, req = await ask(G1, WANG, "那 @ 你呢", at_bot=True)
        check(got and req and "这个群现在是「安静」" in req[-1], "所有群安静：@ 它照回（请求里写着现在是安静）", (got, (req or [""])[-1][-300:]))
        got, _ = await ask(G1, WANG, "/说了算")
        check(got and "现在：安静" in got[-1][1] and "面板（所有群）" in got[-1][1] and "临时 1 条：所有群安静" in got[-1][1] and not leaks(got[-1][1]),
              "/说了算：现在是安静（面板（所有群）设的），第一行下面写着「临时 1 条」", got)
        got, req = await ask(G1, OWNER, "可以说话了", at_bot=True)
        check(got and req and "撤不掉" in req[-1], "群主「可以说话了」撤不掉所有群那层（面板按 AstrBot 管理员算；模型那一轮知道没撤成）", (req or [""])[-1][-300:])
        n_boot = log_text().count("[群管说了算] v")
        async with aiohttp.ClientSession() as s:
            async with s.post(f"http://127.0.0.1:{DASH_PORT}/api/v1/plugins/{PNAME}/reload", headers=hdr) as r:
                await r.text()
            end = time.monotonic() + 20 * SLOW
            while time.monotonic() < end and log_text().count("[群管说了算] v") <= n_boot:
                await asyncio.sleep(0.3)
            await asyncio.sleep(2 * SLOW)
            async with s.get(f"{base}/state", headers=hdr) as r:
                d = await r.json(content_type=None)
            panel.append(json.dumps(d, ensure_ascii=False))
            dd = (d or {}).get("data") or {}
            check(log_text().count("[群管说了算] v") > n_boot and (dd.get("all") or {}).get("mode") == "quiet"
                  and ((dd.get("holds") or {}).get("n") or 0) >= 1,
                  "重载插件（跟配置弹窗点保存一样，新的实例读存档）以后：所有群那层还在", str(dd.get("all"))[:200])
        await asyncio.sleep(1)
        got, req = await silent(G1, WANG, "重载以后还安静吗")
        check(not got and not req, "重载以后：没 @ 的话照样不接", (got, req[-1:]))
        async with aiohttp.ClientSession() as s:
            async with s.post(f"{base}/action", headers=hdr, json={"op": "unhold", "id": "quiet|*"}) as r:
                d = await r.json(content_type=None)
            panel.append(json.dumps(d, ensure_ascii=False))
            dd = (d or {}).get("data") or {}
            check((d or {}).get("status") == "ok" and str(dd.get("msg", "")).startswith("撤销了：所有群安静") and not dd.get("all"),
                  "POST action op=unhold：撤销了", str(dd.get("msg"))[:200])
        await asyncio.sleep(1)
        got, _ = await ask(G1, WANG, "撤销以后呢")
        check(got, "撤销以后：没 @ 的话主动回复又接了")
        check("所有群：面板设了「安静」" in log_text() and "所有群：面板撤销了「安静」" in log_text(), "设、撤都记了一行打码的日志（只有「所有群」）")

        # ═════════ G 规则拿不准时问模型 ═════════
        print("\n[G 规则拿不准时问模型（这个测试里打开了；默认关）]")
        n0 = len(judge_calls)
        got, req = await ask(G4, OWNER, "你怎么还不安静", at_bot=True)
        check(len(judge_calls) == n0 + 1 and "说话的人：阿木（群主）" in judge_calls[-1] and "@ 了这个机器人" in judge_calls[-1],
              "群主「你怎么还不安静」规则拿不准 → 问了一次模型（给它看：谁、什么身份、@ 了它、原话）", judge_calls[n0:])
        check(got and req and "群主「阿木」刚才这句是让你在这个群安静" in req[-1], "模型说是让它安静 → 安静；它回了这一句", (req or [""])[-1][-300:])
        check("规则拿不准" in log_text() and "问了模型" in log_text(), "日志写着规则拿不准、问了模型")
        n0 = len(judge_calls)
        got, req = await ask(G4, WANG, "你怎么还不安静", at_bot=True)
        check(len(judge_calls) == n0 and got, "普通群友说同一句：不问模型（他说了也改不了，不花这个钱），照常回", judge_calls[n0:])
        got, _ = await ask(G4, WANG, "/说了算")
        check(got and "现在：安静（群主「阿*」" in got[-1][1] and not leaks(got[-1][1]), "状态还是群主设的安静（普通群友那句没改它）", got)
        await ask(G4, OWNER, "/说了算 解除")
        async with aiohttp.ClientSession() as s:
            async with s.get(f"{base}/spend", headers=hdr) as r:
                d = await r.json(content_type=None)
            panel.append(json.dumps(d, ensure_ascii=False))
            sp = (d or {}).get("data") or {}
            row = next((x for x in sp.get("rows") or [] if x.get("key") == "llm"), {})
            check(sp.get("today_calls") == len(judge_calls) >= 1 and (row.get("today") or {}).get("calls") == len(judge_calls)
                  and row.get("cap") == 30 and row.get("today_text") == f"{len(judge_calls)} / 30",
                  f"spend：judge 今天 {len(judge_calls)} 次 / 上限 30（没配决策模型 → 退到对话模型，这一路上限按 30 算）", str(sp)[:500])
            async with s.get(f"{base}/doctor", headers=hdr, params={"refresh": "1"}) as r:
                d = await r.json(content_type=None)
            panel.append(json.dumps(d, ensure_ascii=False))
            it = next((x for x in ((d or {}).get("data") or {}).get("items") or [] if x.get("id") == "model.judge"), {})
            check(it.get("status") == "info" and "对话模型" in str(it.get("title")), "体检提示（十.1：没另选便宜模型不亮状态条）：拿不准时问的是这个群的对话模型", it)

        # ═════════ H 只重载本插件以后：叫名字恢复照样认 ═════════
        print("\n[H 只重载本插件以后（WebUI 保存本插件配置就会这样）：群主不 @、叫名字说「小鱼 可以说话了」照样恢复]")
        n_boot = log_text().count("[群管说了算] v")
        async with aiohttp.ClientSession() as s:
            async with s.post(f"http://127.0.0.1:{DASH_PORT}/api/v1/plugins/{PNAME}/reload", headers=hdr) as r:
                body = await r.text()
        end = time.monotonic() + 20 * SLOW
        while time.monotonic() < end and log_text().count("[群管说了算] v") <= n_boot:
            await asyncio.sleep(0.3)
        check(r.status == 200 and '"ok"' in body and log_text().count("[群管说了算] v") > n_boot,
              "（准备）用 AstrBot 面板的接口重载本插件（跟在 WebUI 保存本插件配置一样：handler 摘掉再追加到最后）", body[:300])
        await asyncio.sleep(2 * SLOW)
        got, req = await ask(G1, OWNER, "安静点", at_bot=True)
        check(got and req and "群主「阿木」刚才这句是让你在这个群安静" in req[-1], "重载以后：群主 @ 它「安静点」→ 安静", (req or [""])[-1][-300:])
        await asyncio.sleep(1)
        got, req = await silent(G1, WANG, "随便聊聊天")
        check(not got and not req, "安静中没 @ 的：AstrBot 自带的主动回复还是不接（连模型都没叫）", (got, req[-1:]))
        got, req = await ask(G1, OWNER, "小鱼 可以说话了")
        check(got and req and "群主「阿木」刚才这句是让你恢复正常说话：这个群的「安静」撤了。" in req[-1],
              "群主不 @、只叫名字「小鱼 可以说话了」→ 恢复了，模型那一轮带着刚改了什么（入口排在自带主动回复前面：重载以后也是）",
              (got, (req or [""])[-1][-400:]))
        got, _ = await ask(G1, WANG, "/说了算")
        check(got and "现在：正常" in got[-1][1], "状态真恢复了", got)

        # ═════════ F 存档、日志 ═════════
        print("\n[F 存档、日志]")
        await ask(G3, ORANGE, "别理我", at_bot=True)
        got = await private(WANG, "/说了算")
        r = got[-1][1] if got else ""
        check(got and G(G3) not in r and "小*" not in r and "有状态的群" not in r and G(G4) in r and not leaks(r),
              "普通人私聊 /说了算：看不到别的群（编号也没有）、别人说过别接他的话；只看到他自己（静音时在 7004 说的「别理我」记下了、没回）"
              "——群写「群#xxxx」", got)
        got = await private(ORANGE, "/说了算")
        r = got[-1][1] if got else ""
        check(got and G(G3) in r and not leaks(r), "小橙私聊 /说了算：看得到他自己在 7003 说过别接他的话（群写「群#xxxx」）", got)
        got = await private(ASTR, "/说了算")
        r = got[-1][1] if got else ""
        check(got and G(G3) in r and "有状态的群" in r and not leaks(r), "AstrBot 管理员私聊 /说了算：看得到各个群（打码）", got)
        # 存档攒着写：改了状态一般马上写，紧跟着的改动攒够 SAVE_GAP（3 秒）合成一次 —— 等它写完再读（不靠 terminate：SIGTERM 不调它）；
        # 最多等 SAVE_GAP + 2 秒（× E2E_SLOW）
        sf = ROOT / "data" / "plugin_data" / PNAME / "state.json"
        st, end = {}, time.monotonic() + 5 * SLOW
        while time.monotonic() < end:
            try:
                st = json.loads(sf.read_text(encoding="utf-8")) if sf.exists() else {}
            except ValueError:  # 正好读到一半（原子替换前后）
                st = {}
            if any(k.endswith(f"|{ORANGE}") for k in (st.get("hush") or {})):
                break
            await asyncio.sleep(0.5)
        check(any(k.endswith(f"|{ORANGE}") for k in (st.get("hush") or {})), "状态存在 data/plugin_data 里（重启还在；攒着写的那几秒等它写完）", list(st))
        hk = list(st.get("hush") or {})
        check(st.get("schema") == 2 and hk and all(re.fullmatch(r"[^|:]+:\d+\|\d+", k) for k in hk),
              "state.json 带 schema 2；hush 的键照旧是「平台:群号|QQ」（老读法照样认）", (st.get("schema"), len(hk)))
        bdir = sf.parent / "backups"
        baks = sorted(p.name for p in bdir.glob("state.bak-*.json")) if bdir.exists() else []
        check(any(b.startswith(f"state.bak-{d}") for b in baks for d in {bj_day(), bj_day(T0)}),
              "backups/ 里有当天的备份（每天第一次写之前留一份，按 AstrBot 的时区）", baks)
        old = ROOT / "data" / "plugin_data" / "fatfish_common" / "fishkit_mask_salt.txt"
        mk = masker()
        check(mk is not None and mk.salt != OLD_SALT.encode("utf-8") and old.exists() and old.read_text(encoding="utf-8") == OLD_SALT
              and sorted(x.name for x in old.parent.iterdir()) == [old.name],
              "盐只在本插件自己的目录：老版本留下的 fatfish_common 那份没读（编号按自己那份算）、没删、没改、没往里加东西",
              sorted(x.name for x in old.parent.iterdir()) if old.parent.exists() else "fatfish_common 没了")
        extra = sorted(set(plugin_data_names()) - set(PD_BEFORE) - {PNAME})
        check(PNAME in plugin_data_names() and not extra, "跑完以后 data/plugin_data 下除了本插件目录，没多出别的目录或文件",
              (PD_BEFORE, plugin_data_names()))
        lines, badb = boot_doctor_ok(log_text())
        check(lines and not badb and any("体检（平台加载完）：" in ln for ln in lines),
              f"开机日志只有问题行：开机、平台加载完那两次体检的 {len(lines)} 行都是【要处理】/【建议】或者一行汇总", badb[:3] or lines[:3])
        check("[群管说了算] 处理这条消息出错" not in log_text() and "出错（这条照常）" not in log_text(), "插件自己没报过错", "")
        bad = real_tracebacks(log_text())
        check(not bad, "整个过程 AstrBot 日志里没有 Traceback（主动回复被拦时它自己打的 GeneratorExit 不算）", bad[:1] or "")
        mine = plugin_lines(log_text())
        said = [t for _w, t, _t in qq.sent]
        bad = [x for x in mine + panel + said if leaks(x)]
        check(len(mine) > 10 and not bad, f"隐私守护：本插件的 {len(mine)} 行日志、{len(panel)} 次面板接口的 JSON（state / doctor / spend / action，"
              f"带原号的 reveal 那次除外）、它在群里和私聊发的 {len(said)} 条字（指令回复、体检回复都在里面）里，测试用的号码、名字、群名一个都没有",
              [(leaks(x), x[:200]) for x in bad[:3]])
    finally:
        proc.terminate()
        try:
            proc.wait(15)
        except Exception:
            proc.kill()
        await runner.cleanup()
        log.close()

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
