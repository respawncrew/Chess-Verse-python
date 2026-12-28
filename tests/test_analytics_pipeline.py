import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import chess
import chess.engine
import pandas as pd
import pygame

from core_engine.chess_logic import ChessGameLogic
from core_engine.db_manager import ChessDBManager
from core_engine.match_analytics import MatchAnalyticsEngine
from core_engine.stockfish_analysis import StockfishAnalyzer
from ui.dashboard_ui import ChessAnalyticsDashboard


class AnalyticsPipelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
        pygame.init()
        pygame.display.set_mode((800, 600))

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db = self._make_manager(os.path.join(self.temp_dir.name, "matches.db"))

    def tearDown(self):
        self.temp_dir.cleanup()

    @staticmethod
    def _make_manager(sqlite_path):
        manager = object.__new__(ChessDBManager)
        manager.sqlite_path = sqlite_path
        manager.csv_path = os.path.join(os.path.dirname(sqlite_path), "matches.csv")
        manager.analytics = MatchAnalyticsEngine(manager.csv_path)
        manager.mysql_connected = False
        manager.db_mode = "SQLite"
        manager._init_sqlite()
        return manager

    def _sample_moves(self):
        game = ChessGameLogic()
        moves = []
        for ply, uci in enumerate(("e2e4", "e7e5", "g1f3"), start=1):
            parsed = game.parse_uci_move(uci)
            self.assertIsNotNone(parsed)
            start, end, promotion = parsed
            self.assertTrue(game.execute_move(start, end, promotion or "Q"))
            moves.append({**game.move_history[-1], "ply": ply})
        return moves

    def test_legacy_schema_migrates_without_losing_matches(self):
        legacy_path = os.path.join(self.temp_dir.name, "legacy.db")
        conn = sqlite3.connect(legacy_path)
        conn.execute("""
            CREATE TABLE matches (
                match_id INTEGER PRIMARY KEY,
                winner TEXT NOT NULL,
                total_moves INTEGER NOT NULL DEFAULT 0,
                duration_mins REAL NOT NULL DEFAULT 0,
                accuracy REAL NOT NULL DEFAULT 0,
                opening TEXT NOT NULL DEFAULT 'Standard Opening',
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute(
            "INSERT INTO matches (winner, total_moves, duration_mins) VALUES (?, ?, ?)",
            ("White (Checkmate)", 42, 3.5),
        )
        conn.commit()
        conn.close()

        migrated = self._make_manager(legacy_path)
        row = migrated.fetch_all_matches().iloc[0]
        self.assertEqual(row["winner"], "White (Checkmate)")
        self.assertEqual(row["total_moves"], 42)
        self.assertEqual(row["analysis_status"], "legacy")

    def test_match_and_moves_are_saved_atomically_and_analysis_is_queryable(self):
        match_id = self.db.save_match_with_moves(
            winner="White (Checkmate)",
            total_moves=1,
            duration_mins=1.2,
            opening="King's Pawn Opening",
            mode="Player vs Player",
            moves=self._sample_moves()[:1],
        )
        self.assertIsNotNone(match_id)
        self.assertEqual(len(self.db.fetch_all_moves(match_id)), 1)

        result = {
            "engine": "Test Stockfish",
            "moves": [{
                "ply": 1, "best_move_uci": "e2e4",
                "score_before_cp": 20, "score_after_cp": 15,
                "centipawn_loss": 5, "classification": "best",
                "accuracy": 97.5, "analysis_depth": 12,
                "analysis_engine": "Test Stockfish",
            }],
            "summary": {
                "accuracy": 97.5, "white_accuracy": 97.5, "black_accuracy": None,
                "white_acpl": 5.0, "black_acpl": None,
                "white_blunders": 0, "black_blunders": 0,
            },
        }
        self.assertTrue(self.db.save_engine_analysis(match_id, result))
        match = self.db.fetch_all_matches().iloc[0]
        move = self.db.fetch_all_moves(match_id).iloc[0]
        self.assertEqual(match["analysis_status"], "complete")
        self.assertEqual(match["accuracy"], 97.5)
        self.assertEqual(move["classification"], "best")

    def test_invalid_move_rolls_back_match_insert(self):
        moves = self._sample_moves()[:1]
        moves[0]["color"] = "X"
        match_id = self.db.save_match_with_moves(total_moves=1, moves=moves)
        self.assertIsNone(match_id)
        self.assertTrue(self.db.fetch_all_matches().empty)
        self.assertTrue(self.db.fetch_all_moves().empty)

    def test_stockfish_scoring_and_move_classification(self):
        self.assertEqual(StockfishAnalyzer.classify_move(0, True), "best")
        self.assertEqual(StockfishAnalyzer.classify_move(25, False), "inaccuracy")
        self.assertEqual(StockfishAnalyzer.classify_move(60, False), "mistake")
        self.assertEqual(StockfishAnalyzer.classify_move(120, False), "blunder")
        self.assertLess(
            StockfishAnalyzer._accuracy_from_cp_loss(100),
            StockfishAnalyzer._accuracy_from_cp_loss(0),
        )

    def test_dashboard_renders_engine_evaluation_and_handles_unanalyzed_matches(self):
        dashboard = object.__new__(ChessAnalyticsDashboard)
        moves = pd.DataFrame([
            {
                "ply": 1, "color": "W", "score_after_cp": 40,
                "classification": "best",
            },
            {
                "ply": 2, "color": "B", "score_after_cp": 65,
                "classification": "blunder",
            },
        ])
        chart = dashboard._make_evaluation_chart(moves)
        self.assertIsNotNone(chart)
        self.assertIsNone(dashboard._make_evaluation_chart(pd.DataFrame()))

    def test_dashboard_draws_legacy_match_without_saved_move_rows(self):
        dashboard = object.__new__(ChessAnalyticsDashboard)
        dashboard.screen = pygame.display.set_mode((1140, 800))
        dashboard.font_title = pygame.font.SysFont("Segoe UI", 24, bold=True)
        dashboard.font_label = pygame.font.SysFont("Segoe UI", 11, bold=True)
        dashboard.font_sub = pygame.font.SysFont("Segoe UI", 12)
        dashboard.df = pd.DataFrame([{
            "match_id": 1, "timestamp": pd.Timestamp("2025-01-01", tz="UTC"),
            "winner": "White", "mode": "Player vs Player",
            "white_player": "Player 1", "black_player": "Player 2",
            "reason": "Checkmate", "opening": "King's Pawn",
            "total_moves": 12, "analysis_status": "legacy", "analysis_error": "",
        }])
        dashboard.moves_df = pd.DataFrame()
        dashboard.selected_match_id = 1
        dashboard.detail_chart_match_id = None
        dashboard.detail_chart_surface = None

        dashboard._draw_match_explorer(1140, 800)
        self.assertEqual(dashboard._match_id_at((50, 130), 800), 1)

    def test_stockfish_analyzer_uses_legal_move_positions(self):
        game = ChessGameLogic()
        moves = []
        for ply, uci in enumerate(("e2e4", "e7e5"), start=1):
            start, end, promotion = game.parse_uci_move(uci)
            game.execute_move(start, end, promotion or "Q")
            moves.append({**game.move_history[-1], "ply": ply})

        class FakeEngine:
            id = {"name": "Test Stockfish"}

            def analyse(self, board, limit):
                _ = limit
                first_legal_move = next(iter(board.legal_moves))
                return {
                    "score": chess.engine.PovScore(chess.engine.Cp(0), board.turn),
                    "pv": [first_legal_move],
                    "depth": 12,
                }

            def quit(self):
                return None

        analyzer = StockfishAnalyzer.__new__(StockfishAnalyzer)
        analyzer.engine_path = "test-stockfish"
        analyzer.seconds_per_position = 0.01
        with patch(
            "core_engine.stockfish_analysis.chess.engine.SimpleEngine.popen_uci",
            return_value=FakeEngine(),
        ):
            result = analyzer.analyze_game(moves)
        self.assertEqual(len(result["moves"]), 2)
        self.assertEqual(result["summary"]["analysis_status"], "complete")
        self.assertEqual(result["summary"]["white_accuracy"], 100.0)


if __name__ == "__main__":
    unittest.main()
