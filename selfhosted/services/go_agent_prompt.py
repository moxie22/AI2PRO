# -*- coding: utf-8 -*-
"""围棋智能体的提示词定义、棋局序列化、组装、校验与建议解析。

运行接口与预览接口共用本模块，保证预览看到的 system 消息与 AI 支援实际使用同源。
"""
import re

AGENT_ID = "go"
AGENT_NAME = "围棋智能体"
SIZE = 19
COLS = "ABCDEFGHJKLMNOPQRST"  # 跳过 I，避免与数字 1 混淆
MAX_PROMPT_CHARS = 2000
MAX_SYSTEM_CHARS = 8000

DEFAULT_MAIN_PROMPT = (
    "你是围棋智能体，专门在阅读当前棋局后，为正在对局的玩家给出下一步胜率最高的落子建议。\n"
    "棋盘为 19 路，列标 A B C D E F G H J K L M N O P Q R S T（跳过 I），"
    "行号自上而下为 1 到 19；例如 D4 表示第 D 列第 4 行。\n"
    "「当前棋局」会给出棋盘图（X 为黑子、O 为白子、. 为空点）、黑白双方已落子坐标、"
    "最近一手、提子数、劫点与当前轮到哪一方。只依据这份棋局判断，不要把坐标读错，"
    "也不要编造棋盘上没有的棋子。\n"
    "分析时先看急所、先后顺序、我方厚薄、对方弱点、目数与劫争，再给出当前行棋方胜率最高的下一手。"
    "布局阶段兼顾实地与外势，中盘战斗优先处理直接威胁与攻防要点，收官阶段以目数得失为准。\n"
    "严格按以下格式输出，不要添加其他段落：\n"
    "推荐落点：<坐标，如 D4>\n"
    "胜率判断：<当前形势与这一手对胜率的影响，一句话>\n"
    "理由：<为什么这一手胜率最高，2到4句话，用棋理说明>\n"
    "风险提示：<对手可能的应手或需要注意的弱点，一句话>"
)

OUTPUT_FORMAT = (
    "【输出格式】必须给出合法的空点坐标，且该点必须在「当前棋局」的棋盘上为空；"
    "推荐落点单独一行写「推荐落点：列标+行号」，随后依次写「胜率判断：」「理由：」「风险提示：」。"
)

_LABEL_RE = re.compile(r"(?<![A-Za-z0-9])([A-HJ-T])(1[0-9]|[1-9])(?![A-Za-z0-9])")
_XY_RE = re.compile(r"x\s*=\s*(\d{1,2})\s*[,，\s]+\s*y\s*=\s*(\d{1,2})", re.I)
_PAREN_RE = re.compile(r"\(\s*(\d{1,2})\s*[,，\s]+\s*(\d{1,2})\s*\)")


def coord_label(x, y):
    """把内部坐标 (x, y) 转成棋盘坐标，例如 (3, 3) -> D4。"""
    if isinstance(x, int) and isinstance(y, int) and 0 <= x < SIZE and 0 <= y < SIZE:
        return COLS[x] + str(y + 1)
    return ""


def default_go_agent(saved=None):
    """构造围棋智能体配置；缺省值补齐，已保存内容原样保留。"""
    saved = saved if isinstance(saved, dict) else {}
    return {
        "id": AGENT_ID,
        "name": AGENT_NAME,
        "desc": "阅读当前棋局，为对局中的访客生成下一步胜率最高的落子建议。",
        "enabled": bool(saved.get("enabled", True)),
        "main_prompt": str(saved.get("main_prompt") or DEFAULT_MAIN_PROMPT),
        "temperature": _safe_float(saved.get("temperature"), 0.2, 0, 2),
        "max_tokens": int(_safe_float(saved.get("max_tokens"), 600, 100, 2000)),
    }


def _safe_float(value, default, lo, hi):
    try:
        return max(lo, min(hi, float(value)))
    except (TypeError, ValueError):
        return default


def validate_go_agent(agent):
    """校验围棋智能体配置，返回 (ok, error_path)。"""
    if not isinstance(agent, dict):
        return False, "agents.go"
    prompt = agent.get("main_prompt")
    if not isinstance(prompt, str) or not prompt.strip():
        return False, "agents.go.main_prompt"
    if len(prompt) > MAX_PROMPT_CHARS:
        return False, "agents.go.main_prompt.length"
    try:
        temp = float(agent.get("temperature", 0.2))
        if not 0 <= temp <= 2:
            return False, "agents.go.temperature"
    except (TypeError, ValueError):
        return False, "agents.go.temperature"
    try:
        tokens = int(agent.get("max_tokens", 600))
        if not 100 <= tokens <= 2000:
            return False, "agents.go.max_tokens"
    except (TypeError, ValueError):
        return False, "agents.go.max_tokens"
    return True, ""


def board_description(board, turn, last_move=None, ko=None, captures=None, moves=0):
    """把当前棋局序列化为模型可读的棋盘图与坐标清单。"""
    if not isinstance(board, list) or len(board) != SIZE:
        return ""
    lines = []
    header = "    " + " ".join(COLS)
    lines.append(header)
    blacks, whites = [], []
    for y in range(SIZE):
        row = board[y] if isinstance(board[y], list) and len(board[y]) == SIZE else []
        cells = []
        for x in range(SIZE):
            v = row[x] if len(row) > x else 0
            if v == 1:
                cells.append("X")
                blacks.append(coord_label(x, y))
            elif v == 2:
                cells.append("O")
                whites.append(coord_label(x, y))
            else:
                cells.append(".")
        lines.append("%2d  %s" % (y + 1, " ".join(cells)))
    cap = captures if isinstance(captures, dict) else {}
    parts = [
        "【棋盘图】X 为黑子，O 为白子，. 为空点；列标见首行，行号自上而下 1 到 19。",
        "\n".join(lines),
        "【黑子坐标】" + ("、".join(blacks) or "无"),
        "【白子坐标】" + ("、".join(whites) or "无"),
        "【当前轮到】" + ("黑棋（X）" if turn == 1 else "白棋（O）"),
        "【已落手数】%d" % moves,
        "【提子数】黑棋 %s 颗，白棋 %s 颗" % (cap.get(1, 0), cap.get(2, 0)),
        "【最近一手】" + (coord_label(last_move[0], last_move[1]) if last_move else "无"),
        "【打劫禁着点】" + (coord_label(ko[0], ko[1]) if isinstance(ko, (list, tuple)) and len(ko) == 2 else "无"),
    ]
    return "\n".join(parts)


def assemble_go(cfg, position_text):
    """组装围棋智能体的 system 消息。"""
    agent = (cfg.get("agents") or {}).get(AGENT_ID) or default_go_agent()
    main = str(agent.get("main_prompt") or DEFAULT_MAIN_PROMPT).strip() or DEFAULT_MAIN_PROMPT
    parts = [main, OUTPUT_FORMAT, "【当前棋局】\n" + str(position_text or "无棋局数据")]
    system = "\n\n".join(parts)
    return {
        "agent": AGENT_ID,
        "main_prompt_chars": len(main),
        "system": system[:MAX_SYSTEM_CHARS],
        "system_chars": min(len(system), MAX_SYSTEM_CHARS),
        "model_params": {
            "model": cfg.get("model"),
            "temperature": agent.get("temperature", 0.2),
            "max_tokens": agent.get("max_tokens", 600),
        },
    }


def parse_advice(text, board=None):
    """从模型回复中解析推荐落点与各段说明；非法坐标不返回 move。"""
    text = str(text or "").strip()
    result = {"move": None, "win_rate": "", "reason": "", "risk": "", "text": text}

    move = None
    head = text.splitlines()[0] if text else ""
    for pattern in (_LABEL_RE, _XY_RE, _PAREN_RE):
        m = pattern.search(head)
        if m:
            if pattern is _LABEL_RE:
                x, y = COLS.find(m.group(1)), int(m.group(2)) - 1
            else:
                x, y = int(m.group(1)), int(m.group(2))
            if 0 <= x < SIZE and 0 <= y < SIZE:
                move = {"x": x, "y": y, "label": coord_label(x, y)}
                break
    if move is None:
        for pattern in (_LABEL_RE, _XY_RE, _PAREN_RE):
            m = pattern.search(text)
            if m:
                if pattern is _LABEL_RE:
                    x, y = COLS.find(m.group(1)), int(m.group(2)) - 1
                else:
                    x, y = int(m.group(1)), int(m.group(2))
                if 0 <= x < SIZE and 0 <= y < SIZE:
                    move = {"x": x, "y": y, "label": coord_label(x, y)}
                    break
    if move and isinstance(board, list) and len(board) == SIZE:
        row = board[move["y"]]
        if not isinstance(row, list) or len(row) != SIZE or row[move["x"]] != 0:
            move = None
    result["move"] = move

    for line in text.splitlines():
        line = line.strip()
        if line.startswith("胜率判断："):
            result["win_rate"] = line.split("：", 1)[1].strip()
        elif line.startswith("理由："):
            result["reason"] = line.split("：", 1)[1].strip()
        elif line.startswith("风险提示："):
            result["risk"] = line.split("：", 1)[1].strip()
    return result


def preview_go_agent(cfg, data):
    """棋局样例预览：不调用模型，返回组装后的 system 消息。"""
    agent = data.get("draft") if isinstance(data.get("draft"), dict) else None
    if agent is not None:
        ok, path = validate_go_agent(agent)
        if not ok:
            return {"error": "invalid agent config", "path": path}
        cfg = dict(cfg)
        cfg["agents"] = dict(cfg.get("agents") or {})
        cfg["agents"][AGENT_ID] = default_go_agent(agent)
    else:
        agent = (cfg.get("agents") or {}).get(AGENT_ID) or default_go_agent()
    position = str(data.get("position") or "").strip()
    if not position:
        board = [[0] * SIZE for _ in range(SIZE)]
        board[3][3] = 1
        board[3][15] = 2
        position = board_description(board, 2, [3, 3], None, {1: 0, 2: 0}, 2)
    assembly = assemble_go(cfg, position)
    return {
        "agent": AGENT_ID,
        "main_prompt_chars": assembly["main_prompt_chars"],
        "system": assembly["system"],
        "system_chars": assembly["system_chars"],
        "model_params": assembly["model_params"],
        "disabled": not agent.get("enabled", True),
    }
