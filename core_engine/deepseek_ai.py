import os
import re
import time
import requests


PST_PAWN = [
    [0,  0,  0,  0,  0,  0,  0,  0],
    [50, 50, 50, 50, 50, 50, 50, 50],
    [10, 10, 20, 30, 30, 20, 10, 10],
    [5,  5, 10, 27, 27, 10,  5,  5],
    [0,  0,  0, 24, 24,  0,  0,  0],
    [5, -5,-10,  0,  0,-10, -5,  5],
    [5, 10, 10,-20,-20, 10, 10,  5],
    [0,  0,  0,  0,  0,  0,  0,  0],
]
PST_KNIGHT = [
    [-50,-40,-30,-30,-30,-30,-40,-50],
    [-40,-20,  0,  0,  0,  0,-20,-40],
    [-30,  0, 10, 15, 15, 10,  0,-30],
    [-30,  5, 15, 20, 20, 15,  5,-30],
    [-30,  0, 15, 20, 20, 15,  0,-30],
    [-30,  5, 10, 15, 15, 10,  5,-30],
    [-40,-20,  0,  5,  5,  0,-20,-40],
    [-50,-40,-30,-30,-30,-30,-40,-50],
]
PST_BISHOP = [
    [-20,-10,-10,-10,-10,-10,-10,-20],
    [-10,  0,  0,  0,  0,  0,  0,-10],
    [-10,  0,  5, 10, 10,  5,  0,-10],
    [-10,  5,  5, 10, 10,  5,  5,-10],
    [-10,  0, 10, 10, 10, 10,  0,-10],
    [-10, 10, 10, 10, 10, 10, 10,-10],
    [-10,  5,  0,  0,  0,  0,  5,-10],
    [-20,-10,-10,-10,-10,-10,-10,-20],
]
PST_ROOK = [
    [0,  0,  0,  0,  0,  0,  0,  0],
    [5, 10, 10, 10, 10, 10, 10,  5],
    [-5, 0,  0,  0,  0,  0,  0, -5],
    [-5, 0,  0,  0,  0,  0,  0, -5],
    [-5, 0,  0,  0,  0,  0,  0, -5],
    [-5, 0,  0,  0,  0,  0,  0, -5],
    [-5, 0,  0,  0,  0,  0,  0, -5],
    [0,  0,  0,  5,  5,  0,  0,  0],
]
PST_QUEEN = [
    [-20,-10,-10, -5, -5,-10,-10,-20],
    [-10,  0,  0,  0,  0,  0,  0,-10],
    [-10,  0,  5,  5,  5,  5,  0,-10],
    [-5,   0,  5,  5,  5,  5,  0, -5],
    [0,    0,  5,  5,  5,  5,  0, -5],
    [-10,  5,  5,  5,  5,  5,  0,-10],
    [-10,  0,  5,  0,  0,  0,  0,-10],
    [-20,-10,-10, -5, -5,-10,-10,-20],
]
PST_KING = [
    [-30,-40,-40,-50,-50,-40,-40,-30],
    [-30,-40,-40,-50,-50,-40,-40,-30],
    [-30,-40,-40,-50,-50,-40,-40,-30],
    [-30,-40,-40,-50,-50,-40,-40,-30],
    [-20,-30,-30,-40,-40,-30,-30,-20],
    [-10,-20,-20,-20,-20,-20,-20,-10],
    [20,  20,  0,  0,  0,  0, 20,  20],
    [20,  30, 10,  0,  0, 10, 30,  20],
]

PST_MAP = {"P": PST_PAWN, "N": PST_KNIGHT, "B": PST_BISHOP, "R": PST_ROOK, "Q": PST_QUEEN, "K": PST_KING}
VAL_MAP = {"P": 100, "N": 320, "B": 330, "R": 500, "Q": 900, "K": 20000}


def load_dotenv():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    env_path = os.path.join(root, ".env")
    if os.path.exists(env_path):
        try:
            with open(env_path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    k, v = line.split("=", 1)
                    k, v = k.strip(), v.strip().strip('"').strip("'")
                    if k and k not in os.environ:
                        os.environ[k] = v
        except Exception:
            pass


class DeepSeekChessAI:
    def __init__(self, api_key=None):
        load_dotenv()
        self.api_key = api_key if api_key is not None else os.environ.get("DEEPSEEK_API_KEY", "").strip()
        self.url = "https://api.deepseek.com/chat/completions"
        self.last_source = "Ready"

    def _build_grandmaster_prompt(self, fen, san_history, legal_uci_moves):
        system_prompt = (
            "You are a combined World Champion Grandmaster engine blending the concrete tactical calculation "
            "and fearless initiative of D. Gukesh, the universal positional mastery and endgame squeezing of "
            "Magnus Carlsen, the deep opening preparation of Fabiano Caruana, and the dynamic creativity of "
            "Hikaru Nakamura.\n\n"
            "Internal calculation checklist (think silently, do NOT output reasoning):\n"
            "1. Assess the FEN: material, king safety, pawn structure, weak squares, open files, piece activity.\n"
            "2. Check ALL forcing candidate moves first: checks, captures, pins, forks, skewers, back-rank threats.\n"
            "3. Evaluate the opponent's BEST reply (zero hope chess).\n"
            "4. Follow sound classical/modern opening theory and central control in the opening.\n"
            "5. Activate the king and push passed pawns precisely in the endgame.\n"
            "6. You MUST choose a move STRICTLY from the legal UCI moves list provided.\n\n"
            "OUTPUT RULE: Reply with ONLY the single best legal move in UCI format "
            "(e.g. 'e7e5' or 'e7e8q'). No text, no markdown, no punctuation."
        )
        history_str = " ".join(san_history[-40:]) if san_history else "(starting position)"
        user_prompt = (
            f"Current FEN: {fen}\n"
            f"Recent SAN moves: {history_str}\n"
            f"Legal UCI moves (choose strictly one): {', '.join(legal_uci_moves)}\n"
            "Output ONLY the single strongest Grandmaster UCI move:"
        )
        return system_prompt, user_prompt

    def _extract_valid_uci(self, raw_text, legal_uci_moves):
        if not raw_text:
            return None
        legal_set = {m.lower() for m in legal_uci_moves}
        cleaned = re.sub(r"[^a-h1-8qrbn]", "", raw_text.lower())
        if cleaned in legal_set:
            return cleaned
        for m in re.findall(r"\b[a-h][1-8][a-h][1-8][qrbn]?\b", raw_text.lower()):
            if m in legal_set:
                return m
            for lm in legal_set:
                if lm.startswith(m[:4]):
                    return lm
        return None

    def get_ai_move(self, game_logic):
        legal_uci = game_logic.get_all_legal_uci_moves()
        if not legal_uci:
            return None

        if self.api_key:
            headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
            system_prompt, user_prompt = self._build_grandmaster_prompt(
                game_logic.to_fen(), game_logic.get_san_history(), legal_uci
            )
            for attempt in range(2):
                payload = {
                    "model": "deepseek-chat",
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    "temperature": 0.05 if attempt == 0 else 0.0,
                    "max_tokens": 12,
                }
                try:
                    t0 = time.time()
                    resp = requests.post(self.url, json=payload, headers=headers, timeout=8)
                    if resp.status_code == 200:
                        raw = resp.json()["choices"][0]["message"]["content"].strip()
                        chosen = self._extract_valid_uci(raw, legal_uci)
                        if chosen:
                            self.last_source = f"DeepSeek GM ({round(time.time() - t0, 2)}s)"
                            return chosen
                        user_prompt += f"\n'{raw}' was illegal. Pick ONLY from: {', '.join(legal_uci)}"
                    else:
                        print(f"--> DeepSeek HTTP {resp.status_code}: {resp.text[:100]}")
                        break
                except Exception as e:
                    print(f"--> DeepSeek unavailable ({e}); using Local Alpha-Beta GM Engine.")
                    break

        best_uci = self.find_best_local_move(game_logic, depth=2)
        self.last_source = "Local Alpha-Beta GM"
        return best_uci

    def _evaluate_board(self, state):
        if state.game_over:
            if state.winner == "White":
                return 99999
            if state.winner == "Black":
                return -99999
            return 0
        score = 0
        for r in range(8):
            for c in range(8):
                p = state.board[r][c]
                if p == ".":
                    continue
                pu = p.upper()
                val = VAL_MAP.get(pu, 0) + (PST_MAP[pu][r][c] if p.isupper() else PST_MAP[pu][7 - r][c])
                score += val if p.isupper() else -val
        return score

    def _order_moves(self, state, moves):
        def key_fn(mv):
            (sr, sc), (er, ec) = mv
            target, mover = state.board[er][ec], state.board[sr][sc]
            s = (10 * VAL_MAP.get(target.upper(), 0) - VAL_MAP.get(mover.upper(), 0)) if target != "." else 0
            if mover.upper() == "P" and er in (0, 7):
                s += 800
            return s
        return sorted(moves, key=key_fn, reverse=True)

    def _minimax(self, state, depth, alpha, beta, maximizing):
        if depth == 0 or state.game_over:
            return self._evaluate_board(state)
        moves = self._order_moves(state, state.get_all_legal_moves())
        if not moves:
            return self._evaluate_board(state)
        if maximizing:
            best = -10**9
            for start, end in moves:
                nxt = state.clone()
                nxt.execute_move(start, end)
                best = max(best, self._minimax(nxt, depth - 1, alpha, beta, False))
                alpha = max(alpha, best)
                if beta <= alpha:
                    break
            return best
        best = 10**9
        for start, end in moves:
            nxt = state.clone()
            nxt.execute_move(start, end)
            best = min(best, self._minimax(nxt, depth - 1, alpha, beta, True))
            beta = min(beta, best)
            if beta <= alpha:
                break
        return best

    def find_best_local_move(self, game_logic, depth=2):
        moves = self._order_moves(game_logic, game_logic.get_all_legal_moves())
        if not moves:
            return None
        maximizing = game_logic.turn == "W"
        best_move = moves[0]
        best_score = -10**9 if maximizing else 10**9
        alpha, beta = -10**9, 10**9
        for start, end in moves:
            nxt = game_logic.clone()
            nxt.execute_move(start, end)
            val = self._minimax(nxt, depth - 1, alpha, beta, not maximizing)
            if maximizing:
                if val > best_score:
                    best_score, best_move = val, (start, end)
                alpha = max(alpha, best_score)
            else:
                if val < best_score:
                    best_score, best_move = val, (start, end)
                beta = min(beta, best_score)
        (sr, sc), (er, ec) = best_move
        piece = game_logic.board[sr][sc]
        uci = f"{game_logic.rc_to_sq(sr, sc)}{game_logic.rc_to_sq(er, ec)}"
        return uci + "q" if (piece.upper() == "P" and er in (0, 7)) else uci

    def get_match_analysis(self, san_history, opening="Standard Opening", winner="Draw"):
        if not self.api_key:
            return f"Opening: {opening} | Result: {winner}. Add DEEPSEEK_API_KEY in .env for AI commentary."
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        payload = {
            "model": "deepseek-chat",
            "messages": [
                {"role": "system", "content": "You are a Grandmaster coach. Give a sharp 4-bullet review: Opening, Turning Point, Best Idea, Next Improvement."},
                {"role": "user", "content": f"Opening: {opening}\nResult: {winner}\nMoves: {' '.join(san_history)}"},
            ],
            "temperature": 0.3,
            "max_tokens": 220,
        }
        try:
            resp = requests.post(self.url, json=payload, headers=headers, timeout=10)
            if resp.status_code != 200:
                return f"AI Analysis unavailable (HTTP {resp.status_code})."
            content = resp.json()["choices"][0]["message"]["content"]
            if isinstance(content, str) and content.strip():
                return content.strip()
            return "AI returned an empty match analysis."
        except Exception as e:
            return f"AI Analysis unavailable: {e}"