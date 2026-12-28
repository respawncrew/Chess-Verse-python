import io
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator
import numpy as np
import pandas as pd
import pygame

from core_engine.db_manager import ChessDBManager
from core_engine.match_analytics import MatchAnalyticsEngine
from core_engine.stockfish_analysis import StockfishAnalyzer


BG_HEX = "#0f1115"
CARD_HEX = "#171a21"
GRID_HEX = "#262b36"
SPINE_HEX = "#2f3542"
TEXT_HEX = "#f3f4f6"
MUTED_HEX = "#9ca3af"
EMERALD_HEX = "#34d399"
CORAL_HEX = "#f87171"
AMBER_HEX = "#fbbf24"
SKY_HEX = "#60a5fa"

BG_COLOR = (15, 17, 21)
PANEL_COLOR = (23, 26, 33)
BORDER_COLOR = (47, 53, 66)
TEXT_PRIMARY = (243, 244, 246)
TEXT_MUTED = (156, 163, 175)
EMERALD = (52, 211, 153)
CORAL = (248, 113, 113)
AMBER = (251, 191, 36)
SKY = (96, 165, 250)

QUALITY_ORDER = ["best", "good", "inaccuracy", "mistake", "blunder"]
QUALITY_COLORS = [EMERALD_HEX, SKY_HEX, AMBER_HEX, "#fb923c", CORAL_HEX]


class ChessAnalyticsDashboard:
    def __init__(self, screen=None, csv_path=None):
        pygame.init()
        if screen is not None:
            self.screen = screen
        else:
            self.screen = pygame.display.set_mode((1140, 800), pygame.RESIZABLE)
            pygame.display.set_caption("ChessVerse // Pro Analytics Suite")

        self.db = ChessDBManager(csv_path=csv_path)
        self.analytics = MatchAnalyticsEngine(self.db.csv_path)
        stockfish = StockfishAnalyzer()
        self.engine_status = "Stockfish ready" if stockfish.engine_path else "Stockfish not configured"
        self.clock = pygame.time.Clock()
        self.font_title = pygame.font.SysFont("Segoe UI", 24, bold=True)
        self.font_label = pygame.font.SysFont("Segoe UI", 11, bold=True)
        self.font_val = pygame.font.SysFont("Segoe UI", 22, bold=True)
        self.font_sub = pygame.font.SysFont("Segoe UI", 12)
        self.font_btn = pygame.font.SysFont("Segoe UI", 12, bold=True)

        self.graph_path = os.path.join(os.path.dirname(self.db.csv_path), "analytics_summary.png")
        self.filter_mode = "ALL"
        self.raw_df = pd.DataFrame()
        self.df = pd.DataFrame()
        self.raw_moves_df = pd.DataFrame()
        self.moves_df = pd.DataFrame()
        self.summary = {}
        self.graph_surface = None
        self.detail_chart_surface = None
        self.detail_chart_match_id = None
        self.selected_match_id = None
        self.view_mode = "overview"
        self.reload()

    def _apply_filter(self):
        if self.raw_df.empty or self.filter_mode == "ALL":
            self.df = self.raw_df.copy()
        elif self.filter_mode == "PVP":
            mask = self.raw_df["mode"].astype(str).str.lower().str.contains(
                "player vs player|pvp|1v1", na=False
            )
            self.df = self.raw_df[mask].reset_index(drop=True)
        else:
            mask = self.raw_df["mode"].astype(str).str.lower().str.contains(
                "cpu|ai|deepseek|bot", na=False
            )
            self.df = self.raw_df[mask].reset_index(drop=True)

        self.summary = self.analytics.summarize_outcomes(self.df)
        if not self.raw_moves_df.empty and "match_id" in self.df.columns:
            match_ids = set(self.df["match_id"].dropna().astype(int))
            self.moves_df = self.raw_moves_df[
                self.raw_moves_df["match_id"].isin(match_ids)
            ].reset_index(drop=True)
        else:
            self.moves_df = self.raw_moves_df.iloc[0:0].copy()

        if self.df.empty or "match_id" not in self.df.columns:
            self.selected_match_id = None
        else:
            available_ids = set(self.df["match_id"].dropna().astype(int))
            if self.selected_match_id not in available_ids:
                ordered = self.df.sort_values(
                    ["timestamp", "match_id"], ascending=[False, False], na_position="last"
                )
                self.selected_match_id = int(ordered.iloc[0]["match_id"])
        self.detail_chart_match_id = None
        path = self.generate_peak_charts()
        self.graph_surface = pygame.image.load(path).convert_alpha()

    def reload(self):
        self.raw_df = self.db.fetch_all_matches()
        self.raw_moves_df = self.db.fetch_all_moves()
        self._apply_filter()

    @staticmethod
    def _winner_masks(df):
        winner = df["winner"].astype(str).str.lower()
        draws = winner.str.contains("draw|stalemate|tie", na=False)
        white = (~draws) & winner.str.contains("white|player 1|p1", na=False)
        black = (~draws) & (~white) & winner.str.contains(
            "black|bot|deepseek|cpu|ai|player 2|p2", na=False
        )
        return white, black, draws

    @staticmethod
    def _empty_axis(ax, message):
        ax.text(0.5, 0.5, message, color=MUTED_HEX, ha="center", va="center", transform=ax.transAxes)

    def generate_peak_charts(self):
        fig, axes = plt.subplots(2, 3, figsize=(12.6, 6.8), facecolor=BG_HEX)
        fig.subplots_adjust(hspace=0.52, wspace=0.36, left=0.06, right=0.98, top=0.88, bottom=0.10)
        try:
            for ax in axes.flat:
                ax.set_facecolor(CARD_HEX)
                ax.tick_params(colors=MUTED_HEX, labelsize=8)
                ax.grid(color=GRID_HEX, linestyle="--", linewidth=0.7, alpha=0.8)
                ax.set_axisbelow(True)
                for side in ("top", "right"):
                    ax.spines[side].set_visible(False)
                for side in ("left", "bottom"):
                    ax.spines[side].set_color(SPINE_HEX)

            df = self.df
            if not df.empty:
                white_wins, black_wins, draws = self._winner_masks(df)
            else:
                white_wins = black_wins = draws = pd.Series(dtype=bool)

            ax = axes[0, 0]
            ax.set_title("Results by Mode", color=TEXT_HEX, fontsize=10, fontweight="bold", loc="left")
            if not df.empty:
                modes = [("player vs player|pvp|1v1", "PvP"), ("cpu|ai|deepseek|bot", "vs AI")]
                white_counts, black_counts, draw_counts = [], [], []
                for pattern, _ in modes:
                    selected = df["mode"].astype(str).str.lower().str.contains(pattern, na=False)
                    white_counts.append(int((selected & white_wins).sum()))
                    black_counts.append(int((selected & black_wins).sum()))
                    draw_counts.append(int((selected & draws).sum()))
                x = np.arange(len(modes))
                width = 0.24
                ax.bar(x - width, white_counts, width, label="White / P1", color=EMERALD_HEX)
                ax.bar(x, black_counts, width, label="Black / P2", color=CORAL_HEX)
                ax.bar(x + width, draw_counts, width, label="Draw", color=AMBER_HEX)
                ax.set_xticks(x, [label for _, label in modes], color=TEXT_HEX)
                ax.yaxis.set_major_locator(MaxNLocator(integer=True))
                ax.set_ylabel("Matches", color=MUTED_HEX)
                ax.legend(facecolor=CARD_HEX, edgecolor=GRID_HEX, labelcolor=TEXT_HEX, fontsize=7, ncol=3)
            else:
                self._empty_axis(ax, "No match results yet")

            ax = axes[0, 1]
            ax.set_title("Cumulative Score Trend", color=TEXT_HEX, fontsize=10, fontweight="bold", loc="left")
            dated = df.sort_values(["timestamp", "match_id"], na_position="last") if not df.empty else df
            if not dated.empty:
                dated_white, _, dated_draw = self._winner_masks(dated)
                points = dated_white.astype(float).values + dated_draw.astype(float).values * 0.5
                score_pct = np.cumsum(points) / np.arange(1, len(points) + 1) * 100
                ax.plot(np.arange(1, len(score_pct) + 1), score_pct, color=SKY_HEX, marker="o", linewidth=2)
                ax.set_ylim(0, 100)
                ax.set_xlabel("Matches in date order", color=MUTED_HEX)
                ax.set_ylabel("White / P1 score %", color=MUTED_HEX)
                ax.xaxis.set_major_locator(MaxNLocator(integer=True))
            else:
                self._empty_axis(ax, "No dated matches yet")

            ax = axes[0, 2]
            ax.set_title("Opening Performance", color=TEXT_HEX, fontsize=10, fontweight="bold", loc="left")
            if not df.empty:
                white_score = white_wins.astype(float) + draws.astype(float) * 0.5
                opening_data = df.assign(_score=white_score).groupby("opening", dropna=False).agg(
                    games=("opening", "size"), score=("_score", "mean")
                ).sort_values("games", ascending=False).head(6).sort_values("score")
                labels = [
                    f"{name} (n={count})"
                    for name, count in zip(opening_data.index.astype(str), opening_data["games"])
                ]
                ax.barh(labels, opening_data["score"] * 100, color=SKY_HEX)
                ax.set_xlim(0, 100)
                ax.set_xlabel("White / P1 score %", color=MUTED_HEX)
            else:
                self._empty_axis(ax, "No opening data yet")

            ax = axes[1, 0]
            ax.set_title("Move Quality by Side", color=TEXT_HEX, fontsize=10, fontweight="bold", loc="left")
            if not self.moves_df.empty:
                moves = self.moves_df[self.moves_df["classification"].isin(QUALITY_ORDER)]
                if not moves.empty:
                    for row, (color, label) in enumerate((("W", "White / P1"), ("B", "Black / P2"))):
                        counts = moves[moves["color"] == color]["classification"].value_counts()
                        left = 0
                        for quality, quality_color in zip(QUALITY_ORDER, QUALITY_COLORS):
                            count = int(counts.get(quality, 0))
                            ax.barh(row, count, left=left, color=quality_color, label=quality.title() if row == 0 else None)
                            left += count
                    ax.set_yticks([0, 1], ["White / P1", "Black / P2"], color=TEXT_HEX)
                    ax.set_xlabel("Moves", color=MUTED_HEX)
                    ax.legend(facecolor=CARD_HEX, edgecolor=GRID_HEX, labelcolor=TEXT_HEX, fontsize=7, ncol=3)
                else:
                    self._empty_axis(ax, "Stockfish analysis pending")
            else:
                self._empty_axis(ax, "Stockfish analysis pending")

            ax = axes[1, 1]
            ax.set_title("Average Centipawn Loss", color=TEXT_HEX, fontsize=10, fontweight="bold", loc="left")
            analyzed = df[df["analysis_status"] == "complete"] if not df.empty else df
            acpl_series = []
            acpl_labels = []
            acpl_colors = []
            for column, label, color in (
                ("white_acpl", "White / P1", EMERALD_HEX),
                ("black_acpl", "Black / P2", CORAL_HEX),
            ):
                values = pd.to_numeric(analyzed[column], errors="coerce").dropna()
                if not values.empty:
                    acpl_labels.append(label)
                    acpl_series.append(float(values.mean()))
                    acpl_colors.append(color)
            if acpl_series:
                bars = ax.bar(acpl_labels, acpl_series, color=acpl_colors)
                for bar, value in zip(bars, acpl_series):
                    ax.text(bar.get_x() + bar.get_width() / 2, value, f"{value:.1f}", ha="center", va="bottom", color=TEXT_HEX, fontsize=8)
                ax.set_ylabel("CP lost per move (lower is better)", color=MUTED_HEX)
            else:
                self._empty_axis(ax, "Stockfish analysis pending")

            ax = axes[1, 2]
            ax.set_title("Move Time Distribution", color=TEXT_HEX, fontsize=10, fontweight="bold", loc="left")
            if not self.moves_df.empty:
                timed = self.moves_df.copy()
                timed["time_spent_seconds"] = pd.to_numeric(timed["time_spent_seconds"], errors="coerce")
                samples, labels = [], []
                for color, label in (("W", "White / P1"), ("B", "Black / P2")):
                    values = timed.loc[timed["color"] == color, "time_spent_seconds"].dropna()
                    if not values.empty:
                        samples.append(values.values)
                        labels.append(label)
                if samples:
                    ax.boxplot(samples, patch_artist=True, boxprops={"facecolor": CARD_HEX})
                    ax.set_xticks(range(1, len(labels) + 1), labels, color=TEXT_HEX)
                    ax.set_ylabel("Seconds per move", color=MUTED_HEX)
                else:
                    self._empty_axis(ax, "No move timing data yet")
            else:
                self._empty_axis(ax, "No move timing data yet")

            mode_tag = {"ALL": "ALL MODES", "PVP": "PVP (1V1)", "CPU": "VS AI"}[self.filter_mode]
            fig.suptitle(f"CHESSVERSE ANALYTICS • {mode_tag}", color=TEXT_HEX, fontsize=12, fontweight="bold", y=0.96)
            fig.savefig(self.graph_path, dpi=150, facecolor=BG_HEX)
            return self.graph_path
        finally:
            plt.close(fig)

    def _sorted_matches(self):
        if self.df.empty:
            return self.df
        return self.df.sort_values(
            ["timestamp", "match_id"], ascending=[False, False], na_position="last"
        )

    def _match_id_at(self, position, height):
        x, y = position
        if not (32 <= x < 312 and 118 <= y < height - 34):
            return None
        row_index = (y - 118) // 54
        matches = self._sorted_matches().head(max(0, (height - 152) // 54))
        if row_index >= len(matches):
            return None
        return int(matches.iloc[row_index]["match_id"])

    def _make_evaluation_chart(self, moves):
        if moves.empty or "score_after_cp" not in moves.columns:
            return None
        scored = moves.copy()
        scored["score_after_cp"] = pd.to_numeric(scored["score_after_cp"], errors="coerce")
        scored = scored.dropna(subset=["score_after_cp"]).sort_values("ply")
        if scored.empty:
            return None

        white_scores = np.where(
            scored["color"].astype(str).values == "W",
            scored["score_after_cp"].values,
            -scored["score_after_cp"].values,
        )
        white_scores = np.clip(white_scores, -1200, 1200)
        fig, ax = plt.subplots(figsize=(8.0, 3.0), facecolor=BG_HEX)
        try:
            ax.set_facecolor(CARD_HEX)
            ax.plot(scored["ply"], white_scores, color=SKY_HEX, linewidth=2, marker="o", markersize=3)
            ax.fill_between(scored["ply"], white_scores, 0, where=white_scores >= 0, color=EMERALD_HEX, alpha=0.18)
            ax.fill_between(scored["ply"], white_scores, 0, where=white_scores < 0, color=CORAL_HEX, alpha=0.18)
            blunders = scored["classification"] == "blunder"
            if blunders.any():
                ax.scatter(
                    scored.loc[blunders, "ply"],
                    white_scores[blunders.values],
                    color=CORAL_HEX,
                    marker="X",
                    s=40,
                    label="Blunder",
                )
                ax.legend(facecolor=CARD_HEX, edgecolor=GRID_HEX, labelcolor=TEXT_HEX, fontsize=8)
            ax.axhline(0, color=MUTED_HEX, linewidth=0.8)
            ax.set_title("Engine Evaluation • White Perspective", color=TEXT_HEX, loc="left")
            ax.set_xlabel("Ply", color=MUTED_HEX)
            ax.set_ylabel("Centipawns", color=MUTED_HEX)
            ax.tick_params(colors=MUTED_HEX)
            ax.grid(color=GRID_HEX, linestyle="--", linewidth=0.7, alpha=0.8)
            for spine in ax.spines.values():
                spine.set_color(SPINE_HEX)
            output = io.BytesIO()
            fig.savefig(output, format="png", dpi=120, facecolor=BG_HEX, bbox_inches="tight")
            output.seek(0)
            return pygame.image.load(output, "evaluation.png").convert_alpha()
        finally:
            plt.close(fig)

    def _draw_match_explorer(self, width, height):
        self.screen.blit(self.font_title.render("Match Explorer", True, TEXT_PRIMARY), (32, 14))
        self.screen.blit(
            self.font_sub.render("Select a match to inspect Stockfish evaluation and move quality.", True, AMBER),
            (32, 46),
        )

        list_rect = pygame.Rect(32, 78, 280, height - 108)
        detail_rect = pygame.Rect(326, 78, width - 358, height - 108)
        for rect in (list_rect, detail_rect):
            pygame.draw.rect(self.screen, PANEL_COLOR, rect, border_radius=10)
            pygame.draw.rect(self.screen, BORDER_COLOR, rect, 1, border_radius=10)

        self.screen.blit(self.font_sub.render("RECENT MATCHES", True, SKY), (list_rect.x + 14, list_rect.y + 14))
        recent = self._sorted_matches().head(max(0, (height - 152) // 54))
        if recent.empty:
            no_matches = self.font_sub.render("No matches yet", True, TEXT_MUTED)
            self.screen.blit(no_matches, (list_rect.x + 14, list_rect.y + 52))
            return

        for index, (_, match) in enumerate(recent.iterrows()):
            row_rect = pygame.Rect(list_rect.x + 8, 118 + index * 54, list_rect.w - 16, 48)
            match_id = int(match["match_id"])
            if match_id == self.selected_match_id:
                pygame.draw.rect(self.screen, (36, 42, 54), row_rect, border_radius=6)
                pygame.draw.rect(self.screen, SKY, row_rect, 1, border_radius=6)
            timestamp = match["timestamp"]
            date_text = timestamp.strftime("%Y-%m-%d") if pd.notna(timestamp) else "Date unavailable"
            title = f"#{match_id}  {str(match['winner'])[:22]}"
            self.screen.blit(self.font_sub.render(title, True, TEXT_PRIMARY), (row_rect.x + 8, row_rect.y + 5))
            self.screen.blit(self.font_label.render(f"{date_text} • {match['mode']}", True, TEXT_MUTED), (row_rect.x + 8, row_rect.y + 27))

        selected = self.df[self.df["match_id"] == self.selected_match_id]
        if selected.empty:
            return
        match = selected.iloc[0]
        match_id = int(match["match_id"])
        self.screen.blit(
            self.font_title.render(
                f"{match['white_player']} vs {match['black_player']}", True, TEXT_PRIMARY
            ),
            (detail_rect.x + 18, detail_rect.y + 14),
        )
        detail_meta = (
            f"{match['winner']} • {match['reason']} • {match['opening']} • "
            f"{match['total_moves']} plies • {match['analysis_status']}"
        )
        self.screen.blit(self.font_sub.render(detail_meta[:110], True, AMBER), (detail_rect.x + 18, detail_rect.y + 48))

        if self.moves_df.empty or "match_id" not in self.moves_df.columns:
            moves = pd.DataFrame()
        else:
            moves = self.moves_df[self.moves_df["match_id"] == match_id].sort_values("ply")
        if self.detail_chart_match_id != match_id:
            self.detail_chart_surface = self._make_evaluation_chart(moves)
            self.detail_chart_match_id = match_id
        graph_rect = pygame.Rect(detail_rect.x + 14, detail_rect.y + 78, detail_rect.w - 28, 238)
        pygame.draw.rect(self.screen, CARD_HEX, graph_rect, border_radius=6)
        if self.detail_chart_surface:
            graph = pygame.transform.smoothscale(self.detail_chart_surface, graph_rect.size)
            self.screen.blit(graph, graph_rect.topleft)
        else:
            message = {
                "legacy": "This older match has no saved move history.",
                "pending": "Stockfish analysis is still running.",
                "unavailable": str(match["analysis_error"]) or "Configure STOCKFISH_PATH to analyze this match.",
                "failed": str(match["analysis_error"]) or "Stockfish analysis failed.",
            }.get(str(match["analysis_status"]), "Engine evaluation is not available for this match.")
            self.screen.blit(self.font_sub.render(message[:100], True, TEXT_MUTED), (graph_rect.x + 14, graph_rect.centery))

        list_top = graph_rect.bottom + 12
        self.screen.blit(
            self.font_sub.render(f"MOVE REVIEW • showing latest {min(14, len(moves))} of {len(moves)} plies", True, SKY),
            (detail_rect.x + 18, list_top),
        )
        if moves.empty:
            self.screen.blit(
                self.font_sub.render("New games will save per-move FEN, timing, and engine results.", True, TEXT_MUTED),
                (detail_rect.x + 18, list_top + 26),
            )
            return

        max_rows = max(0, (detail_rect.bottom - (list_top + 27) - 8) // 17)
        visible_moves = moves.tail(min(14, max_rows))
        y = list_top + 27
        for _, move in visible_moves.iterrows():
            loss = pd.to_numeric(pd.Series([move["centipawn_loss"]]), errors="coerce").iloc[0]
            loss_text = "—" if pd.isna(loss) else f"{int(loss)} cp"
            time_spent = pd.to_numeric(pd.Series([move["time_spent_seconds"]]), errors="coerce").iloc[0]
            time_text = "—" if pd.isna(time_spent) else f"{time_spent:.1f}s"
            line = (
                f"{int(move['ply']):>3}. {move['san']:<8} "
                f"best {move['best_move_uci'] or '—':<6} "
                f"{str(move['classification']):<10} {loss_text:>6} {time_text:>6}"
            )
            color = CORAL if move["classification"] in ("mistake", "blunder") else TEXT_PRIMARY
            self.screen.blit(self.font_label.render(line[:100], True, color), (detail_rect.x + 18, y))
            y += 17

    def _draw_button(self, rect, label, active=False, accent=SKY, hovered=False):
        bg = (36, 42, 54) if active or hovered else PANEL_COLOR
        border = accent if active else ((95, 108, 130) if hovered else BORDER_COLOR)
        fg = accent if active else TEXT_PRIMARY
        pygame.draw.rect(self.screen, bg, rect, border_radius=6)
        pygame.draw.rect(self.screen, border, rect, 2 if active else 1, border_radius=6)
        text = self.font_btn.render(label, True, fg)
        self.screen.blit(text, (rect.centerx - text.get_width() // 2, rect.centery - text.get_height() // 2))

    def run(self):
        running = True
        while running:
            width, height = self.screen.get_size()
            mouse_pos = pygame.mouse.get_pos()
            buttons = {
                "back": pygame.Rect(width - 102, 20, 70, 34),
                "refresh": pygame.Rect(width - 190, 20, 80, 34),
                "cpu": pygame.Rect(width - 282, 20, 82, 34),
                "pvp": pygame.Rect(width - 356, 20, 66, 34),
                "all": pygame.Rect(width - 422, 20, 58, 34),
                "games": pygame.Rect(width - 512, 20, 76, 34),
                "overview": pygame.Rect(width - 598, 20, 76, 34),
            }
            self.screen.fill(BG_COLOR)

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    pygame.quit()
                    raise SystemExit
                if event.type == pygame.VIDEORESIZE:
                    self.screen = pygame.display.set_mode(
                        (max(860, event.w), max(640, event.h)), pygame.RESIZABLE
                    )
                elif event.type == pygame.KEYDOWN and event.key in (pygame.K_ESCAPE, pygame.K_RETURN):
                    running = False
                elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    if buttons["back"].collidepoint(event.pos):
                        running = False
                    elif buttons["refresh"].collidepoint(event.pos):
                        self.reload()
                    elif buttons["games"].collidepoint(event.pos):
                        self.view_mode = "games"
                    elif buttons["overview"].collidepoint(event.pos):
                        self.view_mode = "overview"
                    elif buttons["all"].collidepoint(event.pos):
                        self.filter_mode = "ALL"
                        self._apply_filter()
                    elif buttons["pvp"].collidepoint(event.pos):
                        self.filter_mode = "PVP"
                        self._apply_filter()
                    elif buttons["cpu"].collidepoint(event.pos):
                        self.filter_mode = "CPU"
                        self._apply_filter()
                    elif self.view_mode == "games":
                        match_id = self._match_id_at(event.pos, height)
                        if match_id is not None:
                            self.selected_match_id = match_id
                            self.detail_chart_match_id = None

            if self.view_mode != "games":
                self.screen.blit(self.font_title.render("Chess Analytics", True, TEXT_PRIMARY), (32, 14))
                db_label = (
                    f"{self.db.db_mode} • {self.summary['total']} matches"
                    f" • {self.engine_status}"
                )
                self.screen.blit(self.font_sub.render(db_label, True, AMBER), (32, 46))

            self._draw_button(buttons["all"], "All", self.filter_mode == "ALL", SKY, buttons["all"].collidepoint(mouse_pos))
            self._draw_button(buttons["pvp"], "PvP", self.filter_mode == "PVP", EMERALD, buttons["pvp"].collidepoint(mouse_pos))
            self._draw_button(buttons["cpu"], "vs AI", self.filter_mode == "CPU", CORAL, buttons["cpu"].collidepoint(mouse_pos))
            self._draw_button(buttons["refresh"], "Refresh", False, SKY, buttons["refresh"].collidepoint(mouse_pos))
            self._draw_button(buttons["back"], "Back", False, AMBER, buttons["back"].collidepoint(mouse_pos))
            self._draw_button(
                buttons["overview"], "Overview", self.view_mode == "overview",
                SKY, buttons["overview"].collidepoint(mouse_pos),
            )
            self._draw_button(
                buttons["games"], "Games", self.view_mode == "games",
                SKY, buttons["games"].collidepoint(mouse_pos),
            )

            if self.view_mode == "games":
                self._draw_match_explorer(width, height)
                pygame.display.flip()
                self.clock.tick(60)
                continue

            accuracy = self.summary["avg_accuracy"]
            white_acpl = self.summary["avg_white_acpl"]
            black_acpl = self.summary["avg_black_acpl"]
            acpl_text = "—" if white_acpl is None and black_acpl is None else f"W {white_acpl or 0:.1f} / B {black_acpl or 0:.1f}"
            cards = [
                ("MATCHES", str(self.summary["total"]), f"{self.summary['avg_duration']} min average", SKY),
                ("WHITE / P1 WINS", str(self.summary["white_wins"]), f"{self.summary['white_win_rate']}% score rate", EMERALD),
                ("ENGINE ACCURACY", "—" if accuracy is None else f"{accuracy:.1f}%", f"{self.summary['analysis_coverage']}% analyzed", AMBER),
                ("BLUNDERS", str(self.summary["blunders"]) if self.summary["analysis_coverage"] else "—", f"ACPL W/B: {acpl_text}", CORAL),
            ]
            gap = 14
            card_width = (width - 64 - gap * 3) // 4
            for index, (label, value, sublabel, accent) in enumerate(cards):
                rect = pygame.Rect(32 + index * (card_width + gap), 78, card_width, 82)
                pygame.draw.rect(self.screen, PANEL_COLOR, rect, border_radius=8)
                pygame.draw.rect(self.screen, BORDER_COLOR, rect, 1, border_radius=8)
                pygame.draw.rect(
                    self.screen, accent,
                    pygame.Rect(rect.x + 12, rect.bottom - 4, rect.w - 24, 3),
                    border_radius=2,
                )
                self.screen.blit(self.font_label.render(label, True, TEXT_MUTED), (rect.x + 14, rect.y + 10))
                self.screen.blit(self.font_val.render(value, True, TEXT_PRIMARY), (rect.x + 14, rect.y + 26))
                self.screen.blit(self.font_sub.render(sublabel, True, accent), (rect.x + 14, rect.y + 56))

            graph_panel = pygame.Rect(32, 176, width - 64, max(260, height - 204))
            pygame.draw.rect(self.screen, PANEL_COLOR, graph_panel, border_radius=10)
            pygame.draw.rect(self.screen, BORDER_COLOR, graph_panel, 1, border_radius=10)
            if self.graph_surface:
                scaled = pygame.transform.smoothscale(
                    self.graph_surface, (graph_panel.w - 16, graph_panel.h - 16)
                )
                self.screen.blit(scaled, (graph_panel.x + 8, graph_panel.y + 8))

            pygame.display.flip()
            self.clock.tick(60)
