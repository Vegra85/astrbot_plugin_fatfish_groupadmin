# -*- coding: utf-8 -*-
"""各个群现在的状态：安静 / 静音（群管说的）、QQ 禁言（QQ 那边的事实）、群友的「别接我的话」、群管让它别理的人。不依赖 AstrBot。

都带到点时间：读的时候过了点就当没有（不靠后台准时清，重启、卡了一会儿都不会多关它）；后台定时清掉过期的、记一笔。
只有一样不带到点时间：常驻档（groupadmin-06，每个群的 groups[群]["base"]）—— 群主 / AstrBot 管理员用「/说了算 常驻 安静|静音」
设的「这个群以后只回 @」，接在临时层下面（chain 合成一层，until 当无穷大、resident=True），只有「/说了算 常驻 取消」撤得掉；
「可以说话了」、/说了算 解除、面板「解除」只撤临时层，到点清理也不清它。老存档没有 base = 没有常驻档（不用迁移）。
群管让它别理某个群友（groupadmin-C3）：单独一张表 ignore，键是「群|QQ」，带到点时间和设的人的身份（谁设的谁撤，身份高的也能撤）。
层记录、「别接我的话」、别理他、常驻档里另存 mid（触发它的那条消息的 message_id，给以后「撤回就撤销」留的口子；现在不用、不显示）。
整个存成一个 dict，main.py 负责写进 plugin_data。
「所有群」那一层（v0.3.0，面板「这一阵」设的「所有群安静 / 静音 N 小时」）不存在这里：main.py 存在 fishkit 的 Holds 里，
构造时传 all_layer（now → 那一层 / None）进来。mode() 取「这个群自己的」和「所有群」里更严的（一样严取管得更久的）；
它按面板的身份（AstrBot 管理员）算：群主、群管理员在群里改不松、撤不掉（put_mode → denied / kept，clear_mode → denied）。
"""

import time
from collections import deque

WHOLE_BAN_MAX = 24 * 3600  # 全员禁言没有时长：最多当它禁 24 小时（解禁通知漏了也不会一直不说话）
UNKNOWN_BAN_SEC = 600  # 禁言通知没带时长、也没查到到几点：先当它禁 10 分钟，到时候再查（不按 30 天算）
SYNC_DRIFT = 90  # 查到的禁言到点时间跟记的差这么多秒以上才改
LOG_MAX = 60
MODE_NAME = {"quiet": "安静", "mute": "静音"}
STRICT = {"quiet": 1, "mute": 2}  # 静音比安静严
RANK = {"群管理员": 1, "群主": 2, "AstrBot 管理员": 3}  # 身份高低：群主设的，群管理员撤不掉
INF = float("inf")  # 常驻层的「到点时间」：不会自己到点（只在内存里合成，不写进存档）


def rank_of(rec):
    """这一层是什么身份的人设的（老存档没记 rank：按身份名算）"""
    try:
        r = int(rec.get("rank") or 0)
    except (TypeError, ValueError):
        r = 0
    return r or RANK.get(str(rec.get("role") or ""), 1)


def _num(v, d=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return d


def _with_mid(rec, mid):
    """触发它的那条消息的 message_id（给以后「撤回就撤销」用）：有才记，没有不多一个空字段"""
    if mid:
        rec["mid"] = str(mid)[:64]
    return rec


class GroupStore:
    def __init__(self, data=None, clock=time.time, all_layer=None):
        d = data if isinstance(data, dict) else {}
        self.clock = clock
        self.all_layer = all_layer  # callable(now) → 「所有群」那一层（{"mode", "until", "rank", "role", "name", "by", "all": True}）/ None
        self.groups = d.get("groups") if isinstance(d.get("groups"), dict) else {}
        self.hush = d.get("hush") if isinstance(d.get("hush"), dict) else {}
        self.ignore = d.get("ignore") if isinstance(d.get("ignore"), dict) else {}  # 群管让它别理的人（老存档没有 = 空）
        self.log = deque(
            [x for x in (d.get("log") or []) if isinstance(x, dict)], maxlen=LOG_MAX
        )
        self.dirty = False

    def dump(self):
        return {"groups": self.groups, "hush": self.hush, "ignore": self.ignore, "log": list(self.log)}

    def _g(self, gk):
        g = self.groups.get(gk)
        if not isinstance(g, dict):
            g = self.groups[gk] = {}
        return g

    def note(self, text, gk="", now=None):
        self.log.append({"t": int(now if now is not None else self.clock()), "g": str(gk), "text": str(text)[:200]})
        self.dirty = True

    # ───────── 安静 / 静音（群管说的；分高低）─────────
    # 一个群的安静 / 静音是一摞：最上面是后加的。身份低的人（群管理员）只能在身份高的人（群主 / AstrBot 管理员）
    # 设的那层上面往严了加；他撤 / 到点了 → 回到下面那层。身份够的人设的会把他能管的那几层整个换掉。
    # 最底下可能还有一层常驻档（base，不带到点时间）：不在 prev 链里，chain 的时候合成一层接在最下面。
    def temp_chain(self, gk, now=None):
        """这个群还在生效的临时层（从上往下；不含常驻档）"""
        now = self.clock() if now is None else now
        out, m, n = [], (self.groups.get(gk) or {}).get("mode"), 0
        while isinstance(m, dict) and n < 10:
            if m.get("mode") in MODE_NAME and not m.get("resident") and _num(m.get("until")) > now:
                out.append(m)
            m, n = m.get("prev"), n + 1
        return out

    def resident(self, gk):
        """常驻档 → 合成好的一层（until = 无穷大、resident=True；不是存档里那个 dict）；没有 → None"""
        g = self.groups.get(gk)
        b = g.get("base") if isinstance(g, dict) else None
        if not isinstance(b, dict) or b.get("mode") not in MODE_NAME:
            return None
        return dict(b, until=INF, resident=True)

    def chain(self, gk, now=None):
        """这个群还在生效的那几层（从上往下）：临时层，最下面接上常驻档（有的话）"""
        out = self.temp_chain(gk, now)
        r = self.resident(gk)
        if r is not None:
            out.append(r)
        return out

    def all_mode(self, now=None):
        """「所有群」那一层（面板「这一阵」设的）→ 那一层（带 all=True）/ None。all_layer 出错当没有"""
        now = self.clock() if now is None else now
        try:
            a = self.all_layer(now) if callable(self.all_layer) else None
        except Exception:  # noqa: BLE001
            a = None
        if not isinstance(a, dict) or a.get("mode") not in MODE_NAME or _num(a.get("until")) <= now:
            return None
        return dict(a, all=True)

    def own_mode(self, gk, now=None):
        """只看这个群自己的（不算「所有群」那层）"""
        c = self.chain(gk, now)
        return c[0] if c else None

    def mode(self, gk, now=None):
        """这个群现在的安静 / 静音：这个群自己的（最上面还在生效的那层；临时层都过了点 → 常驻档）和「所有群」那层里更严的
        （一样严：取管得更久的；常驻档算最久）。都没有 = None"""
        now = self.clock() if now is None else now
        own = self.own_mode(gk, now)
        al = self.all_mode(now)
        if al is None or (gk == "*"):
            return own
        if own is None:
            return al
        so, sa = STRICT[own["mode"]], STRICT[al["mode"]]
        if sa > so or (sa == so and not own.get("resident") and _num(al.get("until")) > _num(own.get("until"))):
            return al
        return own

    def put_mode(self, gk, mode, until, rank, by="", name="", role="", said="", now=None, mid=""):
        """群管让它安静 / 静音 → {"how": set（换掉）/ stack（加在上面）/ kept（下面那层本来就更严或一样、管得更久）/
        denied（想改松，改不了）, "rec": 新的那层, "base": 比他身份高的那层, "resident": 常驻档（到点以后回到它；没有 = None）,
        "under": 把这一层夹短了 / 判成 kept 的那层常驻档（没有 = None）}。
        比他身份高的那层是常驻档时：新的这层不指向它（prev 链里不放常驻档，不然 chain 里会出现两次）。
        常驻档身份比他高、又比这一句严（群主常驻静音，上面压着群主自己的临时安静，群管理员再说「安静一小时」）：比他身份高的
        那几层临时层到点以后就轮到常驻档 —— 他这一层最多管到那时候，不然到点以后压在常驻档上面的是他那层松的，等于身份低的人
        把常驻档改松了（KS2）。夹短以后跟 base 一样严、又不比它久 → kept"""
        now = self.clock() if now is None else now
        c = self.chain(gk, now)
        base = next((r for r in c if rank_of(r) > rank), None)
        res = self.resident(gk)
        al = self.all_mode(now)
        if al is not None and rank_of(al) > rank:  # 「所有群」那层（面板设的，按 AstrBot 管理员算）：他改不松
            if STRICT[mode] < STRICT[al["mode"]]:
                return {"how": "denied", "rec": None, "base": al, "resident": res, "under": None}
            if STRICT[mode] == STRICT[al["mode"]] and float(until) <= _num(al.get("until")):
                return {"how": "kept", "rec": None, "base": al, "resident": res, "under": None}
        rec = _with_mid({
            "mode": mode, "until": float(until), "rank": int(rank), "by": str(by), "name": str(name)[:24],
            "role": str(role), "said": str(said)[:60], "t": float(now),
        }, mid)
        if base is None:
            self._g(gk)["mode"] = rec
            self.dirty = True
            return {"how": "set", "rec": rec, "base": None, "resident": res, "under": None}
        if STRICT[mode] < STRICT[base["mode"]]:
            return {"how": "denied", "rec": None, "base": base, "resident": res, "under": None}
        under = None
        if (res is not None and not base.get("resident") and rank_of(res) > rank
                and STRICT[mode] < STRICT.get(res.get("mode"), 0)):
            cap = max([_num(r.get("until")) for r in c if not r.get("resident") and rank_of(r) > rank] or [float(now)])
            if float(until) > cap:
                until, under = cap, res
                rec["until"] = float(cap)
        if STRICT[mode] == STRICT[base["mode"]] and float(until) <= _num(base.get("until")):
            return {"how": "kept", "rec": None, "base": base, "resident": res, "under": under}
        if not base.get("resident"):
            rec["prev"] = base
        self._g(gk)["mode"] = rec
        self.dirty = True
        return {"how": "stack", "rec": rec, "base": base, "resident": res, "under": under}

    def clear_mode(self, gk, rank=99, now=None):
        """撤掉他能撤的那几层（只撤临时层：常驻档只有 clear_base 撤得掉）→ {"how": none（本来就没有）/
        resident（只剩常驻档：「可以说话了」撤不掉它）/ denied（最上面那层身份比他高）/ cleared（全撤了）/
        partial（撤了上面的，回到身份比他高的那层或者常驻档）, "old": 原来最上面那层, "now": 撤完以后生效的那层}。
        「所有群」那层不在这里撤（面板「这一阵」的撤销）：这个群自己没有、只有它 → 身份比它低 denied，面板 all；
        撤了这个群自己的、它还在 → partial（now = 它）"""
        now = self.clock() if now is None else now
        r = self._clear_own(gk, rank, now)
        al = self.all_mode(now)
        if al is None or gk == "*":
            return r
        if r["how"] == "none":
            return {"how": "denied" if rank_of(al) > rank else "all", "old": al, "now": al}
        if r["how"] in ("cleared", "partial"):
            return dict(r, how="partial", now=self.mode(gk, now))
        return r

    def _clear_own(self, gk, rank, now):
        c = self.chain(gk, now)
        g = self.groups.get(gk)
        if not c or c[0].get("resident"):
            if isinstance(g, dict) and g.pop("mode", None) is not None:  # 过了点的临时层残留：顺手清掉
                self.dirty = True
            if not c:
                return {"how": "none", "old": None, "now": None}
            return {"how": "resident", "old": c[0], "now": c[0]}
        if rank_of(c[0]) > rank:
            return {"how": "denied", "old": c[0], "now": c[0]}
        rest = next((r for r in c if r.get("resident") or rank_of(r) > rank), None)
        g = self._g(gk)
        if rest is None or rest.get("resident"):
            g.pop("mode", None)
        else:
            g["mode"] = rest
        self.dirty = True
        return {"how": "partial" if rest else "cleared", "old": c[0], "now": rest}

    # ───────── 常驻档（groupadmin-06：不带到点时间，只认 /说了算 常驻）─────────
    def put_base(self, gk, mode, rank, by="", name="", role="", said="", now=None, mid=""):
        """设常驻档 → {"how": set（新设）/ replaced（换掉身份不比他高的人设的）/ same（本来就是这一档，不动）/
        denied（身份比他高的人设的，改不了：往严了、往松了都不行，常驻档只有一份）, "rec": 合成好的新一层 / None, "old": 原来那层 / None}"""
        now = self.clock() if now is None else now
        old = self.resident(gk)
        if old is not None and rank_of(old) > rank:
            return {"how": "denied", "rec": None, "old": old}
        if old is not None and old.get("mode") == mode and rank_of(old) >= rank:
            return {"how": "same", "rec": None, "old": old}
        rec = _with_mid({
            "mode": mode, "rank": int(rank), "by": str(by), "name": str(name)[:24], "role": str(role),
            "said": str(said)[:60], "t": float(now),
        }, mid)
        self._g(gk)["base"] = rec
        self.dirty = True
        return {"how": "replaced" if old is not None else "set", "rec": dict(rec, until=INF, resident=True), "old": old}

    def clear_base(self, gk, rank=99):
        """撤常驻档 → {"how": none（本来就没有）/ denied（身份比他高的人设的）/ cleared, "old": 原来那层 / None}"""
        old = self.resident(gk)
        g = self.groups.get(gk)
        if old is None:
            if isinstance(g, dict) and g.pop("base", None) is not None:  # 写坏了的残留
                self.dirty = True
            return {"how": "none", "old": None}
        if rank_of(old) > rank:
            return {"how": "denied", "old": old}
        g.pop("base", None)
        if not g:
            self.groups.pop(gk, None)
        self.dirty = True
        return {"how": "cleared", "old": old}

    # ───────── QQ 禁言（QQ 那边的事实）─────────
    def ban(self, gk, now=None):
        """这个群它现在被禁言着吗 → {"self_until", "all", ...}（没有 = None）
        它自己被禁言（有时长）和全员禁言（没有时长、等解除）分开记：解了全员禁言，它自己的禁言还在"""
        now = self.clock() if now is None else now
        b = (self.groups.get(gk) or {}).get("ban")
        if not isinstance(b, dict):
            return None
        mine = _num(b.get("self_until")) > now
        whole = bool(b.get("all")) and now - _num(b.get("all_t")) < WHOLE_BAN_MAX
        if not (mine or whole):
            return None
        return dict(b, mine=mine, whole=whole)

    def ban_until(self, gk, now=None):
        """禁言到几点（全员禁言 = -1，不知道几点）；没禁言 = 0"""
        b = self.ban(gk, now)
        if not b:
            return 0.0
        if b["whole"]:
            return -1.0
        return _num(b.get("self_until"))

    def set_ban(self, gk, whole, until=0.0, by="", now=None):
        now = self.clock() if now is None else now
        g = self._g(gk)
        b = g.get("ban") if isinstance(g.get("ban"), dict) else {}
        if whole:
            b["all"], b["all_t"] = True, float(now)
        else:
            b["self_until"] = float(until)
        b["by"], b["t"] = str(by or ""), float(now)
        g["ban"] = b
        self.dirty = True
        return b

    def lift_ban(self, gk, whole=None, now=None):
        """解禁：whole=True 只解全员 / False 只解它自己 / None 都解 → 解之前是不是禁着的"""
        now = self.clock() if now is None else now
        was = self.ban(gk, now)
        g = self.groups.get(gk)
        if not isinstance(g, dict) or not isinstance(g.get("ban"), dict):
            return False
        b = g["ban"]
        if whole in (True, None):
            b["all"] = False
        if whole in (False, None):
            b["self_until"] = 0.0
        if not self.ban(gk, now):
            g.pop("ban", None)
            if was:
                g["ban_last"] = {"t": _num(was.get("t")), "lifted": float(now), "whole": bool(was.get("whole"))}
        self.dirty = True
        return bool(was)

    def sync_ban(self, gk, shut_until, whole_shut=None, my_role="", now=None):
        """拿 QQ 查到的禁言状态对一下（漏收了禁言 / 解禁通知也能对上）→ 改了什么 [说明]
        shut_until：它自己被禁言到几点（get_group_member_info 的 shut_up_timestamp；0 = 没被禁言；None = 没查到）
        whole_shut：这个群是不是在全员禁言（None = 没查到，不动）；它是群主 / 管理时全员禁言管不到它"""
        now = self.clock() if now is None else now
        out = []
        cur = self.ban(gk, now) or {}
        if shut_until is not None:
            shut = _num(shut_until)
            if shut > now:
                if not cur.get("mine") or abs(_num(cur.get("self_until")) - shut) > SYNC_DRIFT:
                    self.set_ban(gk, False, shut, "", now)
                    out.append(("self_on", shut))
            elif cur.get("mine"):
                self.lift_ban(gk, whole=False, now=now)
                out.append(("self_off", 0))
        if whole_shut is not None:
            whole = bool(whole_shut) and str(my_role or "") not in ("owner", "admin")
            if whole and not cur.get("whole"):
                self.set_ban(gk, True, 0, "", now)
                out.append(("all_on", 0))
            elif not whole and cur.get("whole"):
                self.lift_ban(gk, whole=True, now=now)
                out.append(("all_off", 0))
        return out

    def banned_groups(self, now=None):
        """记着在禁言的群（定时查这几个对不对）"""
        now = self.clock() if now is None else now
        return [gk for gk in list(self.groups) if self.ban(gk, now)]

    def ban_last(self, gk):
        b = (self.groups.get(gk) or {}).get("ban_last")
        return b if isinstance(b, dict) else None

    # ───────── 群友的「别接我的话」─────────
    @staticmethod
    def _hk(gk, uid):
        return f"{gk}|{uid}"

    def hushed(self, gk, uid, now=None):
        now = self.clock() if now is None else now
        h = self.hush.get(self._hk(gk, uid))
        if isinstance(h, dict) and _num(h.get("until")) > now:
            return h
        return None

    def set_hush(self, gk, uid, until, name="", said="", now=None, mid=""):
        now = self.clock() if now is None else now
        rec = _with_mid({"until": float(until), "name": str(name)[:24], "said": str(said)[:60], "t": float(now)}, mid)
        self.hush[self._hk(gk, uid)] = rec
        self.dirty = True
        return rec

    def clear_hush(self, gk, uid):
        old = self.hush.pop(self._hk(gk, uid), None)
        if old is not None:
            self.dirty = True
        return old

    def hushed_in(self, gk, now=None):
        """这个群里现在说过「别接我的话」的人 → [(QQ, 记录)]（先说的在前）"""
        now = self.clock() if now is None else now
        out = []
        for k, h in self.hush.items():
            g, _, uid = k.rpartition("|")
            if g == gk and isinstance(h, dict) and _num(h.get("until")) > now:
                out.append((uid, h))
        out.sort(key=lambda x: _num(x[1].get("t")))
        return out

    # ───────── 群管让它别理某个群友（groupadmin-C3）─────────
    # 跟「别接我的话」分开存（那个是他自己说的、只管没 @ 它的话；这个是群管说的，@ 它、引用它的也不交给模型）。
    # 记 until、rank（设的人的身份高低）、by（设的人的 QQ）、by_name、role（设的人的身份名）、name（他的名字）、said、t、mid。
    # 谁设的谁撤：身份比设的人低的撤不掉、也改不了；身份够的人再设一遍 = 换掉（到点时间按新的）
    def ignored(self, gk, uid, now=None):
        """群管让它别理这个人（还没到点）→ 那条记录；没有 → None"""
        now = self.clock() if now is None else now
        h = self.ignore.get(self._hk(gk, uid))
        if isinstance(h, dict) and _num(h.get("until")) > now:
            return h
        return None

    def set_ignore(self, gk, uid, until, rank, by="", by_name="", role="", name="", said="", now=None, mid=""):
        """→ {"how": set（新设）/ replaced（换掉身份不比他高的人设的）/ kept（身份比他高的人设的，不动）, "rec", "old"}"""
        now = self.clock() if now is None else now
        old = self.ignored(gk, uid, now)
        if old is not None and rank_of(old) > rank:
            return {"how": "kept", "rec": None, "old": old}
        rec = _with_mid({
            "until": float(until), "rank": int(rank), "by": str(by), "by_name": str(by_name)[:24], "role": str(role),
            "name": str(name)[:24], "said": str(said)[:60], "t": float(now),
        }, mid)
        self.ignore[self._hk(gk, uid)] = rec
        self.dirty = True
        return {"how": "replaced" if old is not None else "set", "rec": rec, "old": old}

    def clear_ignore(self, gk, uid, rank=99, now=None):
        """撤「别理他」→ {"how": none（本来就没有）/ denied（身份比他高的人设的）/ cleared, "old"}"""
        now = self.clock() if now is None else now
        k = self._hk(gk, uid)
        old = self.ignored(gk, uid, now)
        if old is None:
            if self.ignore.pop(k, None) is not None:  # 过了点的残留
                self.dirty = True
            return {"how": "none", "old": None}
        if rank_of(old) > rank:
            return {"how": "denied", "old": old}
        self.ignore.pop(k, None)
        self.dirty = True
        return {"how": "cleared", "old": old}

    def ignored_in(self, gk, now=None):
        """这个群里群管让它别理的人 → [(QQ, 记录)]（先设的在前）"""
        now = self.clock() if now is None else now
        out = []
        for k, h in self.ignore.items():
            g, _, uid = k.rpartition("|")
            if g == gk and isinstance(h, dict) and _num(h.get("until")) > now:
                out.append((uid, h))
        out.sort(key=lambda x: _num(x[1].get("t")))
        return out

    # ───────── 到点清掉 ─────────
    def expire(self, now=None):
        """清掉过了点的 → [(哪种, 群, 详情)]，给日志和面板用。常驻档不清（不会到点），只剩常驻档的群也不删"""
        now = self.clock() if now is None else now
        out = []
        for gk, g in list(self.groups.items()):
            if not isinstance(g, dict):
                self.groups.pop(gk, None)
                continue
            m = g.get("mode")
            if isinstance(m, dict) and _num(m.get("until")) <= now:
                rest = self.temp_chain(gk, now)
                res = self.resident(gk)
                if rest:  # 上面那层到点了：回到下面身份高的人设的那层
                    g["mode"] = rest[0]
                    out.append(("mode_back", gk, dict(m, back=rest[0])))
                else:
                    g.pop("mode", None)
                    if res is not None:  # 临时层都到点了：回到常驻档
                        out.append(("mode_back", gk, dict(m, back=res)))
                    else:
                        out.append(("mode", gk, m))
            b = g.get("ban")
            if isinstance(b, dict) and not self.ban(gk, now):
                g.pop("ban", None)
                g["ban_last"] = {"t": _num(b.get("t")), "lifted": float(now), "whole": bool(b.get("all"))}
                out.append(("ban", gk, b))
            bl = g.get("ban_last")
            if isinstance(bl, dict) and now - _num(bl.get("lifted")) > 86400:
                g.pop("ban_last", None)  # 一天前解的禁言不用再提
            if not any(k in g for k in ("mode", "ban", "ban_last", "base")):
                self.groups.pop(gk, None)
        for k, h in list(self.hush.items()):
            if not isinstance(h, dict) or _num(h.get("until")) <= now:
                self.hush.pop(k, None)
                gk, _, uid = k.rpartition("|")
                out.append(("hush", gk, dict(h if isinstance(h, dict) else {}, uid=uid)))
        for k, h in list(self.ignore.items()):
            if not isinstance(h, dict) or _num(h.get("until")) <= now:
                self.ignore.pop(k, None)
                gk, _, uid = k.rpartition("|")
                out.append(("ignore", gk, dict(h if isinstance(h, dict) else {}, uid=uid)))
        if out:
            self.dirty = True
        return out

    def groups_with_state(self, now=None):
        """有状态的群（安静 / 静音 / 常驻档 / 禁言 / 有人说了别接他 / 群管让它别理谁）→ [群]"""
        now = self.clock() if now is None else now
        gs = {gk for gk in self.groups if gk != "*" and (self.own_mode(gk, now) or self.ban(gk, now))}
        gs |= {k.rpartition("|")[0] for k, h in self.hush.items() if isinstance(h, dict) and _num(h.get("until")) > now}
        gs |= {k.rpartition("|")[0] for k, h in self.ignore.items() if isinstance(h, dict) and _num(h.get("until")) > now}
        return sorted(gs)
