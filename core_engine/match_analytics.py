import os
import pandas as pd
import numpy as np


PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_CSV_PATH = os.path.join(PROJECT_ROOT, "data", "match_history.csv")

EXPECTED_COLUMNS = [
    "match_id", "white_player", "black_player", "winner", "total_moves",
    "duration_mins", "accuracy", "opening", "mode", "reason", "timestamp",
    "analysis_status", "analysis_engine", "analysis_error",
    "white_accuracy", "black_accuracy", "white_acpl", "black_acpl",
    "white_blunders", "black_blunders",
]


class MatchAnalyticsEngine:
    def __init__(self, csv_path=None):
        self.csv_path = os.path.abspath(csv_path or DEFAULT_CSV_PATH)
        csv_dir = os.path.dirname(self.csv_path)
        if csv_dir:
            os.makedirs(csv_dir, exist_ok=True)

    def load_data(self):
        if os.path.exists(self.csv_path) and os.path.getsize(self.csv_path) > 0:
            try:
                return self.clean_dataframe(pd.read_csv(self.csv_path))
            except Exception as e:
                print(f"--> Error loading CSV: {e}")
        return pd.DataFrame(columns=EXPECTED_COLUMNS)

    def clean_dataframe(self, df):
        df = df.copy()
        for col in EXPECTED_COLUMNS:
            if col not in df.columns:
                df[col] = np.nan

        numeric_columns = (
            "match_id", "total_moves", "duration_mins", "accuracy",
            "white_accuracy", "black_accuracy", "white_acpl", "black_acpl",
            "white_blunders", "black_blunders",
        )
        for col in numeric_columns:
            df[col] = pd.to_numeric(
                df[col].astype(str).str.replace("%", "", regex=False).str.strip(),
                errors="coerce",
            )
        df["accuracy"] = df["accuracy"].clip(0.0, 100.0)
        df["white_accuracy"] = df["white_accuracy"].clip(0.0, 100.0)
        df["black_accuracy"] = df["black_accuracy"].clip(0.0, 100.0)
        df["total_moves"] = pd.to_numeric(df["total_moves"], errors="coerce").fillna(0).astype(int)
        df["duration_mins"] = pd.to_numeric(df["duration_mins"], errors="coerce").fillna(0.0).clip(lower=0.0)
        df["winner"] = df["winner"].fillna("Draw").astype(str).str.strip()
        df["white_player"] = df["white_player"].fillna("Player 1").astype(str).str.strip()
        df["black_player"] = df["black_player"].fillna("Player 2").astype(str).str.strip()
        df["opening"] = df["opening"].fillna("Standard Opening").astype(str).str.strip()
        df["mode"] = df["mode"].fillna("Player vs Player").astype(str).str.strip()
        df["reason"] = df["reason"].fillna("Completed").astype(str).str.strip()
        df["analysis_status"] = df["analysis_status"].fillna("legacy").astype(str).str.strip().str.lower()
        df["analysis_engine"] = df["analysis_engine"].fillna("").astype(str).str.strip()
        df["analysis_error"] = df["analysis_error"].fillna("").astype(str).str.strip()
        df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce", utc=True)
        return df

    def summarize_outcomes(self, df=None):
        data = self.clean_dataframe(df) if df is not None else self.load_data()
        total = len(data)
        if total == 0:
            return {
                "total": 0, "white_wins": 0, "black_wins": 0, "draws": 0,
                "avg_moves": 0.0, "avg_duration": 0.0, "avg_accuracy": None,
                "white_win_rate": 0.0, "black_win_rate": 0.0, "draw_rate": 0.0,
                "top_opening": "—", "analysis_coverage": 0.0,
                "avg_white_acpl": None, "avg_black_acpl": None,
                "blunders": 0,
            }

        w_series = data["winner"].str.lower()
        draws_mask = w_series.str.contains("draw|stalemate|tie", na=False)
        white_mask = (~draws_mask) & w_series.str.contains("white|player 1|p1", na=False)
        black_mask = (~draws_mask) & (~white_mask) & w_series.str.contains("black|bot|deepseek|cpu|ai|player 2|p2", na=False)

        white_wins = int(white_mask.sum())
        black_wins = int(black_mask.sum())
        draws = int(total - white_wins - black_wins)

        valid_openings = data["opening"].replace(["", "Unknown"], np.nan).dropna()
        top_opening = str(valid_openings.mode().iloc[0]) if not valid_openings.empty else "Standard Opening"
        analyzed = data[data["analysis_status"] == "complete"]

        def mean_or_none(series):
            values = pd.to_numeric(series, errors="coerce").dropna()
            return round(float(values.mean()), 1) if not values.empty else None

        return {
            "total": total,
            "white_wins": white_wins,
            "black_wins": black_wins,
            "draws": draws,
            "avg_moves": round(float(data["total_moves"].mean()), 1),
            "avg_duration": round(float(data["duration_mins"].mean()), 2),
            "avg_accuracy": mean_or_none(analyzed["accuracy"]),
            "white_win_rate": round((white_wins / total) * 100.0, 1),
            "black_win_rate": round((black_wins / total) * 100.0, 1),
            "draw_rate": round((draws / total) * 100.0, 1),
            "top_opening": top_opening,
            "analysis_coverage": round((len(analyzed) / total) * 100.0, 1),
            "avg_white_acpl": mean_or_none(analyzed["white_acpl"]),
            "avg_black_acpl": mean_or_none(analyzed["black_acpl"]),
            "blunders": int(analyzed["white_blunders"].fillna(0).sum() + analyzed["black_blunders"].fillna(0).sum()),
        }

    def calculate_player_stats(self, player_name="White"):
        df = self.load_data()
        if df.empty:
            return {"total": 0, "wins": 0, "losses": 0, "draws": 0, "win_rate": 0.0, "avg_duration": 0.0}
        total = len(df)
        w_series = df["winner"].str.lower()
        draws_mask = w_series.str.contains("draw|stalemate|tie", na=False)
        draws = int(draws_mask.sum())
        wins = int((~draws_mask & w_series.str.contains(player_name.lower(), na=False)).sum())
        losses = max(0, total - wins - draws)
        return {
            "total": total, "wins": wins, "losses": losses, "draws": draws,
            "win_rate": round((wins / total) * 100.0, 2),
            "avg_duration": round(float(df["duration_mins"].mean()), 2),
        }

    def calculate_elo_rating(self, current_elo=1200, opponent_elo=1200, result="win", k_factor=32):
        score = {"win": 1.0, "draw": 0.5, "loss": 0.0}.get(str(result).lower(), 0.5)
        expected = 1.0 / (1.0 + 10 ** ((opponent_elo - current_elo) / 400.0))
        return int(np.round(current_elo + k_factor * (score - expected)))