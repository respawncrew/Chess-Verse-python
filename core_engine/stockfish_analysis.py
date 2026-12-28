import math
import os
import shutil

import chess
import chess.engine

from .deepseek_ai import load_dotenv


class StockfishUnavailableError(RuntimeError):
    pass


class StockfishAnalyzer:
    def __init__(self, engine_path=None, seconds_per_position=0.08):
        load_dotenv()
        configured_path = engine_path or os.environ.get("STOCKFISH_PATH", "").strip()
        if configured_path:
            candidate = os.path.abspath(os.path.expandvars(os.path.expanduser(configured_path)))
            self.engine_path = candidate if os.path.isfile(candidate) else shutil.which(configured_path)
            self.path_error = f"Stockfish executable not found at configured path: {candidate}"
        else:
            self.engine_path = shutil.which("stockfish") or shutil.which("stockfish.exe")
            self.path_error = "Set STOCKFISH_PATH to the installed Stockfish executable."
        self.seconds_per_position = max(0.01, float(seconds_per_position))

    @staticmethod
    def _score_cp(info, color):
        return info["score"].pov(color).score(mate_score=10000)

    @staticmethod
    def classify_move(cp_loss, is_best_move):
        if is_best_move:
            return "best"
        if cp_loss >= 100:
            return "blunder"
        if cp_loss >= 50:
            return "mistake"
        if cp_loss >= 20:
            return "inaccuracy"
        return "good"

    @staticmethod
    def _accuracy_from_cp_loss(cp_loss):
        return round(max(0.0, min(100.0, 100.0 * math.exp(-max(0, cp_loss) / 200.0))), 1)

    def analyze_game(self, moves):
        if not self.engine_path:
            raise StockfishUnavailableError(self.path_error)
        if not moves:
            return {
                "moves": [],
                "summary": self._summarize([]),
                "engine": "Stockfish",
            }

        engine = chess.engine.SimpleEngine.popen_uci(self.engine_path, timeout=10)
        try:
            board = chess.Board(moves[0]["fen_before"])
            limit = chess.engine.Limit(time=self.seconds_per_position)
            position_info = engine.analyse(board, limit)
            analyzed_moves = []

            for move_record in moves:
                fen_before = move_record["fen_before"]
                if board.fen(en_passant="fen") != fen_before:
                    board = chess.Board(fen_before)
                    position_info = engine.analyse(board, limit)

                move = chess.Move.from_uci(move_record["uci"])
                if move not in board.legal_moves:
                    raise ValueError(f"Stored move {move.uci()} is illegal in its recorded position")

                mover = board.turn
                principal_variation = position_info.get("pv", [])
                best_move = principal_variation[0] if principal_variation else None
                score_before = self._score_cp(position_info, mover)
                board.push(move)
                fen_after = move_record["fen_after"]
                if board.fen(en_passant="fen") != fen_after:
                    board = chess.Board(fen_after)

                after_info = engine.analyse(board, limit)
                score_after = self._score_cp(after_info, mover)
                cp_loss = max(0, score_before - score_after)
                is_best_move = best_move == move
                analyzed_moves.append({
                    "ply": int(move_record["ply"]),
                    "best_move_uci": best_move.uci() if best_move else "",
                    "score_before_cp": score_before,
                    "score_after_cp": score_after,
                    "centipawn_loss": cp_loss,
                    "classification": self.classify_move(cp_loss, is_best_move),
                    "accuracy": self._accuracy_from_cp_loss(cp_loss),
                    "analysis_depth": int(after_info.get("depth", 0)),
                    "analysis_engine": engine.id.get("name", "Stockfish"),
                    "color": "W" if mover == chess.WHITE else "B",
                })
                position_info = after_info

            return {
                "moves": analyzed_moves,
                "summary": self._summarize(analyzed_moves),
                "engine": engine.id.get("name", "Stockfish"),
            }
        finally:
            engine.quit()

    @staticmethod
    def _summarize(moves):
        by_color = {
            "W": [move for move in moves if move["color"] == "W"],
            "B": [move for move in moves if move["color"] == "B"],
        }
        return {
            "accuracy": round(
                sum(move["accuracy"] for move in moves) / len(moves), 1
            ) if moves else None,
            "white_accuracy": round(
                sum(move["accuracy"] for move in by_color["W"]) / len(by_color["W"]), 1
            ) if by_color["W"] else None,
            "black_accuracy": round(
                sum(move["accuracy"] for move in by_color["B"]) / len(by_color["B"]), 1
            ) if by_color["B"] else None,
            "white_acpl": round(
                sum(move["centipawn_loss"] for move in by_color["W"]) / len(by_color["W"]), 1
            ) if by_color["W"] else None,
            "black_acpl": round(
                sum(move["centipawn_loss"] for move in by_color["B"]) / len(by_color["B"]), 1
            ) if by_color["B"] else None,
            "white_blunders": sum(move["classification"] == "blunder" for move in by_color["W"]),
            "black_blunders": sum(move["classification"] == "blunder" for move in by_color["B"]),
            "analysis_status": "complete" if moves else "unavailable",
        }
