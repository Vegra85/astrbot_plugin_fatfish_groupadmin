#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一致性（只读文件，不 import 插件，不用装 AstrBot）：python tests/test_consistency.py [插件目录 默认上一层]

  A 配置键和代码对得上：_conf_schema.json 的每个键 main.py 都读到了，main.py 读的键 schema 里都有（show_advanced 只管界面）；
    老的 12 个键一个没少（键只增不减：改名、删掉、挪组，老用户的值都会丢）
  B 版本号：main.py 的 VERSION = metadata.yaml 的 version（去掉 v）
  C 配置分层（统一做法二.2、二.4，v0.3.0 照十.3）：每项要么默认露出、要么挂了 show_advanced；照 WebUI 的 condition 规则数，
    新手默认能看到的 ≤ 8 项（这个插件是 5 项：「开启」收进了高级项）、‼️ ≤ 3 处（只给默认露出的第一项「群主说了算」）；
    新键都进高级；价格三项 invisible（键留着、值照样生效）
  D 写法：show_advanced 是 bool、默认 false；没有叫 hint 的键；每条 hint ≤ 120 字；每项有 type、description、default（类型对得上）
  E .py / .json / .html / .yaml 文件里没有 6 位以上的连续数字（README、CHANGELOG 在 tests/test_docs.py 查）
"""

import json
import re
import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent).resolve()
RES = []


def check(cond, msg, why=""):
    RES.append((bool(cond), msg))
    print(("  [过]   " if cond else "  [没过] ") + msg + ("" if cond or not why else f"\n           {str(why)[:900]}"))
    return bool(cond)


SCHEMA = json.loads((ROOT / "_conf_schema.json").read_text(encoding="utf-8"))
MAIN = (ROOT / "main.py").read_text(encoding="utf-8")
META = (ROOT / "metadata.yaml").read_text(encoding="utf-8")
UI_ONLY = {"show_advanced"}  # 只管 WebUI 显示什么，代码不读
OLD_KEYS = {  # v0.1.2 的 12 个键：只增不减
    "enabled", "quiet_default_min", "max_hours", "hush_hours", "owner_counts", "admin_counts", "astrbot_admin_counts",
    "names", "use_llm", "judge_provider_id", "notice", "log_raw",
}
SHOWN = ["owner_counts", "admin_counts", "astrbot_admin_counts", "quiet_default_min", "names"]  # 十.3：「开启」收进高级项以后的 5 项
TYPES = {"int": int, "float": (int, float), "bool": bool, "string": str, "text": str, "list": list, "object": dict,
         "dict": dict, "template_list": list, "file": list}
TYPE_DEFAULT = {"bool": False, "int": 0, "float": 0.0, "string": "", "text": "", "list": [], "object": {}, "dict": {},
                "template_list": [], "file": []}

print("[A 配置键和代码对得上]")
read = set(re.findall(r"""(?:config\.get|self\._c)\(\s*["']([A-Za-z_][A-Za-z0-9_]*)["']""", MAIN))
keys = set(SCHEMA)
check(not (keys - UI_ONLY - read), "schema 里的每个键 main.py 都读到了（show_advanced 只管界面）", sorted(keys - UI_ONLY - read))
check(not (read - keys), "main.py 读的键 schema 里都有", sorted(read - keys))
check(OLD_KEYS <= keys, "老的 12 个键一个没少（不改名、不删）", sorted(OLD_KEYS - keys))
check(all(isinstance(v, dict) and v.get("type") != "object" for v in SCHEMA.values()), "还是平铺的（没把键挪进分组：挪了老用户的值会丢）")

print("\n[B 版本号]")
mv = re.search(r'^VERSION\s*=\s*"([^"]+)"', MAIN, re.M)
yv = re.search(r"^version:\s*['\"]?v?([^'\"\s]+)", META, re.M)
check(mv and yv and mv.group(1) == yv.group(1), "main.py 的 VERSION = metadata.yaml 的 version（去掉 v）",
      (mv and mv.group(1), yv and yv.group(1)))


def default_of(key):
    """condition 里的键在同一层的默认值；没写 default 按类型补（跟 AstrBot 的 DEFAULT_VALUE_MAP 一样）；找不到 → KeyError"""
    node = SCHEMA[key]
    return node["default"] if "default" in node else TYPE_DEFAULT.get(node.get("type"))


def same(a, b):
    """照 WebUI 的 !== 比：true 不等于 1，也不等于 "true" """
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return a == b
    return type(a) is type(b) and a == b


def visible(v):
    """新手打开配置页（什么都没改）时这一项看不看得见"""
    if v.get("invisible"):
        return False
    for ck, cv in (v.get("condition") or {}).items():
        if ck not in SCHEMA or not same(default_of(ck), cv):
            return False
    return True


print("\n[C 配置分层：新手只看见几项，其余收进「显示高级项」]")
loose = [k for k, v in SCHEMA.items() if k not in UI_ONLY and v.get("condition") and (v["condition"].get("show_advanced") is not True)]
check(not loose, "每项要么默认露出、要么挂了 show_advanced", loose)
bad_cond = [k for k, v in SCHEMA.items() for ck in (v.get("condition") or {}) if ck not in SCHEMA]
check(not bad_cond, "condition 里的键都在同一层（AstrBot 只在同一层找，找不到就永远不显示）", bad_cond)
shown = [k for k, v in SCHEMA.items() if k not in UI_ONLY and visible(v)]
check(len(shown) <= 8, f"照 WebUI 的 condition 规则数：新手默认能看到 {len(shown)} 项（≤ 8，不算 show_advanced）", shown)
check(shown == SHOWN, "默认露出的就是定好的 5 项，顺序也对：三个「谁说了算」、默认时长、它的名字", shown)
loud = [k for k, v in SCHEMA.items() if visible(v) and v.get("obvious_hint") and v.get("hint")]
check(len(loud) <= 3 and loud == ["owner_counts"] and "第一次用：" in SCHEMA["owner_counts"]["hint"],
      f"‼️ 一共 {len(loud)} 处（≤ 3），只给默认露出的第一项（「第一次用」那句挪到这里）", loud)
en = SCHEMA["enabled"]
check(en.get("condition") == {"show_advanced": True} and not en.get("obvious_hint") and list(SCHEMA).index("enabled") == len(SHOWN) + 1,
      "「开启」总开关收进高级项（挂 show_advanced），排在高级项第一个；不再带 ‼️", en)
check(all(SCHEMA[k].get("invisible") is True for k in ("price_miss", "price_hit", "price_out"))
      and not [k for k, v in SCHEMA.items() if v.get("invisible") and not k.startswith("price_")],
      "价格三项 invisible（不在配置页显示、改过的照样生效），别的项都还看得见")
check(all(v.get("hint") for v in SCHEMA.values() if v.get("obvious_hint")), "写了 obvious_hint 的都配了 hint（不然 ‼️ 不显示）")
check(list(SCHEMA).index("show_advanced") == len(SHOWN) and SCHEMA["show_advanced"]["description"] == "显示高级项",
      "「显示高级项」（统一叫法）紧跟在 5 个常用项后面")
new = sorted(keys - OLD_KEYS - UI_ONLY)
check(new and all(SCHEMA[k].get("condition", {}).get("show_advanced") is True for k in new), "新加的键都进了高级", new)
judge_keys = [k for k in keys if k.startswith("judge_") or k.startswith("price_")]
check(all(SCHEMA[k].get("condition") == {"show_advanced": True, "use_llm": True} for k in judge_keys),
      "问模型那几项（judge_* / price_*）挂 {show_advanced: true, use_llm: true}：开了「问模型」才显示", judge_keys)
jp = SCHEMA.get("judge_provider_id") or {}
check(jp.get("_special") == "select_provider" and "选个便宜的" in jp.get("description", "") and "判断模型" in jp.get("hint", "") and "模型提供商 → 判断" in jp.get("hint", ""),
      "选模型：select_provider、描述带「选个便宜的」、hint 写清留空先用判断模型（WebUI 上叫「模型提供商 → 判断」）", jp)
jt = SCHEMA.get("judge_timeout_sec") or {}
check(jt.get("type") == "int" and jt.get("default") == 8 and jt.get("slider", {}).get("min") == 3 and jt.get("slider", {}).get("max") == 20,
      "judge_timeout_sec：int、默认 8、滑块 3～20", jt)
jd = SCHEMA.get("judge_daily_max") or {}
check(jd.get("type") == "int" and jd.get("default") == 100, "judge_daily_max：int、默认 100", jd)
check(all(isinstance(SCHEMA.get(k, {}).get("default"), float) for k in ("price_miss", "price_hit", "price_out"))
      and (SCHEMA["price_miss"]["default"], SCHEMA["price_hit"]["default"], SCHEMA["price_out"]["default"]) == (0.15, 0.003, 0.6),
      "三个价格：float，默认跟活人感一样（0.15 / 0.003 / 0.6）")
check(SCHEMA.get("use_llm", {}).get("default") is False, "「规则拿不准时问一次模型」默认还是关着（默认不额外调模型）")

print("\n[D 写法]")
sa = SCHEMA.get("show_advanced") or {}
check(sa.get("type") == "bool" and sa.get("default") is False and "照样生效" in sa.get("hint", ""), "show_advanced 是 bool、默认 false，hint 说「照样生效」", sa)
check("hint" not in SCHEMA, "没有叫 hint 的键（WebUI 会把它当提示藏掉）")
long_ = {k: len(v.get("hint", "")) for k, v in SCHEMA.items() if len(v.get("hint", "")) > 120}
check(not long_, "每条 hint 不超过 120 字", long_)
check(not [k for k, v in SCHEMA.items() if re.search(r"v\d+\.\d+", v.get("hint", "") + v.get("description", ""))], "描述和 hint 里不写版本号")
bad_t = [k for k, v in SCHEMA.items() if v.get("type") not in TYPES or not v.get("description") or "default" not in v
         or not isinstance(v["default"], TYPES[v["type"]]) or (v["type"] in ("int", "float") and isinstance(v["default"], bool))]
check(not bad_t, "每项都有 type（AstrBot 认的那 10 种）、description、default，default 的类型对得上", bad_t)
sl = [k for k, v in SCHEMA.items() if v.get("slider") and not (v["slider"]["min"] <= v["default"] <= v["slider"]["max"])]
check(not sl, "有滑块的：默认值在滑块范围里", sl)

print("\n[E 文件里没有 6 位以上的连续数字]")
hits = []
for f in sorted(ROOT.rglob("*")):
    if not f.is_file() or f.suffix.lower() not in (".py", ".json", ".html", ".yaml", ".yml"):
        continue
    if "__pycache__" in f.parts or ".git" in f.parts:
        continue
    for i, line in enumerate(f.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
        m = re.search(r"\d{6,}", line)
        if m:
            hits.append(f"{f.relative_to(ROOT)}:{i}（{len(m.group(0))} 位，{m.group(0)[:2]}…）")
check(not hits, ".py / .json / .html / .yaml 里没有 6 位以上的连续数字（号码、时间戳都不写死）", hits[:5])

ok = sum(1 for c, _ in RES if c)
bad = [m for c, m in RES if not c]
print("\n" + "=" * 60 + f"\n  结果：{ok} 项过了" + (f"，{len(bad)} 项没过" if bad else "，全过"))
for m in bad:
    print("    -", m)
print("=" * 60)
sys.exit(1 if bad else 0)
