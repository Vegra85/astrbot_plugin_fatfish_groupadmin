#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""文档和发版材料（统一做法六、七、五.1；只读文件，不用装 AstrBot）：python tests/test_docs.py [插件目录 默认上一层]

  A 版本号四处一致：metadata.yaml（vX.Y.Z）= main.py 的 VERSION（不带 v）= CHANGELOG 第一节；README 不写「x.y.z 试用版」
  B metadata.yaml（六.2）：category 是分类 ID（ai_context）、tags 3～6 个且第一个是「鱼力max」、short_desc ≤ 30 字、
    desc 第一句讲效果、写了「让路」、不写「细节和配置见 README」；astrbot_version 不收紧、不带 v；没声明 views / pages
  C README 第一屏（六.1）：标题 → 一句话（≤ 40 字）→「没装 / 装了」对比表 → 3 步上手 → 常见问题；第一屏不写版本号、试用版、系列介绍；
    「常见问题」就是 core/checkup.faq_md() 那张表（跟面板「哪里不对」、体检的「改：」同一份），第一行「装了没反应」、最后一行指向体检
  D README 后面的章节按模板的顺序、每节标题前有 <a id>；「和别的插件一起装」里有 core/yields.md() 那张让路表；
    配置表列全了每个键（中文名一字不差，常用 / 高级分得对）；指令表列全了 main.py 里的子命令；接口签名跟 main.py 一样；
    6 位以上的数字只在「反馈」一节；链接只有作者自己的 GitHub；不再让人「自己把 QQ 号抹掉」
  E i18n（六.3、四.1）：zh-CN / en-US / ja-JP / ru-RU 四个文件、合法 JSON、没有点号键、面板标题 views. 和 pages. 两套都有；
    zh-CN 只写面板标题；en-US 写了 metadata、默认露出来的配置项和 show_advanced，键都在 schema 里
  F CHANGELOG（七.2）：第一节「## vX.Y.Z（YYYY-MM-DD）」、先一句话再「升级须知」、有的块按顺序（没有的块不写）、「修了」带差距编号；
    最近一个中版本（vX.Y.0）那一节几块都在；没有 6 位以上的数字
  G 打包（五.1、五.4）：.gitattributes 留着 text=auto、加了 tests/ .github/ docs/ 的 export-ignore；.github/workflows/test.yml 在，
    有四个任务；旁边有 _fishkit 主副本时跟 ci_test.yml 逐字节一样
"""

import importlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent).resolve()
sys.path.insert(0, str(ROOT))
CK = importlib.import_module("core.checkup")
YT = importlib.import_module("core.yields")
RES = []


def check(cond, msg, why=""):
    RES.append((bool(cond), msg))
    print(("  [过]   " if cond else "  [没过] ") + msg + ("" if cond or not why else f"\n           {str(why)[:900]}"))
    return bool(cond)


def read(rel):
    p = ROOT / rel
    return p.read_text(encoding="utf-8") if p.is_file() else ""


def load_meta(text):
    """metadata.yaml → dict。有 PyYAML 就用它（AstrBot 也是 yaml.safe_load）；单测环境不一定装了：退回只认「键: 值」和「  - 项」的读法"""
    try:
        import yaml  # noqa: PLC0415

        d = yaml.safe_load(text)
        return d if isinstance(d, dict) else {}
    except ImportError:
        pass
    d, key = {}, None
    for raw in text.splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        m = re.match(r"^([A-Za-z_][\w-]*):\s*(.*?)\s*$", raw)
        if m:
            key, val = m.group(1), m.group(2)
            d[key] = val.strip("\"'") if val else []
            continue
        m = re.match(r"^\s+-\s*(.*?)\s*$", raw)
        if m and key and isinstance(d.get(key), list):
            d[key].append(m.group(1).strip("\"'"))
    return d


SCHEMA = json.loads(read("_conf_schema.json"))
MAIN = read("main.py")
META = load_meta(read("metadata.yaml"))
README = read("README.md")
CHANGELOG = read("CHANGELOG.md")
LINES = README.splitlines()


def sections(text):
    """README → [(标题, 起始行号, 这一节的字)]（只认「## 」开头的二级标题）"""
    out, cur, start, buf = [], None, 0, []
    for i, line in enumerate(text.splitlines()):
        if line.startswith("## "):
            if cur is not None:
                out.append((cur, start, "\n".join(buf)))
            cur, start, buf = line[3:].strip(), i, []
        elif cur is not None:
            buf.append(line)
    if cur is not None:
        out.append((cur, start, "\n".join(buf)))
    return out


SECS = sections(README)


def sec(prefix):
    """标题以 prefix 开头的那一节的字（没有 → ""）"""
    return next((body for title, _, body in SECS if title.startswith(prefix)), "")


# ═══════════════════════════════ A 版本号 ═══════════════════════════════
print("[A 版本号四处一致]")
ver = str(META.get("version") or "")
check(re.fullmatch(r"v\d+\.\d+\.\d+", ver), "metadata.yaml 的 version 写成 vX.Y.Z", ver)
mv = re.search(r'^VERSION\s*=\s*"([^"]+)"', MAIN, re.M)
check(mv and "v" + mv.group(1) == ver, "main.py 的 VERSION（不带 v，显示时前面加 v）= metadata.yaml 的 version", (mv and mv.group(1), ver))
cl = re.search(r"^##\s+(v\d+\.\d+\.\d+)（(\d{4}-\d{2}-\d{2})）", CHANGELOG, re.M)
first_h2 = next((ln for ln in CHANGELOG.splitlines() if ln.startswith("## ")), "")
check(cl and cl.group(1) == ver and first_h2.startswith(f"## {ver}（"), "CHANGELOG 第一节就是这个版本：「## vX.Y.Z（YYYY-MM-DD）」", first_h2)
check(not re.search(r"\d+\.\d+\.\d+\s*试用版", README), "README 不写「x.y.z 试用版」（版本号只在 metadata / main.py / CHANGELOG 三处）")

# ═══════════════════════════════ B metadata.yaml ═══════════════════════════════
print("\n[B metadata.yaml（市场卡片）]")
check(META.get("name") == "astrbot_plugin_fatfish_groupadmin" and META.get("display_name") == "鱼力max · 群管说了算",
      "name、display_name 没变", (META.get("name"), META.get("display_name")))
check(META.get("category") == "ai_context", "category 是分类 ID：ai_context（中文分类 4.30 的市场认不出）", META.get("category"))
tags = META.get("tags") if isinstance(META.get("tags"), list) else []
check(3 <= len(tags) <= 6 and tags[0] == "鱼力max" and len(set(tags)) == len(tags), "tags 3～6 个、不重复、第一个是「鱼力max」", tags)
check(not {"插件", "AI", "ai", "机器人"} & set(tags) and {"群管"} <= set(tags), "tags 没有「插件」「AI」这种空词，有用户会搜的「群管」", tags)
sd, desc = str(META.get("short_desc") or ""), str(META.get("desc") or "")
check(0 < len(sd) <= 30 and not re.search(r"v?\d+\.\d+", sd), f"short_desc {len(sd)} 个字（≤ 30），不写版本号", sd)
first = re.split(r"[。！]", desc, maxsplit=1)[0]
check("安静" in first and "细节和配置见 README" not in desc and "让路" in desc and not re.search(r"v\d+\.\d+", desc),
      "desc：第一句讲效果、写了一起装会让路、不写「细节和配置见 README」、不写版本号", desc[:120])
check(str(META.get("astrbot_version")) == ">=4.29,<5", "astrbot_version 还是 >=4.29,<5（不收紧：范围不满足 AstrBot 直接不加载）",
      META.get("astrbot_version"))
check(META.get("support_platforms") == ["aiocqhttp"] and "views" not in META and "pages" not in META,
      "只支持 aiocqhttp；没声明 views / pages（4.30 严格校验，写错整份作废）")
check(META.get("license") == "MIT" and str(META.get("repo", "")).startswith("https://github.com/Vegra85/"), "license、repo 照旧")

# ═══════════════════════════════ C README 第一屏 ═══════════════════════════════
print("\n[C README 第一屏：一句话 → 对比 → 3 步上手 → 常见问题]")
check(LINES and LINES[0] == "# 鱼力max · 群管说了算", "第一行是标题", LINES[:1])
body = [ln for ln in LINES[1:] if ln.strip()]
one = body[0] if body else ""
m1 = re.fullmatch(r"\*\*(.+)\*\*", one.strip())
check(m1 and len(m1.group(1)) <= 40, f"标题下面第一句是加粗的一句话（{len(m1.group(1)) if m1 else '?'} 个字，≤ 40）", one)
h2 = [t for t, _, _ in SECS]
check(h2[:2] == ["3 步上手", "常见问题（症状 → 先看什么 → 改哪项）"], "前两个二级标题：3 步上手、常见问题", h2[:3])
cut = next((s for t, s, _ in SECS if t.startswith("3 步上手")), 0)
head_part = "\n".join(LINES[:cut])
rows = [ln for ln in head_part.splitlines() if ln.startswith("|")]
check(rows[:2] == ["| 没装 | 装了 |", "|---|---|"] and 3 <= len(rows) - 2 <= 4, f"一句话下面是「没装 / 装了」对比表（{len(rows) - 2} 行）", rows[:2])
start = sec("3 步上手")
steps = re.findall(r"^(\d)\. \*\*(.+?)\*\*", start, re.M)
check([s[0] for s in steps] == ["1", "2", "3"] and [s[1] for s in steps] == ["装", "填", "体检"], "3 步：装、填、体检", steps)
check(f"「{SCHEMA['names']['description']}」" in start and "/说了算 体检" in start and "显示高级项" in start,
      "「填」那一步写的是配置里的原名「它的名字 / 外号」；「体检」那一步写了 /说了算 体检；提到其余收在「显示高级项」里")
faq_sec = sec("常见问题")
fm = CK.faq_md(SCHEMA)
check(fm in faq_sec, "「常见问题」那张表就是 core/checkup.faq_md()（跟面板「哪里不对」、体检同一份数据；改了 FAQ 要重新生成 README）",
      "README 里的表跟 faq_md() 对不上")
frows = [ln for ln in faq_sec.splitlines() if ln.startswith("| ") and not ln.startswith("| 症状")]
check(frows and frows[0].startswith("| 装了没反应 |") and "/说了算 体检" in frows[-1] and 4 <= len(frows) <= 8,
      f"常见问题 {len(frows)} 行（4～8）：第一行「装了没反应」，最后一行指向体检")
fs_end = next((s for t, s, _ in SECS if t.startswith("常见问题")), 0)
nxt = next((s for t, s, _ in SECS if s > fs_end), len(LINES))
screen = "\n".join(LINES[:nxt])
check(not re.search(r"\d+\.\d+\.\d+", screen) and "试用版" not in screen and "九个插件" not in screen and "系列" not in screen,
      "第一屏不写版本号、试用版、系列介绍（系列放文末）")

# ═══════════════════════════════ D README 后面的章节 ═══════════════════════════════
print("\n[D README 后面：章节顺序、锚点、让路表、配置表、指令表、接口、号码、链接]")
ORDER = ["3 步上手", "常见问题", "它具体做什么", "花多少钱", "和别的插件一起装", "配置", "指令", "面板", "隐私", "已知限制",
         "给别的插件用的接口", "测试", "鱼力max 系列", "反馈"]
got = [next((i for i, p in enumerate(ORDER) if t.startswith(p)), -1) for t in h2]
check(-1 not in got and got == sorted(got) and len(set(got)) == len(ORDER), "二级标题按模板的顺序、一个不少", h2)
no_anchor = [t for t, s, _ in SECS if s == 0 or not re.fullmatch(r'<a id="[a-z0-9-]+"></a>', LINES[s - 1].strip())]
check(not no_anchor, "每个二级标题前一行都有 <a id>（市场页的标题没有锚点）", no_anchor)
ids = re.findall(r'<a id="([a-z0-9-]+)"></a>', README)
check(len(ids) == len(set(ids)), "锚点不重名", ids)
co = sec("和别的插件一起装")
check(YT.md() in co, "「和别的插件一起装」里有 core/yields.md() 那张让路表（跟体检同一份；改了让路表要重新生成 README）")
check(all(f"鱼力max · {x}" in co for x in ("活人感", "认 AI", "掉线补回")) and "主动回复" in co and "流式输出" in co,
      "兄弟插件（活人感、认 AI、掉线补回）和 AstrBot 自带的主动回复、流式输出各有一行")

cfg = sec("配置")
common, _, adv = cfg.partition("### 高级")
miss, wrong = [], []
for k, v in SCHEMA.items():
    cell = f"{v.get('description')}（`{k}`）"
    if cell not in cfg:
        miss.append(k)
    elif ("show_advanced" in (v.get("condition") or {})) != (cell in adv):
        wrong.append(k)
check(not miss, f"配置表列全了 _conf_schema.json 的 {len(SCHEMA)} 个键，写成「中文名（`键`）」、中文名一字不差", miss)
check(not wrong and "### 常用" in common, "常用 / 高级分得对：挂了 show_advanced 的在「高级」表，其余在「常用」表", wrong)


def const(pattern, what):
    m = re.search(pattern, MAIN, re.M)
    check(m, f"main.py 里找得到 {what}（找不到说明写法变了，这条测试跟着改）")
    return m.groups() if m else ()


cmd, alias = (const(r'^CMD, CMD_ALIAS = "([^"]+)", "([^"]+)"', "指令名和别名") + ("", ""))[:2]
subs = list(const(r'^SET_SUBS = \{"([^"]+)": "quiet", "([^"]+)": "mute"\}', "安静 / 静音子命令"))
subs += list(const(r'^LIFT_SUBS = \("([^"]+)"', "解除子命令"))
subs += list(const(r'^RESIDENT_SUB = "([^"]+)"', "常驻子命令"))
subs += list(const(r'^IGNORE_SUB, UNIGNORE_SUB = "([^"]+)", "([^"]+)"', "别理 / 可以理子命令"))
subs += list(const(r'^CHECK_SUBS = \("([^"]+)", "([^"]+)"\)', "体检子命令和别名"))
cs = sec("指令")
want = [f"/{cmd}", f"/{alias}"] + [f"/{cmd} {s}" for s in subs[:-1]] + [f"/{cmd} 我", f"/{cmd} 帮助"]
miss = [w for w in want if w not in cs] + ([subs[-1]] if subs and subs[-1] not in cs else [])
check(cmd == "说了算" and not miss, f"指令表列全了：{len(want)} 种写法（安静、静音、解除、常驻、别理、可以理、体检（别名「自检」）、我、帮助、别名）", miss)
api = sec("给别的插件用的接口")
for fn in ("group_state", "may_speak"):
    m = re.search(rf"^    def {fn}\(self, (.*?)\):", MAIN, re.M)
    check(m and f"{fn}({m.group(1)})" in api, f"接口：{fn} 的签名跟 main.py 一样", m and m.group(1))
check('"astrbot_plugin_fatfish_groupadmin"' in api and "不抛异常" in api, "接口一节写了怎么拿到它、出错不抛异常")

long_bad, fb_nums = [], set()
for title, s, body_ in SECS:
    for i, line in enumerate(body_.splitlines(), s + 2):
        for m in re.finditer(r"\d{6,}", line):
            (fb_nums.add(m.group(0)) if title.startswith("反馈") else long_bad.append(f"第 {i} 行（{len(m.group(0))} 位）"))
check(not long_bad and len(fb_nums) <= 1 and not re.search(r"\d{6,}", "\n".join(LINES[:SECS[0][1]] if SECS else LINES)),
      "6 位以上的数字只在「反馈」一节（作者定的公开反馈群号，最多一个）", long_bad[:5])
check(h2 and h2[-1] == "反馈", "「反馈」是最后一节（全文唯一能写号码的地方）", h2[-1:])
links = re.findall(r"https?://[^\s)>\]」，。]+", README)
check(links and all(u.startswith("https://github.com/Vegra85/") for u in links), "链接只有作者自己的 GitHub",
      [u for u in links if not u.startswith("https://github.com/Vegra85/")][:5])
check(not re.search(r"!\[[^\]]*\]\((?!https://github\.com/Vegra85/)[^)]+\)", README),
      "图片（如果有）写 https://github.com/Vegra85/<仓库>/raw/main/docs/… 的完整地址（WebUI 显示不了相对路径的图）")
check("抹掉" not in README and "不用自己抹" in README, "不再让人报问题前自己把 QQ 号抹掉（日志、面板默认打码）")
check(not re.search(r"\d+\s*_?\d{3}_\d{3}|优先级\s*\d{5,}", README), "README 不写钩子优先级的长数字")

# ═══════════════════════════════ E i18n ═══════════════════════════════
print("\n[E i18n：四个语言文件]")
I18N = ROOT / ".astrbot-plugin" / "i18n"
LOC = {}
for loc in ("zh-CN", "en-US", "ja-JP", "ru-RU"):
    p = I18N / f"{loc}.json"
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        d = e
    LOC[loc] = d if isinstance(d, dict) else {}
    check(isinstance(d, dict), f"{loc}.json 在、是合法 JSON（最外层是对象）", d if not isinstance(d, dict) else "")


def dotted(o, path=""):
    if isinstance(o, dict):
        for k, v in o.items():
            if "." in str(k):
                yield path + str(k)
            yield from dotted(v, f"{path}{k}.")


for loc, d in LOC.items():
    titles = [((d.get(pre) or {}).get("panel") or {}).get("title") for pre in ("views", "pages")]
    check(all(titles) and titles[0] == titles[1] and not list(dotted(d)),
          f"{loc}：views.panel.title 和 pages.panel.title 都有、一样（4.29.4 读 pages.，4.30 先读 views.）；没有点号键", titles)
zh, en = LOC["zh-CN"], LOC["en-US"]
check(set(zh) == {"views", "pages"} and "群管说了算" in zh["views"]["panel"]["title"],
      "zh-CN 只写面板标题（配置的中文以 _conf_schema.json 为准，不重复写）", sorted(zh))
md_ = en.get("metadata") or {}
check(all(md_.get(k) for k in ("display_name", "short_desc", "desc")) and md_.get("display_name", "").startswith("FatFish · "),
      "en-US 写了 metadata：display_name（FatFish · …）、short_desc、desc", sorted(md_))
ec = en.get("config") or {}
shown = [k for k, v in SCHEMA.items() if not (v.get("condition") or {})]
check(set(ec) <= set(SCHEMA), "en-US 的 config 键都在 _conf_schema.json 里（改了键名忘了改翻译会在这里红）", sorted(set(ec) - set(SCHEMA)))
check(all((ec.get(k) or {}).get("description") for k in shown) and "show_advanced" in shown,
      f"en-US 翻了默认露出来的 {len(shown)} 项（含 show_advanced）", [k for k in shown if not (ec.get(k) or {}).get("description")])
check(all(set(LOC[x]) == {"views", "pages"} for x in ("ja-JP", "ru-RU")), "ja-JP、ru-RU 只写面板标题")

# ═══════════════════════════════ F CHANGELOG ═══════════════════════════════
print("\n[F CHANGELOG 第一节]")
parts = re.split(r"^## ", CHANGELOG, flags=re.M)
top = parts[1] if len(parts) > 1 else ""
paras = [p.strip() for p in top.split("\n\n")[1:] if p.strip()]
check(paras and paras[0].startswith("一句话：") and len(paras) > 1 and paras[1].startswith("**升级须知**"),
      "先一句话，紧跟着「升级须知」（默认行为变了的、要用户动手的放最前面）", [p[:20] for p in paras[:2]])
order = ["新手", "体检", "面板", "隐私", "花费", "AstrBot 4.30", "修了", "测试"]


def blocks_of(sec):
    return re.findall(r"^- \*\*([^*]+)\*\*：", sec, re.M)


def fixed_ok(sec):
    """「修了」那一块：每条末尾带差距编号、不重复 → (过没过, 条数, 没带编号的 / 编号)"""
    fixed = sec.split("**修了**", 1)[-1].split("**测试**", 1)[0]
    ids_ = re.findall(r"groupadmin-(?:\d{2}|C\d)", fixed)
    fix_lines = [ln.strip() for ln in fixed.splitlines() if ln.strip().startswith("- ")]
    no_id = [ln[:30] for ln in fix_lines if not re.search(r"（groupadmin-(?:\d{2}|C\d)）$", ln)]
    return bool(fix_lines and not no_id and len(set(ids_)) == len(ids_) == len(fix_lines)), len(fix_lines), no_id[:3] or ids_


# 第一节：七.2「没有的块不写」—— 小版本（vX.Y.Z，Z > 0）只写有的块，有的按顺序；「测试」每次都写
blocks = blocks_of(top)
pos = [blocks.index(b) for b in order if b in blocks]
check("测试" in blocks and pos == sorted(pos),
      "第一节有的块按七.2 的顺序（新手、体检、面板、隐私、花费、AstrBot 4.30、修了、测试；没有的块不写），「测试」一定有", blocks)
if "修了" in blocks:
    ok_, n_, why_ = fixed_ok(top)
    check(ok_, f"第一节「修了」{n_} 条，每条末尾带差距编号（groupadmin-xx），编号不重复", why_)
# 最近一个中版本（vX.Y.0）那一节：这一轮改造的全貌，几块都在（统一做法六.5：原来只查第一节，发小版本以后挪到这里查）
minor = next((p for p in parts[1:] if re.match(r"v\d+\.\d+\.0（", p)), "")
mb = blocks_of(minor)
mpos = [mb.index(b) for b in order if b in mb]
check(minor and all(b in mb for b in order) and mpos == sorted(mpos),
      f"最近的中版本（{minor.splitlines()[0].strip() if minor else '没有'}）几块都在、按七.2 的顺序：新手、体检、面板、隐私、花费、AstrBot 4.30、修了、测试", mb)
ok_, n_, why_ = fixed_ok(minor)
check(ok_, f"那一节「修了」{n_} 条，每条末尾带差距编号（groupadmin-xx），编号不重复", why_)
check(not re.search(r"\d{6,}", CHANGELOG), "CHANGELOG 里没有 6 位以上的数字（不贴真实号码）")
check("{{" not in CHANGELOG and "{{" not in README, "没有没填的占位符")

# ═══════════════════════════════ G 打包、CI ═══════════════════════════════
print("\n[G .gitattributes、CI]")
ga = read(".gitattributes")
check(re.search(r"(?m)^\* text=auto\s*$", ga), ".gitattributes 原来的 text=auto 留着")
check(all(re.search(rf"(?m)^{re.escape(d)}\s+export-ignore\s*$", ga) for d in ("tests/", ".github/", "docs/")),
      "tests/ .github/ docs/ 都 export-ignore（市场下载包不带测试、CI、截图）")
ci = read(".github/workflows/test.yml")
check(ci and all(re.search(rf"(?m)^  {j}:\s*$", ci) for j in ("contract", "unit", "e2e", "family")),
      ".github/workflows/test.yml 在，有 contract / unit / e2e / family 四个任务")
master = ROOT.parent / "_fishkit" / "ci_test.yml"
if master.is_file():
    check(master.read_bytes() == (ROOT / ".github" / "workflows" / "test.yml").read_bytes(), "跟 _fishkit/ci_test.yml 逐字节一样（9 个仓库同一份）")
else:
    print("  [没测] 旁边没有 _fishkit 主副本（单独的插件仓库里正常）：不比对 ci_test.yml")

ok = sum(1 for c, _ in RES if c)
bad = [m for c, m in RES if not c]
print("\n" + "=" * 60 + f"\n  结果：{ok} 项过了" + (f"，{len(bad)} 项没过" if bad else "，全过"))
for m in bad:
    print("    -", m)
print("=" * 60)
sys.exit(1 if bad else 0)
