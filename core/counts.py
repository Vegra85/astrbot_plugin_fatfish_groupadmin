# -*- coding: utf-8 -*-
"""今天拦下了几条：按天、按群、按原因记数，带最近 10 条（/说了算、面板「今天」用；差距 groupadmin-11 的数据部分）。不依赖 AstrBot。

- 原因六类：禁言 / 静音 / 安静 / 别接他 / 定时任务（静音中拦下的定时 / 后台任务）/ 别理他（群管让它别理的人，groupadmin-C3）；
  另记一个「放行」：静音中放行的定时 / 后台任务（默认只记不做，面板上看得到「本来会拦几个」）。
- 跨天（「今天」由调用方按 AstrBot 的时区算好给进来）清零；最近 10 条带时间，跨天也留着。
- 群用 masker.key（「g:」+ 12 个字母，调用方算好）当键，另存一个显示用的编号（群#k3fa）；人、原话调用方先打好码再给 ——
  这里存什么就是什么，存档、面板里不会有原号原名。
- 内存有上限：最多记 GROUPS_MAX 个群，超了删最久没动的。
- 每个群另记自己的最近 10 条（面板群列表「点开看最近 10 条原因」，groupadmin-11）：跨天也留着；只给最近动过的 GRP_MAX 个群记，
  超了删最久没动的那个群（老存档没有这一项 = 空的，面板退回从全局的最近 10 条里挑）。
整个存成一个 dict（main.py 放进 state.json 的 counts 一节）。
"""

from collections import deque

REASONS = ("禁言", "静音", "安静", "别接他", "定时任务", "别理他")
LET = "放行"
RECENT_MAX = 10
GROUPS_MAX = 500
GRP_MAX = 50  # 每个群自己的最近 10 条：最多给这么多个群记（state.json 别太大）
_GRP_KEYS = ("t", "why", "who", "said", "from")  # 每个群自己的那份不重复存群键和编号


def reason_of(why, tag=""):
    """拦的原因 → 记哪一类（认不出 → ''）：「被禁言」「被禁言（发送前）」→ 禁言；tag=task（静音中拦下的定时 / 后台任务）→ 定时任务"""
    if tag == "task":
        return "定时任务"
    w = str(why or "").split("（", 1)[0].strip()
    if w in ("被禁言", "禁言"):
        return "禁言"
    return w if w in REASONS else ""


def _int(v):
    try:
        return max(0, int(v))
    except (TypeError, ValueError):
        return 0


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


class BlockCounts:
    def __init__(self, data=None, cap=GROUPS_MAX):
        d = data if isinstance(data, dict) else {}
        self.cap = max(1, int(cap))
        self.day = str(d.get("day") or "")
        self.by = {}
        by = d.get("by") if isinstance(d.get("by"), dict) else {}
        for k, r in by.items():
            if not isinstance(r, dict):
                continue
            n = r.get("n") if isinstance(r.get("n"), dict) else {}
            self.by[str(k)] = {
                "show": str(r.get("show") or ""),
                "n": {x: _int(n.get(x)) for x in REASONS if _int(n.get(x))},
                "let": _int(r.get("let")),
                "t": _num(r.get("t")),
            }
        rec = d.get("recent") if isinstance(d.get("recent"), list) else []
        self.recent = deque([dict(x) for x in rec if isinstance(x, dict)], maxlen=RECENT_MAX)
        self.grp = {}  # 群 → 这个群自己的最近 RECENT_MAX 条（老的在前）
        grp = d.get("grp") if isinstance(d.get("grp"), dict) else {}
        for k, lst in list(grp.items())[-GRP_MAX:]:
            if isinstance(lst, list):
                q = deque([{x: e.get(x) for x in _GRP_KEYS} for e in lst if isinstance(e, dict)], maxlen=RECENT_MAX)
                if q:
                    self.grp[str(k)] = q
        self.dirty = False

    def roll(self, day):
        """换天了 → 清零（最近 10 条留着）→ 换了没有"""
        day = str(day or "")
        if not day or day == self.day:
            return False
        self.day, self.by = day, {}
        self.dirty = True
        return True

    def _row(self, key, show, t):
        r = self.by.get(key)
        if r is None:
            r = self.by[key] = {"show": str(show or ""), "n": {}, "let": 0, "t": float(t)}
            if len(self.by) > self.cap:  # 超了删最久没动的（刚加的这个不删）
                for k in sorted((k for k in self.by if k != key), key=lambda k: self.by[k]["t"])[: len(self.by) - self.cap]:
                    self.by.pop(k, None)
        elif show and not r.get("show"):
            r["show"] = str(show)
        r["t"] = float(t)
        return r

    def _note(self, key, show, why, t, who, said, origin):
        e = {"t": int(t), "g": key, "show": str(show or ""), "why": why, "who": str(who or "")[:40],
             "said": str(said or "")[:40], "from": str(origin or "")[:20]}
        self.recent.append(e)
        q = self.grp.pop(key, None)  # 拿出来再放回去：dict 的顺序 = 最近动过的在后
        if q is None:
            q = deque(maxlen=RECENT_MAX)
        q.append({x: e[x] for x in _GRP_KEYS})
        self.grp[key] = q
        while len(self.grp) > GRP_MAX:  # 超了删最久没动的那个群
            self.grp.pop(next(iter(self.grp)), None)

    def group_recent(self, key):
        """这个群自己的最近几条（新的在前，最多 10 条）；这个群没单独记过（老存档）→ 从全局的最近 10 条里挑"""
        q = self.grp.get(str(key))
        if q:
            return [dict(x, g=str(key)) for x in reversed(q)]
        return self.recent_of(str(key))

    def add(self, key, reason, day, t, show="", who="", said="", origin=""):
        """记一条拦下的 → True = 记上了（原因认不出、没给群 → False，什么都不动）"""
        if reason not in REASONS or not key:
            return False
        self.roll(day)
        r = self._row(str(key), show, t)
        r["n"][reason] = r["n"].get(reason, 0) + 1
        self._note(str(key), show, reason, t, who, said, origin)
        self.dirty = True
        return True

    def add_let(self, key, day, t, show="", who="", said="", origin=""):
        """静音中放行了一个定时 / 后台任务（只记不做）→ True = 记上了"""
        if not key:
            return False
        self.roll(day)
        r = self._row(str(key), show, t)
        r["let"] += 1
        self._note(str(key), show, LET, t, who, said, origin)
        self.dirty = True
        return True

    def today(self, key, day):
        """这个群今天各类拦了几条 → {原因: 条数}（没有 = {}）"""
        if str(day or "") != self.day:
            return {}
        r = self.by.get(str(key)) or {}
        return {x: n for x, n in (r.get("n") or {}).items() if n}

    def let_today(self, key, day):
        if str(day or "") != self.day:
            return 0
        return int((self.by.get(str(key)) or {}).get("let") or 0)

    def total(self, day):
        """今天所有群加起来 → {原因: 条数, "放行": 个数}"""
        out = {}
        if str(day or "") != self.day:
            return out
        for r in self.by.values():
            for x, n in (r.get("n") or {}).items():
                out[x] = out.get(x, 0) + n
            if r.get("let"):
                out[LET] = out.get(LET, 0) + r["let"]
        return out

    def line(self, key, day, skip=()):
        """/说了算 里那一行：「今天拦下：安静 12 条、别接他 3 条」（+「；静音中放行了 2 个定时 / 后台任务」）；都没有 → ''。
        skip：不写的那几类（群里给普通群友看时不写「别理他」：被针对的人不收任何提示，C3）"""
        n = self.today(key, day)
        let = self.let_today(key, day)
        parts = [f"{x} {n[x]} 条" for x in REASONS if n.get(x) and x not in (skip or ())]
        if not parts and not let:
            return ""
        s = "今天拦下：" + ("、".join(parts) if parts else "没有")
        if let:
            s += f"；静音中放行了 {let} 个定时 / 后台任务（只记一笔，没拦）"
        return s

    def recent_of(self, key=None):
        """最近的几条（新的在前）；给了 key 只要这个群的"""
        return [dict(x) for x in reversed(self.recent) if key is None or x.get("g") == key]

    def dump(self):
        return {"day": self.day, "by": {k: dict(v, n=dict(v["n"])) for k, v in self.by.items()}, "recent": list(self.recent),
                "grp": {k: list(v) for k, v in self.grp.items()}}
