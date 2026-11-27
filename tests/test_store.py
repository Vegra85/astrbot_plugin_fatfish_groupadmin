#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""存档（state.json 换成 fishkit 的 JsonStore，不用装 AstrBot）：python tests/test_store.py [插件目录 默认上一层]

  A 老格式（没写 schema、「最近发生的」里带原号原名）读进来 → schema=2、记录打了码、马上写回盘上；
    backups/ 里留着迁移前的那份；再读一次不再迁移；功能要用的状态（群、hush 里「群|QQ」的键）原样在
  B 坏掉的 JSON → 改名成 .broken 留着，有好备份就用备份、没有就从空的开始；health() 有一句提示（日期不写成 8 位数）
  C 读不了（被别的程序占着）→ 只读：不拿空数据盖掉盘上的好存档；health() 说一声
  D 攒着写：改了状态 3～5 秒内落盘（隔了一阵子的第一下马上写），一下改十次只写一两回；terminate 时一定写；
    走真 main.py 重启以后状态还在
  E 内存缓存都有上限（名片、拦下的日志、每小时问模型的次数）
号码都是编的（5 位以内），名字也是编的。
"""

import asyncio
import json
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fake_astrbot as fa  # noqa: E402

RES = []
TMP = Path(tempfile.mkdtemp(prefix="ga_store_"))
DATA = [TMP / "a"]


def check(cond, msg, why=""):
    RES.append((bool(cond), msg))
    print(("  [过]   " if cond else "  [没过] ") + msg + ("" if cond or not why else f"\n           {str(why)[:900]}"))
    return bool(cond)


M, LOG, comp = fa.install(lambda: DATA[0])
fk = M.fk
GID, SELF = "7001", "10000"
OWNER, ORANGE, WANG = "10001", "20002", "30003"
GK = "napcat:" + GID


def ev(uid, text, role="member", name="阿木", at_me=True, group=GID):
    return fa.Ev(comp, uid, text, at_me=at_me, group=group, role=role, name=name, self_id=SELF)


def pdir():
    return DATA[0] / M.PLUGIN_NAME


def disk():
    return json.loads((pdir() / "state.json").read_text(encoding="utf-8"))


def section_a():
    print("[A 老格式读进来：schema=2、打码、留了迁移前的那份]")
    DATA[0] = TMP / "a"
    pdir().mkdir(parents=True, exist_ok=True)
    t = int(time.time())
    old = {
        "groups": {GK: {"mode": {"mode": "quiet", "until": t + 3600, "rank": 2, "by": OWNER, "name": "阿木", "role": "群主",
                                 "said": "安静点", "t": t}}},
        "hush": {f"{GK}|{ORANGE}": {"until": t + 3600, "name": "小橙", "said": "别理我", "t": t}},
        "log": [
            {"t": t - 30, "g": GK, "text": f"群 {GID} 群主「阿木」让它安静 → 到 14:30（30 分钟，按「半小时」）"},
            {"t": t - 20, "g": GK, "text": f"群 {GID}「小橙」({ORANGE}) 说别接他的话"},
        ],
    }
    raw_old = json.dumps(old, ensure_ascii=False)
    (pdir() / "state.json").write_text(raw_old, encoding="utf-8")
    LOG.clear()
    p = M.FatfishGroupAdmin(fa.Ctx(), {})
    d = disk()
    check(p._js.data.get("schema") == 2 and d.get("schema") == 2, "读进来以后 schema=2，而且马上写回了盘上", d.get("schema"))
    texts = [e["text"] for e in d.get("log") or []]
    check(len(texts) == 2 and not any(re.search(r"\d{5,}", s) or "阿木" in s or "小橙" in s for s in texts),
          "盘上「最近发生的」：没有原号、原名了", texts)
    check(all(re.fullmatch(r"g:[a-z]{12}", e["g"]) for e in d["log"]), "每条记的群换成编号", [e["g"] for e in d["log"]])
    baks = sorted((pdir() / "backups").glob("state.bak-*before_v2.json"))
    check(len(baks) == 1 and json.loads(baks[0].read_text(encoding="utf-8")) == old,
          "backups/ 里留着迁移前的那份（原样，before_v2）", [b.name for b in baks])
    check(f"{GK}|{ORANGE}" in d.get("hush", {}) and d["groups"][GK]["mode"]["name"] == "阿木" and p.store.mode(GK)["mode"] == "quiet",
          "功能要用的状态原样在：hush 里还是「群|QQ」的键（e2e F 段照旧读得到），群主设的安静还在", list(d))
    check(any("存档升级到第 2 版" in s for s in LOG.said()), "日志写了一句「存档升级到第 2 版」", LOG.said()[-3:])
    check(not any(re.search(r"\d{5,}", s) for s in LOG.said()), "日志里没有 5 位以上的数字（备份文件名里的日期也没写出来）", LOG.said())
    LOG.clear()
    p2 = M.FatfishGroupAdmin(fa.Ctx(), {})
    check(not any("存档升级" in s for s in LOG.said()) and len(list((pdir() / "backups").glob("*before_v2*"))) == 1,
          "再读一次：已经是 schema 2，不再迁移、不再多留一份", LOG.said())
    check([e["text"] for e in p2.store.log] == texts, "再读一次：记录不变（幂等）")
    check(M.migrate_state({"schema": 3, "log": [{"g": GK, "text": f"群 {GID}"}]}, p2.masker) == [],
          "以后的版本写的（schema 3）：不动")
    fresh = {}
    check(M.migrate_state(fresh, p2.masker) == [] and fresh == {"schema": 2}, "空的新存档：只记上 schema，不算迁移", fresh)


async def section_b():
    print("\n[B 坏掉的 JSON：改名成 .broken，有备份用备份，没有从空的开始]")
    DATA[0] = TMP / "b1"
    pdir().mkdir(parents=True, exist_ok=True)
    (pdir() / "state.json").write_text('{"groups": {"napcat:7001": {', encoding="utf-8")
    LOG.clear()
    p = M.FatfishGroupAdmin(fa.Ctx(), {})
    broken = list(pdir().glob("state.broken.*.json"))
    check(len(broken) == 1 and broken[0].read_text(encoding="utf-8").startswith('{"groups"'), "坏的那份改名成 .broken 留着（内容原样）",
          [b.name for b in broken])
    check(not p.store.groups and not p.store.hush, "没有备份：从空的开始")
    h = p._store_health()
    check("坏" in h and "空的" in h, "health()：一句「存档坏了、从空的开始」", h)
    snap = p.snapshot()
    check(snap.get("store", {}).get("health") == h and snap["store"].get("schema") == 2, "面板 state 里带着这一句（体检用）", snap.get("store"))
    await p.initialize()
    check(any("存档：" in s and "坏" in s for s in LOG.said(("warning",))), "开机日志里报一句（warning）", LOG.said(("warning",)))
    await p.terminate()
    check(disk().get("schema") == 2, "terminate 写了一份新的（schema 2）", disk())

    DATA[0] = TMP / "b2"
    pdir().mkdir(parents=True, exist_ok=True)
    t = int(time.time())
    good = {"groups": {GK: {"mode": {"mode": "mute", "until": t + 3600, "rank": 2, "by": OWNER, "name": "阿木", "role": "群主",
                                     "said": "闭嘴", "t": t}}}, "hush": {}, "log": []}
    day = time.strftime("%Y%m%d")
    (pdir() / "backups").mkdir(parents=True, exist_ok=True)
    (pdir() / "backups" / f"state.bak-{day}.json").write_text(json.dumps(good, ensure_ascii=False), encoding="utf-8")
    (pdir() / "state.json").write_text("这不是 JSON", encoding="utf-8")
    p = M.FatfishGroupAdmin(fa.Ctx(), {})
    check(p.store.mode(GK) and p.store.mode(GK)["mode"] == "mute", "有好备份：用备份里的状态（群主设的静音还在）", p.store.groups)
    check(disk().get("groups", {}).get(GK) and disk().get("schema") == 2, "开机就把主文件写回去了（schema 2）")
    h = p._store_health()
    check("备份" in h and not re.search(r"\d{5,}", h) and re.search(r"\d{4}-\d{2}-\d{2}", h),
          "health()：「已用备份恢复（…）」，备份名里的日期写成 年-月-日（不是 8 位数）", h)
    check(len(list(pdir().glob("state.broken.*.json"))) == 1, "坏的那份照样改名留着")


async def section_c():
    print("\n[C 读不了（被占着）→ 只读：不拿空数据盖掉好存档]")
    DATA[0] = TMP / "c"
    pdir().mkdir(parents=True, exist_ok=True)
    t = int(time.time())
    good = {"schema": 2, "groups": {GK: {"mode": {"mode": "quiet", "until": t + 3600, "rank": 2, "by": OWNER, "name": "阿木",
                                                  "role": "群主", "said": "安静", "t": t}}}, "hush": {}, "log": []}
    text = json.dumps(good, ensure_ascii=False)
    (pdir() / "state.json").write_text(text, encoding="utf-8")
    real = fk.load_json
    fk.load_json = lambda *a, **k: ({}, "unreadable")  # 当它被杀毒 / 同步盘独占着
    try:
        p = M.FatfishGroupAdmin(fa.Ctx(), {})
    finally:
        fk.load_json = real
    check(p._js.readonly and "读不了" in p._store_health(), "进了只读；health() 说「存档读不了」", p._store_health())
    await p._on_message(ev(OWNER, "闭嘴", role="owner"))
    await p.terminate()
    check(p.store.mode(GK) and p.store.mode(GK)["mode"] == "mute", "只读时照样能用（状态在内存里）")
    check((pdir() / "state.json").read_text(encoding="utf-8") == text, "盘上那份好存档一个字没动（没被空数据盖掉）")


async def section_d():
    print("\n[D 攒着写：3～5 秒内落盘；terminate 一定写；重启以后状态还在]")
    DATA[0] = TMP / "d"
    p = M.FatfishGroupAdmin(fa.Ctx(), {"names": ["小鱼"]})
    await p.initialize()
    t0 = time.time()
    await p._on_message(ev(OWNER, "安静点", role="owner"))
    check(p.store.mode(GK) and p.store.mode(GK)["mode"] == "quiet", "群主 @ 它「安静点」→ 安静")
    got = None
    while time.time() - t0 < 6:
        try:
            if ((disk().get("groups") or {}).get(GK) or {}).get("mode"):
                got = time.time() - t0
                break
        except (OSError, ValueError):
            pass
        await asyncio.sleep(0.2)
    check(got is not None and got <= 5, f"改了状态以后 {got and round(got, 1)} 秒落盘（约定 3～5 秒内）", got)
    check(got is not None and got < M.SAVE_GAP - 0.5, "隔了一阵子才改的第一下：马上写（不等攒满 3 秒；AstrBot 被 SIGTERM 杀掉、"
          "WebUI 重启都不调 terminate）", got)

    writes = []
    real = fk._write_json_text

    def counting(*a, **k):
        writes.append(time.time())
        return real(*a, **k)

    fk._write_json_text = counting
    try:
        for i in range(10):
            await p._on_message(ev(str(20000 + i), "别理我", name="小橙"))
            await asyncio.sleep(0.05)
        await asyncio.sleep(SAVE_WAIT)
    finally:
        fk._write_json_text = real
    check(len(p.store.hush) == 10 and 1 <= len(writes) <= 2, f"一下改了十次（十个人说别理我）：只写了 {len(writes)} 回（攒着写）", writes)
    check(len((disk().get("hush") or {})) == 10, "十个人都写进去了")

    await p._on_message(ev(WANG, "别理我", name="老王"))
    await p.terminate()
    check(f"{GK}|{WANG}" in (disk().get("hush") or {}), "刚改完马上 terminate：也写进去了（terminate 一定写一次）")
    p2 = M.FatfishGroupAdmin(fa.Ctx(), {"names": ["小鱼"]})
    check(p2.store.mode(GK) and p2.store.mode(GK)["mode"] == "quiet" and p2.store.hushed(GK, WANG),
          "走真 main.py 重启：安静、别接他的人都还在（重启不丢）", (p2.store.mode(GK), list(p2.store.hush)[:3]))
    check(p2._save(force=True) and not list(pdir().glob(".state.json.*.tmp")), "写完不留 .tmp 残留")


async def section_e():
    print("\n[E 内存缓存都有上限]")
    DATA[0] = TMP / "e"
    p = M.FatfishGroupAdmin(fa.Ctx(), {"use_llm": True, "judge_daily_max": 0})
    for i in range(M.CACHE_MAX + 200):
        p._put_card(f"napcat:{i}", "小鱼", "member", now=1000.0 + i)
    check(len(p._cards) <= M.CACHE_MAX and "napcat:0" not in p._cards and f"napcat:{M.CACHE_MAX + 199}" in p._cards,
          f"它的名片：{M.CACHE_MAX + 200} 个群 → 只留 {len(p._cards)} 个（最久没查的删掉）")
    for i in range(M.CACHE_MAX + 200):
        e = ev(OWNER, "在吗", group=str(i + 1))
        p._block(e, f"napcat:{i + 1}", "安静", lambda w: "拦下")
    check(len(p._said) <= M.CACHE_MAX, f"拦下的日志去重表：{M.CACHE_MAX + 200} 条 → 只留 {len(p._said)} 条")
    f = {"text": "可以说话了吗", "at_me": True}
    for i in range(M.CACHE_MAX + 200):
        await p._judge(ev(OWNER, "可以说话了吗", role="owner", group=str(i + 1)), f"napcat:{i + 1}", OWNER, "阿木", "群主", dict(f))
    check(len(p._judge_rate) <= M.CACHE_MAX, f"每小时问模型的次数：{M.CACHE_MAX + 200} 个群 → 只留 {len(p._judge_rate)} 个")
    check(len(p._judged) <= 500, "同一句问没问过：也有上限（以前就有）", len(p._judged))
    await p.terminate()


SAVE_WAIT = max(M.SAVE_TICK, M.SAVE_GAP) + 1.5


async def main():
    section_a()
    await section_b()
    await section_c()
    await section_d()
    await section_e()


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
