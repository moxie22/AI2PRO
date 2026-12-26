# -*- coding: utf-8 -*-
"""围棋对战房间服务：全部状态驻留内存，不落库、不建常驻线程。

席位：对战 2 个，排队 10 个。两个对战席位都准备后开局；
准备时获得 10 秒保护期，保护期内不可被排队席位踢走，10 秒后可再次准备刷新保护。
认输触发嘲讽特效，6 秒后重开棋局并清空对战席位，由排队席位补位。
"""
import hashlib
import json
import os
import threading
import time
from http.server import ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from common import ServiceHandler, SERVICE_BIND, call_model, load_config
from go_agent_prompt import (
    AGENT_ID as GO_AGENT_ID, board_description, assemble_go, parse_advice, default_go_agent,
)

GO_PORT = int(os.environ.get("GO_PORT", "8106"))

SIZE = 19
QUEUE_MAX = 10
PROTECT_SEC = 10
REOPEN_SEC = 6
SEEN_TTL = 60
ADVICE_MIN_INTERVAL = 3
TAUNT_POOL = [
    "这手棋有点意思啊",
    "别犹豫了，落子吧",
    "承让承让",
    "看我怎么围你",
    "手速跟得上吗",
    "这局稳了",
]

AVATARS = [
    ("🦊", "#f97316"), ("🐼", "#64748b"), ("🐯", "#eab308"), ("🐸", "#22c55e"),
    ("🦄", "#a855f7"), ("🐙", "#ec4899"), ("🦉", "#78716c"), ("🐳", "#0ea5e9"),
    ("🦁", "#f59e0b"), ("🐺", "#6366f1"), ("🐢", "#14b8a6"), ("🦋", "#8b5cf6"),
]

LOCK = threading.RLock()
_ADVICE_LAST = {}
_ADVICE_BUSY = set()
STATE = {
    "seats": [None, None],
    "queue": [],
    "board": None,
    "turn": 1,
    "moves": 0,
    "captures": {1: 0, 2: 0},
    "last_move": None,
    "ko": None,
    "phase": "waiting",
    "winner": 0,
    "reason": "",
    "reopen_at": 0,
    "events": [],
    "seq": 0,
}


def avatar_of(uid):
    h = int(hashlib.sha1(str(uid).encode("utf-8")).hexdigest()[:8], 16)
    return AVATARS[h % len(AVATARS)]


def make_player(uid, avatar=None):
    emo, color = avatar_of(uid)
    return {
        "uid": str(uid),
        "avatar": str(avatar or emo),
        "color_hex": color,
        "ready": False,
        "protected_until": 0,
        "seen": time.time(),
    }


def public_player(p, now):
    if not p:
        return None
    return {
        "uid": p["uid"],
        "avatar": p["avatar"],
        "color_hex": p["color_hex"],
        "ready": p["ready"],
        "protected_in": max(0, p["protected_until"] - now),
    }


def push_event(kind, text="", actor="", target=""):
    STATE["seq"] += 1
    STATE["events"].append({
        "seq": STATE["seq"],
        "kind": kind,
        "text": text,
        "actor": actor,
        "target": target,
        "at": int(time.time()),
    })
    if len(STATE["events"]) > 60:
        STATE["events"] = STATE["events"][-60:]


def new_board():
    return [[0] * SIZE for _ in range(SIZE)]


def reset_board():
    STATE["board"] = None
    STATE["turn"] = 1
    STATE["moves"] = 0
    STATE["captures"] = {1: 0, 2: 0}
    STATE["last_move"] = None
    STATE["ko"] = None
    STATE["winner"] = 0
    STATE["reason"] = ""
    STATE["reopen_at"] = 0


def reopen_if_due(now):
    if not STATE["reopen_at"] or now < STATE["reopen_at"]:
        return False
    STATE["seats"] = [None, None]
    STATE["queue"] = STATE["queue"][:QUEUE_MAX]
    reset_board()
    STATE["phase"] = "waiting"
    for i in range(2):
        if STATE["queue"]:
            STATE["seats"][i] = STATE["queue"].pop(0)
    push_event("reopen", "棋局重开，等待双方准备")
    return True


def touch_seen(uid, now):
    for p in STATE["seats"]:
        if p and p["uid"] == uid:
            p["seen"] = now
            return
    for p in STATE["queue"]:
        if p["uid"] == uid:
            p["seen"] = now
            return


def sweep_offline(now):
    changed = False
    for i, p in enumerate(STATE["seats"]):
        if p and now - p["seen"] > SEEN_TTL:
            STATE["seats"][i] = None
            changed = True
    keep = []
    for p in STATE["queue"]:
        if now - p["seen"] <= SEEN_TTL:
            keep.append(p)
        else:
            changed = True
    STATE["queue"] = keep
    if STATE["phase"] == "playing" and any(p is None for p in STATE["seats"]):
        STATE["phase"] = "finished"
        STATE["winner"] = 1 if STATE["seats"][0] else 2
        STATE["reason"] = "offline"
        STATE["reopen_at"] = now + REOPEN_SEC
        push_event("finish", "对手离线，本局结束")
        changed = True
    if changed:
        refill_seats()
    return changed


def refill_seats():
    for i, p in enumerate(STATE["seats"]):
        if p is None and STATE["queue"]:
            STATE["seats"][i] = STATE["queue"].pop(0)
            push_event("seat", "排队玩家补位", actor=STATE["seats"][i]["uid"])


def start_if_ready():
    a, b = STATE["seats"]
    if a and b and a["ready"] and b["ready"]:
        STATE["board"] = new_board()
        STATE["turn"] = 1
        STATE["moves"] = 0
        STATE["captures"] = {1: 0, 2: 0}
        STATE["last_move"] = None
        STATE["ko"] = None
        STATE["phase"] = "playing"
        STATE["winner"] = 0
        STATE["reason"] = ""
        STATE["reopen_at"] = 0
        push_event("start", "双方已准备，对局开始")


def neighbors(x, y):
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        nx, ny = x + dx, y + dy
        if 0 <= nx < SIZE and 0 <= ny < SIZE:
            yield nx, ny


def group_and_liberties(board, x, y):
    color = board[y][x]
    stones = {(x, y)}
    libs = set()
    stack = [(x, y)]
    while stack:
        cx, cy = stack.pop()
        for nx, ny in neighbors(cx, cy):
            v = board[ny][nx]
            if v == 0:
                libs.add((nx, ny))
            elif v == color and (nx, ny) not in stones:
                stones.add((nx, ny))
                stack.append((nx, ny))
    return stones, libs


def place_stone(x, y):
    """落子并提子；返回 (ok, message, captured_count)。"""
    board = STATE["board"]
    if board is None or STATE["phase"] != "playing":
        return False, "当前不在对局中", 0
    if not (0 <= x < SIZE and 0 <= y < SIZE):
        return False, "坐标越界", 0
    if board[y][x] != 0:
        return False, "此处已有棋子", 0
    if STATE["ko"] == (x, y):
        return False, "打劫禁着点", 0
    color = STATE["turn"]
    opp = 3 - color
    board[y][x] = color
    captured = set()
    for nx, ny in neighbors(x, y):
        if board[ny][nx] == opp:
            stones, libs = group_and_liberties(board, nx, ny)
            if not libs:
                captured |= stones
    for cx, cy in captured:
        board[cy][cx] = 0
    own, libs = group_and_liberties(board, x, y)
    if not libs:
        board[y][x] = 0
        for cx, cy in captured:
            board[cy][cx] = opp
        return False, "禁着点", 0
    STATE["captures"][color] += len(captured)
    STATE["ko"] = next(iter(captured)) if len(captured) == 1 and len(own) == 1 else None
    STATE["last_move"] = [x, y]
    STATE["moves"] += 1
    STATE["turn"] = opp
    STATE["seq"] += 1
    return True, "", len(captured)


def snapshot(uid, since=0):
    now = time.time()
    reopen_if_due(now)
    sweep_offline(now)
    seats = STATE["seats"]
    queue = STATE["queue"]
    my_seat = next((i for i, p in enumerate(seats) if p and p["uid"] == uid), -1)
    my_queue = next((i for i, p in enumerate(queue) if p["uid"] == uid), -1)
    events = [e for e in STATE["events"] if e["seq"] > since]
    return {
        "ok": True,
        "phase": STATE["phase"],
        "size": SIZE,
        "queue_max": QUEUE_MAX,
        "protect_sec": PROTECT_SEC,
        "reopen_sec": REOPEN_SEC,
        "seats": [public_player(p, now) for p in seats],
        "queue": [public_player(p, now) for p in queue],
        "board": STATE["board"] if STATE["phase"] in ("playing", "finished") else None,
        "turn": STATE["turn"],
        "moves": STATE["moves"],
        "captures": STATE["captures"],
        "last_move": STATE["last_move"],
        "winner": STATE["winner"],
        "reason": STATE["reason"],
        "reopen_in": max(0, STATE["reopen_at"] - now) if STATE["reopen_at"] else 0,
        "my_seat": my_seat,
        "my_queue": my_queue,
        "seq": STATE["seq"],
        "events": events[-30:],
        "now": int(now),
    }


class Handler(ServiceHandler):
    def _body(self):
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length else b"{}"
        try:
            data = json.loads(raw or b"{}")
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _advice(self, uid, now):
        """每次点击都实时读取当前棋局，调用围棋智能体生成下一步胜率最高的落子建议。"""
        with LOCK:
            reopen_if_due(now)
            sweep_offline(now)
            touch_seen(uid, now)
            seat = next((i for i, p in enumerate(STATE["seats"]) if p and p["uid"] == uid), -1)
            if seat < 0 or STATE["phase"] != "playing":
                self._send(403, {"error": "仅对局中的玩家可使用 AI 支援"})
                return
            if STATE["turn"] != seat + 1:
                self._send(409, {"error": "尚未轮到你落子"})
                return
            last = _ADVICE_LAST.get(uid, 0)
            wait = ADVICE_MIN_INTERVAL - (now - last)
            if wait > 0:
                self._send(429, {"error": "AI 支援分析中，请稍后再试",
                                 "retry_after": max(1, int(wait) + 1)})
                return
            if uid in _ADVICE_BUSY:
                self._send(409, {"error": "AI 支援正在分析中"})
                return
            _ADVICE_BUSY.add(uid)
            _ADVICE_LAST[uid] = now
            board = [row[:] for row in STATE["board"]] if STATE["board"] else None
            position = {
                "board": board,
                "turn": STATE["turn"],
                "last_move": STATE["last_move"],
                "ko": STATE["ko"] if isinstance(STATE["ko"], (list, tuple)) else None,
                "captures": dict(STATE["captures"]),
                "moves": STATE["moves"],
                "seq": STATE["seq"],
            }
        try:
            cfg = load_config()
            agent = (cfg.get("agents") or {}).get(GO_AGENT_ID) or default_go_agent()
            if not agent.get("enabled", True):
                self._send(403, {"error": "围棋智能体未启用"})
                return
            desc = board_description(position["board"], position["turn"],
                                     position["last_move"], position["ko"],
                                     position["captures"], position["moves"])
            assembly = assemble_go(cfg, desc)
            params = dict(cfg)
            params["temperature"] = assembly["model_params"]["temperature"]
            params["max_tokens"] = assembly["model_params"]["max_tokens"]
            side = "黑棋" if seat == 0 else "白棋"
            messages = [
                {"role": "system", "content": assembly["system"]},
                {"role": "user", "content": "请阅读当前棋局，给出%s胜率最高的下一手。" % side},
            ]
            message, usage, elapsed_ms = call_model(messages, None, params, timeout=60)
            text = str(message.get("content") or "").strip()
            parsed = parse_advice(text, position["board"])
            with LOCK:
                seq_now = STATE["seq"]
            self._send(200, {
                "ok": True,
                "agent": GO_AGENT_ID,
                "board_seq": position["seq"],
                "stale": seq_now != position["seq"],
                "move": parsed["move"],
                "win_rate": parsed["win_rate"],
                "reason": parsed["reason"],
                "risk": parsed["risk"],
                "text": text,
                "elapsed_ms": elapsed_ms,
                "usage": usage,
            })
        except Exception as e:
            self._send(502, {"error": "AI 支援暂不可用", "detail": str(e)[:160]})
        finally:
            with LOCK:
                _ADVICE_BUSY.discard(uid)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        qs = {k: v[0] for k, v in parse_qs(parsed.query).items()}
        uid = qs.get("uid", "")
        since = int(qs.get("since", "0") or 0)
        with LOCK:
            if path == "/api/go/state":
                self._send(200, snapshot(uid, since))
            elif path == "/api/go/health":
                self._send(200, {"ok": True, "service": "go"})
            else:
                self._send(404, {"error": "not found", "service": "go"})

    def do_POST(self):
        path = urlparse(self.path).path
        data = self._body()
        uid = str(data.get("uid", "") or "").strip()[:80]
        if not uid:
            self._send(400, {"error": "uid required"})
            return
        now = time.time()
        if path == "/api/go/advice":
            self._advice(uid, now)
            return
        with LOCK:
            reopen_if_due(now)
            sweep_offline(now)
            touch_seen(uid, now)

            if path == "/api/go/join":
                if any(p and p["uid"] == uid for p in STATE["seats"]) or any(p["uid"] == uid for p in STATE["queue"]):
                    self._send(200, {"ok": True, "message": "已在席位中", **snapshot(uid, 0)})
                    return
                player = make_player(uid, data.get("avatar"))
                for i, p in enumerate(STATE["seats"]):
                    if p is None:
                        STATE["seats"][i] = player
                        push_event("seat", "玩家进入对战席位", actor=uid)
                        self._send(200, {"ok": True, **snapshot(uid, 0)})
                        return
                if len(STATE["queue"]) < QUEUE_MAX:
                    STATE["queue"].append(player)
                    push_event("queue", "玩家进入排队席位", actor=uid)
                    self._send(200, {"ok": True, **snapshot(uid, 0)})
                    return
                self._send(409, {"error": "排队席位已满", **snapshot(uid, 0)})
                return

            if path == "/api/go/leave":
                for i, p in enumerate(STATE["seats"]):
                    if p and p["uid"] == uid:
                        STATE["seats"][i] = None
                        if STATE["phase"] == "playing":
                            STATE["phase"] = "finished"
                            STATE["winner"] = 1 if i == 1 else 2
                            STATE["reason"] = "leave"
                            STATE["reopen_at"] = now + REOPEN_SEC
                            push_event("finish", "对手离场，本局结束")
                STATE["queue"] = [p for p in STATE["queue"] if p["uid"] != uid]
                refill_seats()
                if STATE["phase"] == "waiting":
                    start_if_ready()
                self._send(200, {"ok": True, **snapshot(uid, 0)})
                return

            if path == "/api/go/ready":
                seat = next((i for i, p in enumerate(STATE["seats"]) if p and p["uid"] == uid), -1)
                if seat < 0:
                    self._send(403, {"error": "仅对战席位可准备"})
                    return
                if STATE["phase"] == "playing":
                    self._send(409, {"error": "对局进行中"})
                    return
                p = STATE["seats"][seat]
                if p["protected_until"] > now:
                    self._send(409, {"error": "保护期内，无需重复准备", **snapshot(uid, 0)})
                    return
                p["ready"] = True
                p["protected_until"] = now + PROTECT_SEC
                push_event("ready", "玩家已准备，获得 10 秒保护", actor=uid)
                start_if_ready()
                self._send(200, {"ok": True, **snapshot(uid, 0)})
                return

            if path == "/api/go/kick":
                qidx = next((i for i, p in enumerate(STATE["queue"]) if p["uid"] == uid), -1)
                if qidx < 0:
                    self._send(403, {"error": "仅排队席位可发起踢人"})
                    return
                target = str(data.get("target", "") or "").strip()
                if target:
                    sidx = next((i for i, p in enumerate(STATE["seats"]) if p and p["uid"] == target), -1)
                else:
                    sidx = next((i for i, p in enumerate(STATE["seats"])
                                 if p and p["protected_until"] <= now), -1)
                if sidx < 0:
                    self._send(409, {"error": "对战席位当前受保护", **snapshot(uid, 0)})
                    return
                kicked = STATE["seats"][sidx]
                if kicked and kicked["protected_until"] > now:
                    self._send(409, {"error": "目标处于 10 秒保护期", **snapshot(uid, 0)})
                    return
                popped = STATE["queue"].pop(qidx)
                popped["ready"] = False
                popped["protected_until"] = 0
                STATE["seats"][sidx] = popped
                push_event("kick", "排队玩家进入对战席位", actor=uid, target=kicked["uid"] if kicked else "")
                if STATE["phase"] == "finished" and STATE["reopen_at"]:
                    STATE["reopen_at"] = 0
                    reset_board()
                    STATE["phase"] = "waiting"
                self._send(200, {"ok": True, **snapshot(uid, 0)})
                return

            if path == "/api/go/taunt":
                text = str(data.get("text", "") or "").strip()[:40]
                if not text:
                    text = TAUNT_POOL[int(now) % len(TAUNT_POOL)]
                in_seat = any(p and p["uid"] == uid for p in STATE["seats"])
                in_queue = any(p["uid"] == uid for p in STATE["queue"])
                if not in_seat and not in_queue:
                    self._send(403, {"error": "需先进入席位"})
                    return
                push_event("taunt", text, actor=uid)
                self._send(200, {"ok": True, **snapshot(uid, 0)})
                return

            if path == "/api/go/move":
                seat = next((i for i, p in enumerate(STATE["seats"]) if p and p["uid"] == uid), -1)
                if seat < 0 or STATE["phase"] != "playing":
                    self._send(403, {"error": "当前不可落子"})
                    return
                if STATE["turn"] != seat + 1:
                    self._send(409, {"error": "尚未轮到你"})
                    return
                try:
                    x = int(data.get("x", -1))
                    y = int(data.get("y", -1))
                except (TypeError, ValueError):
                    self._send(400, {"error": "坐标无效"})
                    return
                ok, msg, captured = place_stone(x, y)
                if not ok:
                    self._send(409, {"error": msg, **snapshot(uid, 0)})
                    return
                if captured:
                    push_event("capture", "提子 %d 颗" % captured, actor=uid)
                self._send(200, {"ok": True, **snapshot(uid, 0)})
                return

            if path == "/api/go/resign":
                seat = next((i for i, p in enumerate(STATE["seats"]) if p and p["uid"] == uid), -1)
                if seat < 0 or STATE["phase"] != "playing":
                    self._send(403, {"error": "当前不在对局中"})
                    return
                STATE["phase"] = "finished"
                STATE["winner"] = 2 if seat == 0 else 1
                STATE["reason"] = "resign"
                STATE["reopen_at"] = now + REOPEN_SEC
                text = str(data.get("text", "") or "").strip()[:40] or "我认输，这局你赢了"
                push_event("resign_taunt", text, actor=uid)
                self._send(200, {"ok": True, **snapshot(uid, 0)})
                return

            self._send(404, {"error": "not found", "service": "go"})


if __name__ == "__main__":
    print("go service on 0.0.0.0:%d" % GO_PORT)
    ThreadingHTTPServer((SERVICE_BIND, GO_PORT), Handler).serve_forever()
