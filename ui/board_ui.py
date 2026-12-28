import math
import random
import threading
import time
import pygame
from core_engine.chess_logic import ChessGameLogic
from core_engine.db_manager import ChessDBManager
from core_engine.deepseek_ai import DeepSeekChessAI
from core_engine.stockfish_analysis import StockfishAnalyzer, StockfishUnavailableError
from ui.dashboard_ui import ChessAnalyticsDashboard


# Bespoke Grandmaster Palette (Walnut, Ivory & Brushed Brass)
BG_TOP = (22, 20, 18)
BG_BOTTOM = (12, 11, 10)
WALNUT_DARK = (46, 32, 22)
WALNUT_MID = (74, 51, 35)
WALNUT_EDGE = (28, 19, 13)
BRASS = (206, 169, 98)
BRASS_BRIGHT = (240, 206, 134)
BRASS_DIM = (128, 106, 66)
SQ_LIGHT = (232, 218, 190)
SQ_DARK = (128, 92, 62)
SQ_LAST_MOVE = (212, 173, 88, 110)
PANEL_BG = (24, 21, 19)
PANEL_BORDER = (68, 56, 44)
TEXT_IVORY = (242, 236, 224)
TEXT_MUTED = (164, 152, 136)
WHITE_PIECE = (250, 245, 234)
BLACK_PIECE = (28, 25, 22)
PIECE_RIM_W = (92, 74, 56)
PIECE_RIM_B = (168, 146, 112)
EMERALD = (52, 211, 153)
CORAL = (248, 113, 113)


class TactileButton:
    """
    Pygame adaptation inspired by @evil-buttons (3d-button + shiny-button):
    - Physical 3D bottom lip that compresses on press
    - Smooth diagonal specular shine sweep on hover
    - Hover lift & glowing border rim
    """
    def __init__(self, rect, label, accent=BRASS, bg=(38, 32, 26), lip=(20, 16, 12)):
        self.rect = pygame.Rect(rect)
        self.label = label
        self.accent = accent
        self.bg = bg
        self.lip = lip
        self.hover_t = 0.0
        self.press_t = 0.0
        self.shine_pos = -0.4

    def update(self, mouse_pos, mouse_down, dt):
        hovered = self.rect.collidepoint(mouse_pos)
        target_h = 1.0 if hovered else 0.0
        target_p = 1.0 if (hovered and mouse_down) else 0.0
        self.hover_t += (target_h - self.hover_t) * min(1.0, dt * 14.0)
        self.press_t += (target_p - self.press_t) * min(1.0, dt * 20.0)
        if hovered:
            self.shine_pos += dt * 1.45
            if self.shine_pos > 1.4:
                self.shine_pos = -0.4
        else:
            self.shine_pos = -0.4
        return hovered

    def draw(self, surface, font, show_label=True):
        lip_h = int(4 * (1.0 - self.press_t * 0.75))
        y_shift = int(self.press_t * 3 - self.hover_t * 2)

        lip_rect = pygame.Rect(self.rect.x, self.rect.y + y_shift + lip_h, self.rect.w, self.rect.h)
        pygame.draw.rect(surface, self.lip, lip_rect, border_radius=8)

        face = pygame.Rect(self.rect.x, self.rect.y + y_shift, self.rect.w, self.rect.h)
        mix_bg = tuple(min(255, int(c + 18 * self.hover_t)) for c in self.bg)
        pygame.draw.rect(surface, mix_bg, face, border_radius=8)

        if self.hover_t > 0.05:
            shine = pygame.Surface((face.w, face.h), pygame.SRCALPHA)
            sx = int(self.shine_pos * (face.w + 80)) - 40
            poly = [(sx, 0), (sx + 28, 0), (sx - 10, face.h), (sx - 38, face.h)]
            pygame.draw.polygon(shine, (255, 244, 214, int(55 * self.hover_t)), poly)
            mask = pygame.Surface((face.w, face.h), pygame.SRCALPHA)
            pygame.draw.rect(mask, (255, 255, 255, 255), mask.get_rect(), border_radius=8)
            shine.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
            surface.blit(shine, face.topleft)

        border_col = self.accent if self.hover_t > 0.25 else PANEL_BORDER
        pygame.draw.rect(surface, border_col, face, 2 if self.hover_t > 0.25 else 1, border_radius=8)

        if show_label and self.label:
            txt_col = BRASS_BRIGHT if self.hover_t > 0.3 else TEXT_IVORY
            ts = font.render(self.label, True, txt_col)
            surface.blit(ts, (face.centerx - ts.get_width() // 2, face.centery - ts.get_height() // 2))
        return face


def wrap_text(text, font, max_width):
    lines = []
    for para in str(text).splitlines():
        para = para.strip()
        if not para:
            lines.append("")
            continue
        words = para.split(" ")
        current = ""
        for w in words:
            test = f"{current} {w}".strip()
            if font.size(test)[0] <= max_width:
                current = test
            else:
                if current:
                    lines.append(current)
                current = w
        if current:
            lines.append(current)
    return lines


class ChessUI:
    def __init__(self, vs_cpu=False):
        pygame.init()
        self.WIDTH, self.HEIGHT = 1140, 800
        self.SCREEN = pygame.display.set_mode((self.WIDTH, self.HEIGHT), pygame.RESIZABLE)
        pygame.display.set_caption("ChessVerse // Grandmaster Edition")

        self.logic = ChessGameLogic()
        self.db = ChessDBManager()
        self.vs_cpu = vs_cpu
        self.ai = DeepSeekChessAI()
        self.stockfish = StockfishAnalyzer()

        self.clock = pygame.time.Clock()
        self._load_fonts()
        self._compute_layout()

        self.initial_time = 300.0
        self.white_time = self.initial_time
        self.black_time = self.initial_time
        self.match_start_wall = time.time()
        self.last_tick_time = time.time()
        self.turn_started_at = time.monotonic()
        self.pending_move_time = 0.0

        self.animating_piece = None
        self.anim_start_pos = None
        self.anim_target_pos = None
        self.anim_progress = 1.0
        self.anim_duration = 0.22
        self.anim_elapsed = 0.0
        self.anim_promo = "Q"
        self.particles = []

        self.ai_thinking = False
        self.ai_pending_uci = None

        self.promotion_pending = None  # (start_pos, end_pos, color)

        self.match_saved = False
        self.coach_loading = False
        self.coach_report = ""
        self.coach_status = "Idle"
        self.analysis_loading = False
        self.analysis_status_text = (
            "Stockfish ready" if self.stockfish.engine_path
            else self.stockfish.path_error
        )
        self.analysis_summary = None
        self.match_generation = 0

        self.cursor_pos = [7, 4]

    def _load_fonts(self):
        self.font_title = pygame.font.SysFont("Georgia", 26, bold=True)
        self.font_sub = pygame.font.SysFont("Segoe UI", 14, bold=True)
        self.font_coords = pygame.font.SysFont("Consolas", 13, bold=True)
        self.font_timer = pygame.font.SysFont("Consolas", 20, bold=True)
        self.font_small = pygame.font.SysFont("Segoe UI", 12)
        self.font_review = pygame.font.SysFont("Segoe UI", 13)
        self.font_btn = pygame.font.SysFont("Segoe UI", 13, bold=True)
        self.font_piece = pygame.font.SysFont("Segoe UI Symbol", 52, bold=True)
        self.font_promo_icon = pygame.font.SysFont("Segoe UI Symbol", 38, bold=True)
        self.font_cap = pygame.font.SysFont("Segoe UI Symbol", 20)

    def _compute_layout(self):
        margin_x, top_y, bottom_y = 48, 86, 54
        sidebar_min = 310
        avail_w = max(360, self.WIDTH - sidebar_min - margin_x * 2)
        avail_h = max(360, self.HEIGHT - top_y - bottom_y)
        self.board_size = (min(avail_w, avail_h) // 8) * 8
        self.square_size = self.board_size // 8
        self.eval_bar_w = 20
        self.offset_x = margin_x + self.eval_bar_w + 14
        self.offset_y = top_y + (avail_h - self.board_size) // 2
        self.sidebar_x = self.offset_x + self.board_size + 28
        self.sidebar_w = max(250, self.WIDTH - self.sidebar_x - 28)
        self.font_piece = pygame.font.SysFont("Segoe UI Symbol", max(26, int(self.square_size * 0.68)), bold=True)
        self._build_modal_buttons()

    def _build_modal_buttons(self):
        card_w = min(680, self.WIDTH - 80)
        card_h = min(460, self.HEIGHT - 100)
        cx, cy = (self.WIDTH - card_w) // 2, (self.HEIGHT - card_h) // 2
        btn_y = cy + card_h - 62
        gap = 14
        bw = (card_w - 56 - gap * 2) // 3
        self.btn_analytics = TactileButton((cx + 28, btn_y, bw, 42), "View Analytics", accent=EMERALD, bg=(26, 42, 36), lip=(14, 24, 20))
        self.btn_rematch = TactileButton((cx + 28 + bw + gap, btn_y, bw, 42), "Play Rematch", accent=BRASS, bg=(46, 36, 24), lip=(24, 18, 12))
        self.btn_menu = TactileButton((cx + 28 + (bw + gap) * 2, btn_y, bw, 42), "Main Menu", accent=CORAL, bg=(44, 28, 28), lip=(24, 14, 14))

        pw, ph = 420, 186
        px, py = (self.WIDTH - pw) // 2, (self.HEIGHT - ph) // 2
        self.promo_buttons = {}
        bw_p, gap_p = 80, 14
        start_x = px + (pw - (bw_p * 4 + gap_p * 3)) // 2
        for idx, (code, name) in enumerate([("Q", "Queen"), ("R", "Rook"), ("B", "Bishop"), ("N", "Knight")]):
            rect = pygame.Rect(start_x + idx * (bw_p + gap_p), py + 68, bw_p, 88)
            self.promo_buttons[code] = (TactileButton(rect, name, accent=BRASS, bg=(42, 34, 26), lip=(22, 17, 13)), code)

    def _spawn_capture_particles(self, row, col):
        cx = self.offset_x + col * self.square_size + self.square_size // 2
        cy = self.offset_y + row * self.square_size + self.square_size // 2
        for _ in range(18):
            angle = random.uniform(0, math.tau)
            speed = random.uniform(60, 190)
            self.particles.append({
                "x": cx, "y": cy,
                "vx": math.cos(angle) * speed,
                "vy": math.sin(angle) * speed,
                "life": random.uniform(0.28, 0.55),
                "max_life": 0.55,
                "r": random.uniform(2.5, 5.5),
                "color": random.choice([BRASS, (240, 200, 130), (190, 90, 62)]),
            })

    def _update_particles(self, dt):
        self.particles = [
            {**pt, "life": pt["life"] - dt, "x": pt["x"] + pt["vx"] * dt, "y": pt["y"] + pt["vy"] * dt, "vx": pt["vx"] * 0.92, "vy": pt["vy"] * 0.92}
            for pt in self.particles if pt["life"] - dt > 0
        ]

    def _start_ai_thread(self):
        if self.ai_thinking or self.logic.game_over or self.promotion_pending:
            return
        self.ai_thinking = True
        self.ai_pending_uci = None
        snapshot = self.logic.clone()

        def worker():
            self.ai_pending_uci = self.ai.get_ai_move(snapshot)
            self.ai_thinking = False

        threading.Thread(target=worker, daemon=True).start()

    def _start_coach_review_thread(self):
        if self.coach_loading or self.coach_status == "Ready":
            return
        self.coach_loading = True
        self.coach_status = "Loading"
        generation = self.match_generation
        san = list(self.logic.get_san_history())
        opening = self.logic.detect_opening()
        winner = self.logic.winner or "Draw"

        def worker():
            try:
                report = self.ai.get_match_analysis(san, opening=opening, winner=winner)
            except Exception as error:
                report = f"AI coach review failed: {error}"
            if generation == self.match_generation:
                self.coach_report = report or "AI returned an empty coach review."
                self.coach_loading = False
                self.coach_status = "Ready"

        threading.Thread(target=worker, daemon=True).start()

    def _start_stockfish_analysis_thread(self, match_id, moves):
        if self.analysis_loading or not moves:
            return
        self.analysis_loading = True
        self.analysis_status_text = "Stockfish is analyzing every move..."
        generation = self.match_generation

        def worker():
            try:
                result = self.stockfish.analyze_game(moves)
                if not self.db.save_engine_analysis(match_id, result):
                    raise RuntimeError("Engine results could not be saved to the database.")
                if generation == self.match_generation:
                    self.analysis_summary = result["summary"]
                    self.analysis_status_text = f"Analysis complete ({result['engine']})"
            except StockfishUnavailableError as error:
                self.db.set_analysis_status(match_id, "unavailable", str(error))
                if generation == self.match_generation:
                    self.analysis_status_text = str(error)
            except Exception as error:
                self.db.set_analysis_status(match_id, "failed", str(error))
                print(f"--> Stockfish analysis failed: {error}")
                if generation == self.match_generation:
                    self.analysis_status_text = f"Stockfish analysis failed: {error}"
            finally:
                if generation == self.match_generation:
                    self.analysis_loading = False

        threading.Thread(target=worker, daemon=True).start()

    def _start_glide(self, start, end, promo="Q"):
        self.pending_move_time = max(0.0, time.monotonic() - self.turn_started_at)
        self.animating_piece = self.logic.board[start[0]][start[1]]
        self.anim_start_pos = start
        self.anim_target_pos = end
        self.anim_promo = promo or "Q"
        self.anim_progress = 0.0
        self.anim_elapsed = 0.0

    def _handle_square_interaction(self, row, col):
        if self.logic.game_over or self.anim_progress < 1.0 or self.ai_thinking or self.promotion_pending:
            return
        if self.vs_cpu and self.logic.turn != "W":
            return
        if self.logic.selected_piece and (row, col) in self.logic.valid_moves:
            start = self.logic.selected_piece
            piece = self.logic.board[start[0]][start[1]]
            if (piece == "P" and row == 0) or (piece == "p" and row == 7):
                self.promotion_pending = (start, (row, col), self.logic.turn)
                self.logic.selected_piece = None
                self.logic.valid_moves = []
                return
            self._start_glide(start, (row, col))
            self.logic.selected_piece = None
            self.logic.valid_moves = []
        else:
            self.logic.select_square(row, col)

    def _save_match_once(self):
        if self.match_saved:
            return
        self.match_saved = True
        winner_name = self.logic.winner or "Draw"
        reason = self.logic.game_over_reason or "Completed"
        display_winner = f"{winner_name} ({reason})" if winner_name != "Draw" and reason != "Completed" else winner_name
        total_moves = len(self.logic.move_history)
        duration_mins = round((time.time() - self.match_start_wall) / 60.0, 2)
        moves = [
            {**move, "ply": index}
            for index, move in enumerate(self.logic.move_history, start=1)
        ]
        match_id = self.db.save_match_with_moves(
            white_player="Player 1",
            black_player="DeepSeek GM" if self.vs_cpu else "Player 2",
            winner=display_winner,
            total_moves=total_moves,
            duration_mins=duration_mins,
            opening=self.logic.detect_opening(),
            mode="CPU vs Player" if self.vs_cpu else "Player vs Player",
            reason=reason,
            moves=moves,
        )
        if match_id is None:
            self.analysis_status_text = "Match could not be saved; check database logs."
        elif moves:
            self._start_stockfish_analysis_thread(match_id, moves)
        else:
            self.analysis_status_text = "No moves to analyze."
        self._start_coach_review_thread()

    def _reset_game(self):
        self.match_generation += 1
        self.logic.reset()
        self.white_time = self.black_time = self.initial_time
        self.match_start_wall = time.time()
        self.turn_started_at = time.monotonic()
        self.pending_move_time = 0.0
        self.match_saved = False
        self.coach_loading = False
        self.coach_report = ""
        self.coach_status = "Idle"
        self.analysis_loading = False
        self.analysis_summary = None
        self.analysis_status_text = (
            "Stockfish ready" if self.stockfish.engine_path
            else self.stockfish.path_error
        )
        self.ai_thinking = False
        self.ai_pending_uci = None
        self.promotion_pending = None
        self.particles = []

    def run(self):
        running = True
        anim_tick = 0
        self.last_tick_time = time.time()

        while running:
            anim_tick += 1
            now = time.time()
            dt = min(0.05, max(0.001, now - self.last_tick_time))
            self.last_tick_time = now
            self._update_particles(dt)

            mouse_pos = pygame.mouse.get_pos()
            mouse_down = pygame.mouse.get_pressed()[0]

            if not self.logic.game_over and self.anim_progress >= 1.0 and not self.promotion_pending:
                if self.logic.turn == "W":
                    self.white_time = max(0.0, self.white_time - dt)
                    if self.white_time <= 0:
                        self.logic.game_over = True
                        self.logic.winner = "Black"
                        self.logic.game_over_reason = "Time Out"
                else:
                    self.black_time = max(0.0, self.black_time - dt)
                    if self.black_time <= 0:
                        self.logic.game_over = True
                        self.logic.winner = "White"
                        self.logic.game_over_reason = "Time Out"

            if self.logic.game_over and not self.match_saved:
                self._save_match_once()

            if self.vs_cpu and not self.logic.game_over and self.logic.turn == "B" and self.anim_progress >= 1.0 and not self.promotion_pending:
                if self.ai_pending_uci:
                    parsed = self.logic.parse_uci_move(self.ai_pending_uci)
                    self.ai_pending_uci = None
                    if parsed:
                        s, e, promo = parsed
                        self._start_glide(s, e, promo or "Q")
                elif not self.ai_thinking:
                    self._start_ai_thread()

            if self.anim_progress < 1.0:
                self.anim_elapsed += dt
                self.anim_progress = min(1.0, self.anim_elapsed / self.anim_duration)
                if self.anim_progress >= 1.0:
                    target_before = self.logic.board[self.anim_target_pos[0]][self.anim_target_pos[1]]
                    if target_before != ".":
                        self._spawn_capture_particles(*self.anim_target_pos)
                    if self.logic.execute_move(self.anim_start_pos, self.anim_target_pos, self.anim_promo):
                        self.logic.move_history[-1]["time_spent_seconds"] = round(self.pending_move_time, 2)
                        self.turn_started_at = time.monotonic()
                    self.animating_piece = None

            if self.promotion_pending:
                for btn, _ in self.promo_buttons.values():
                    btn.update(mouse_pos, mouse_down, dt)
            elif self.logic.game_over:
                self.btn_analytics.update(mouse_pos, mouse_down, dt)
                self.btn_rematch.update(mouse_pos, mouse_down, dt)
                self.btn_menu.update(mouse_pos, mouse_down, dt)

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    pygame.quit()
                    raise SystemExit
                elif event.type == pygame.VIDEORESIZE:
                    self.WIDTH, self.HEIGHT = max(860, event.w), max(640, event.h)
                    self.SCREEN = pygame.display.set_mode((self.WIDTH, self.HEIGHT), pygame.RESIZABLE)
                    self._compute_layout()
                elif event.type == pygame.KEYDOWN:
                    if self.promotion_pending:
                        key_map = {pygame.K_q: "Q", pygame.K_r: "R", pygame.K_b: "B", pygame.K_n: "N"}
                        if event.key in key_map:
                            s, e, _ = self.promotion_pending
                            self.promotion_pending = None
                            self._start_glide(s, e, key_map[event.key])
                    elif event.key == pygame.K_ESCAPE:
                        running = False
                    elif event.key == pygame.K_r:
                        self._reset_game()
                    elif not self.logic.game_over:
                        if event.key in (pygame.K_UP, pygame.K_w):
                            self.cursor_pos[0] = max(0, self.cursor_pos[0] - 1)
                        elif event.key in (pygame.K_DOWN, pygame.K_s):
                            self.cursor_pos[0] = min(7, self.cursor_pos[0] + 1)
                        elif event.key in (pygame.K_LEFT, pygame.K_a):
                            self.cursor_pos[1] = max(0, self.cursor_pos[1] - 1)
                        elif event.key in (pygame.K_RIGHT, pygame.K_d):
                            self.cursor_pos[1] = min(7, self.cursor_pos[1] + 1)
                        elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
                            self._handle_square_interaction(*self.cursor_pos)
                elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    if self.promotion_pending:
                        for btn, code in self.promo_buttons.values():
                            if btn.rect.collidepoint(event.pos):
                                s, e, _ = self.promotion_pending
                                self.promotion_pending = None
                                self._start_glide(s, e, code)
                                break
                    elif self.logic.game_over:
                        if self.btn_analytics.rect.collidepoint(event.pos):
                            ChessAnalyticsDashboard(screen=self.SCREEN).run()
                            running = False
                        elif self.btn_rematch.rect.collidepoint(event.pos):
                            self._reset_game()
                        elif self.btn_menu.rect.collidepoint(event.pos):
                            running = False
                    else:
                        mx, my = event.pos
                        if self.offset_x <= mx < self.offset_x + self.board_size and self.offset_y <= my < self.offset_y + self.board_size:
                            col = (mx - self.offset_x) // self.square_size
                            row = (my - self.offset_y) // self.square_size
                            self.cursor_pos = [row, col]
                            self._handle_square_interaction(row, col)

            self._draw_scene(anim_tick)
            pygame.display.flip()
            self.clock.tick(60)

    def _draw_background(self):
        self.SCREEN.fill(BG_BOTTOM)
        pygame.draw.rect(self.SCREEN, BG_TOP, pygame.Rect(0, 0, self.WIDTH, self.HEIGHT // 2))
        cx = self.offset_x + self.board_size // 2
        cy = self.offset_y + self.board_size // 2
        halo = pygame.Surface((self.board_size + 260, self.board_size + 260), pygame.SRCALPHA)
        pygame.draw.ellipse(halo, (120, 86, 52, 26), halo.get_rect())
        self.SCREEN.blit(halo, (cx - halo.get_width() // 2, cy - halo.get_height() // 2))

    def _draw_3d_board_slab(self):
        pad, depth = 22, 14
        slab = pygame.Rect(self.offset_x - pad, self.offset_y - pad, self.board_size + pad * 2, self.board_size + pad * 2)
        shadow = pygame.Surface((slab.w + 26, slab.h + depth + 26), pygame.SRCALPHA)
        pygame.draw.rect(shadow, (0, 0, 0, 140), shadow.get_rect(), border_radius=16)
        self.SCREEN.blit(shadow, (slab.x - 8, slab.y + 12))
        ext = slab.copy()
        ext.y += depth
        pygame.draw.rect(self.SCREEN, WALNUT_EDGE, ext, border_radius=10)
        pygame.draw.rect(self.SCREEN, WALNUT_DARK, slab, border_radius=10)
        pygame.draw.rect(self.SCREEN, WALNUT_MID, slab, 3, border_radius=10)
        pygame.draw.rect(self.SCREEN, BRASS_DIM, pygame.Rect(self.offset_x - 3, self.offset_y - 3, self.board_size + 6, self.board_size + 6), 2, border_radius=3)

    def _draw_eval_bar(self):
        bx, by, bh = self.offset_x - self.eval_bar_w - 28, self.offset_y, self.board_size
        rect = pygame.Rect(bx, by, self.eval_bar_w, bh)
        pygame.draw.rect(self.SCREEN, (30, 26, 22), rect, border_radius=4)
        cp = max(-900, min(900, self.logic.evaluate_material_and_position()))
        white_h = int(bh * (0.5 + cp / 1800.0))
        pygame.draw.rect(self.SCREEN, TEXT_IVORY, pygame.Rect(bx, by + bh - white_h, self.eval_bar_w, white_h), border_radius=3)
        pygame.draw.rect(self.SCREEN, PANEL_BORDER, rect, 1, border_radius=4)

    def _draw_piece(self, piece_char, cx, cy, lift=0.0):
        symbol = self.logic.get_piece_symbol_unicode(piece_char)
        is_w = piece_char.isupper()
        fill = WHITE_PIECE if is_w else BLACK_PIECE
        rim = PIECE_RIM_W if is_w else PIECE_RIM_B
        sw = int(self.square_size * (0.56 + 0.14 * lift))
        sh = int(self.square_size * (0.18 + 0.05 * lift))
        sh_surf = pygame.Surface((sw, sh), pygame.SRCALPHA)
        pygame.draw.ellipse(sh_surf, (0, 0, 0, int(115 - 45 * lift)), sh_surf.get_rect())
        self.SCREEN.blit(sh_surf, (cx - sw // 2, cy + int(self.square_size * 0.25)))
        y_off = -int(lift * 20)
        base_surf = self.font_piece.render(symbol, True, rim)
        main_surf = self.font_piece.render(symbol, True, fill)
        for dx, dy in ((-1, 1), (1, 1), (0, 2)):
            self.SCREEN.blit(base_surf, (cx - main_surf.get_width() // 2 + dx, cy - main_surf.get_height() // 2 + dy + y_off))
        self.SCREEN.blit(main_surf, (cx - main_surf.get_width() // 2, cy - main_surf.get_height() // 2 + y_off))

    def _draw_promotion_modal(self):
        overlay = pygame.Surface((self.WIDTH, self.HEIGHT), pygame.SRCALPHA)
        overlay.fill((10, 8, 6, 175))
        self.SCREEN.blit(overlay, (0, 0))

        pw, ph = 420, 186
        px, py = (self.WIDTH - pw) // 2, (self.HEIGHT - ph) // 2
        card = pygame.Rect(px, py, pw, ph)
        pygame.draw.rect(self.SCREEN, PANEL_BG, card, border_radius=12)
        pygame.draw.rect(self.SCREEN, BRASS, card, 2, border_radius=12)

        hdr = self.font_title.render("Promote Pawn", True, BRASS_BRIGHT)
        self.SCREEN.blit(hdr, (card.centerx - hdr.get_width() // 2, py + 16))
        color = self.promotion_pending[2]

        for btn, code in self.promo_buttons.values():
            face = btn.draw(self.SCREEN, self.font_small, show_label=False)
            ch = code if color == "W" else code.lower()
            sym = self.logic.get_piece_symbol_unicode(ch)
            icon_surf = self.font_promo_icon.render(sym, True, WHITE_PIECE if color == "W" else BLACK_PIECE)
            self.SCREEN.blit(icon_surf, (face.centerx - icon_surf.get_width() // 2, face.y + 8))
            lbl_surf = self.font_small.render(btn.label, True, BRASS_BRIGHT if btn.hover_t > 0.3 else TEXT_IVORY)
            self.SCREEN.blit(lbl_surf, (face.centerx - lbl_surf.get_width() // 2, face.bottom - 22))

    def _draw_coach_review_modal(self, anim_tick):
        overlay = pygame.Surface((self.WIDTH, self.HEIGHT), pygame.SRCALPHA)
        overlay.fill((10, 8, 6, 190))
        self.SCREEN.blit(overlay, (0, 0))

        card_w = min(680, self.WIDTH - 80)
        card_h = min(460, self.HEIGHT - 100)
        cx, cy = (self.WIDTH - card_w) // 2, (self.HEIGHT - card_h) // 2
        card = pygame.Rect(cx, cy, card_w, card_h)

        sh = pygame.Surface((card_w + 24, card_h + 24), pygame.SRCALPHA)
        pygame.draw.rect(sh, (0, 0, 0, 150), sh.get_rect(), border_radius=16)
        self.SCREEN.blit(sh, (cx - 12, cy + 8))
        pygame.draw.rect(self.SCREEN, PANEL_BG, card, border_radius=12)
        pygame.draw.rect(self.SCREEN, BRASS, card, 2, border_radius=12)

        result_txt = f"{self.logic.winner.upper()} WINS" if self.logic.winner != "Draw" else "MATCH DRAWN"
        res_col = EMERALD if self.logic.winner == "White" else (CORAL if self.logic.winner == "Black" else BRASS_BRIGHT)
        self.SCREEN.blit(self.font_title.render(result_txt, True, res_col), (cx + 28, cy + 22))
        meta = self.font_sub.render(
            f"{self.logic.game_over_reason}  •  {self.logic.detect_opening()}  •  {len(self.logic.move_history)} moves",
            True, TEXT_MUTED,
        )
        self.SCREEN.blit(meta, (cx + 28, cy + 56))
        pygame.draw.line(self.SCREEN, PANEL_BORDER, (cx + 28, cy + 84), (cx + card_w - 28, cy + 84), 1)

        rev_box = pygame.Rect(cx + 28, cy + 100, card_w - 56, card_h - 182)
        pygame.draw.rect(self.SCREEN, (18, 16, 14), rev_box, border_radius=8)
        pygame.draw.rect(self.SCREEN, PANEL_BORDER, rev_box, 1, border_radius=8)
        self.SCREEN.blit(self.font_coords.render("DEEPSEEK GRANDMASTER COACH REVIEW", True, BRASS), (rev_box.x + 14, rev_box.y + 12))

        if self.coach_loading:
            dots = "." * ((anim_tick // 16) % 4)
            msg = self.font_review.render(f"Analyzing critical turning points & candidate moves{dots}", True, TEXT_MUTED)
            self.SCREEN.blit(msg, (rev_box.x + 14, rev_box.y + 44))
        else:
            lines = wrap_text(self.coach_report, self.font_review, rev_box.w - 28)
            y = rev_box.y + 40
            for ln in lines:
                if y + 20 > rev_box.bottom - 34:
                    break
                if ln:
                    self.SCREEN.blit(self.font_review.render(ln, True, TEXT_IVORY), (rev_box.x + 14, y))
                y += 20

        if self.analysis_summary:
            white_accuracy = self.analysis_summary["white_accuracy"]
            black_accuracy = self.analysis_summary["black_accuracy"]
            analysis_text = (
                f"Stockfish • Accuracy W/B: {white_accuracy}% / {black_accuracy}%"
                f" • ACPL: {self.analysis_summary['white_acpl']} / {self.analysis_summary['black_acpl']}"
                f" • Blunders: {self.analysis_summary['white_blunders']} / {self.analysis_summary['black_blunders']}"
            )
        else:
            analysis_text = self.analysis_status_text
        self.SCREEN.blit(
            self.font_small.render(analysis_text[:90], True, BRASS),
            (rev_box.x + 14, rev_box.bottom - 24),
        )

        self.btn_analytics.draw(self.SCREEN, self.font_btn)
        self.btn_rematch.draw(self.SCREEN, self.font_btn)
        self.btn_menu.draw(self.SCREEN, self.font_btn)

    def _draw_scene(self, anim_tick):
        self._draw_background()
        self._draw_3d_board_slab()
        self._draw_eval_bar()

        self.SCREEN.blit(self.font_title.render("CHESSVERSE", True, TEXT_IVORY), (self.offset_x, 16))
        sub = f"{self.logic.detect_opening()}  •  {'vs DeepSeek GM' if self.vs_cpu else '1v1 Classical'}"
        self.SCREEN.blit(self.font_sub.render(sub, True, BRASS), (self.offset_x, 48))

        files, ranks = "abcdefgh", "87654321"
        king_in_check = self.logic.find_king(self.logic.turn) if self.logic.is_check else None

        for r in range(8):
            for c in range(8):
                rect = pygame.Rect(self.offset_x + c * self.square_size, self.offset_y + r * self.square_size, self.square_size, self.square_size)
                pygame.draw.rect(self.SCREEN, SQ_LIGHT if (r + c) % 2 == 0 else SQ_DARK, rect)
                if (r + c) % 2 == 0:
                    pygame.draw.line(self.SCREEN, (244, 234, 212), rect.topleft, rect.topright, 1)

                if self.logic.last_move and (r, c) in self.logic.last_move:
                    ov = pygame.Surface((self.square_size, self.square_size), pygame.SRCALPHA)
                    ov.fill(SQ_LAST_MOVE)
                    self.SCREEN.blit(ov, rect.topleft)

                if king_in_check == (r, c):
                    ov = pygame.Surface((self.square_size, self.square_size), pygame.SRCALPHA)
                    pulse = int(130 + 50 * math.sin(anim_tick * 0.14))
                    pygame.draw.circle(ov, (220, 52, 46, pulse), (self.square_size // 2, self.square_size // 2), self.square_size // 2)
                    self.SCREEN.blit(ov, rect.topleft)

                if self.logic.selected_piece == (r, c):
                    pygame.draw.rect(self.SCREEN, BRASS, rect, 3)

                if (r, c) in self.logic.valid_moves:
                    ov = pygame.Surface((self.square_size, self.square_size), pygame.SRCALPHA)
                    if self.logic.board[r][c] != ".":
                        pygame.draw.circle(ov, (206, 169, 98, 190), (self.square_size // 2, self.square_size // 2), int(self.square_size * 0.44), 4)
                    else:
                        rad = int(self.square_size * 0.15 + 2 * math.sin(anim_tick * 0.12))
                        pygame.draw.circle(ov, (46, 32, 22, 130), (self.square_size // 2, self.square_size // 2), rad)
                    self.SCREEN.blit(ov, rect.topleft)

                if c == 0:
                    rs = self.font_coords.render(ranks[r], True, BRASS)
                    self.SCREEN.blit(rs, (self.offset_x - 16, rect.centery - rs.get_height() // 2))
                if r == 7:
                    fs = self.font_coords.render(files[c], True, BRASS)
                    self.SCREEN.blit(fs, (rect.centerx - fs.get_width() // 2, self.offset_y + self.board_size + 18))

                piece_char = self.logic.board[r][c]
                if piece_char != "." and not (self.anim_progress < 1.0 and self.anim_start_pos == (r, c)):
                    self._draw_piece(piece_char, rect.centerx, rect.centery)

        if self.anim_progress < 1.0 and self.animating_piece:
            t = 1 - (1 - self.anim_progress) ** 3
            lift = math.sin(self.anim_progress * math.pi)
            sr, sc = self.anim_start_pos
            tr, tc = self.anim_target_pos
            sx = self.offset_x + sc * self.square_size + self.square_size // 2
            sy = self.offset_y + sr * self.square_size + self.square_size // 2
            tx = self.offset_x + tc * self.square_size + self.square_size // 2
            ty = self.offset_y + tr * self.square_size + self.square_size // 2
            self._draw_piece(self.animating_piece, int(sx + (tx - sx) * t), int(sy + (ty - sy) * t), lift=lift)

        for pt in self.particles:
            alpha = max(0, int(255 * (pt["life"] / pt["max_life"])))
            ps = pygame.Surface((int(pt["r"] * 2 + 2), int(pt["r"] * 2 + 2)), pygame.SRCALPHA)
            pygame.draw.circle(ps, (*pt["color"], alpha), (ps.get_width() // 2, ps.get_height() // 2), int(pt["r"]))
            self.SCREEN.blit(ps, (pt["x"] - ps.get_width() // 2, pt["y"] - ps.get_height() // 2))

        self._draw_sidebar(anim_tick)

        if self.promotion_pending:
            self._draw_promotion_modal()
        elif self.logic.game_over:
            self._draw_coach_review_modal(anim_tick)

    def _draw_sidebar(self, anim_tick):
        sx, sy, sw, sh = self.sidebar_x, self.offset_y - 22, self.sidebar_w, self.board_size + 58
        pygame.draw.rect(self.SCREEN, PANEL_BG, pygame.Rect(sx, sy, sw, sh), border_radius=10)
        pygame.draw.rect(self.SCREEN, PANEL_BORDER, pygame.Rect(sx, sy, sw, sh), 1, border_radius=10)

        bm, bs = divmod(int(self.black_time), 60)
        wm, ws = divmod(int(self.white_time), 60)
        b_box = pygame.Rect(sx + 16, sy + 16, sw - 32, 46)
        w_box = pygame.Rect(sx + 16, sy + sh - 62, sw - 32, 46)

        pygame.draw.rect(self.SCREEN, (38, 32, 26) if self.logic.turn == "B" else (22, 19, 17), b_box, border_radius=6)
        pygame.draw.rect(self.SCREEN, BRASS if self.logic.turn == "B" else PANEL_BORDER, b_box, 1, border_radius=6)
        b_label = f"Thinking{'.' * ((anim_tick // 18) % 4)}" if self.ai_thinking else ("DeepSeek GM" if self.vs_cpu else "Black")
        self.SCREEN.blit(self.font_sub.render(b_label, True, TEXT_IVORY), (b_box.x + 12, b_box.y + 13))
        bt = self.font_timer.render(f"{bm:02d}:{bs:02d}", True, BRASS if self.logic.turn == "B" else TEXT_MUTED)
        self.SCREEN.blit(bt, (b_box.right - bt.get_width() - 12, b_box.y + 11))

        pygame.draw.rect(self.SCREEN, (38, 32, 26) if self.logic.turn == "W" else (22, 19, 17), w_box, border_radius=6)
        pygame.draw.rect(self.SCREEN, BRASS if self.logic.turn == "W" else PANEL_BORDER, w_box, 1, border_radius=6)
        self.SCREEN.blit(self.font_sub.render("White (You)" if self.vs_cpu else "White", True, TEXT_IVORY), (w_box.x + 12, w_box.y + 13))
        wt = self.font_timer.render(f"{wm:02d}:{ws:02d}", True, BRASS if self.logic.turn == "W" else TEXT_MUTED)
        self.SCREEN.blit(wt, (w_box.right - wt.get_width() - 12, w_box.y + 11))

        cap_b_txt = "".join(self.logic.get_piece_symbol_unicode(p) for p in self.logic.captured_by_black)
        cap_w_txt = "".join(self.logic.get_piece_symbol_unicode(p) for p in self.logic.captured_by_white)
        self.SCREEN.blit(self.font_cap.render(cap_b_txt, True, TEXT_MUTED), (sx + 18, b_box.bottom + 8))
        self.SCREEN.blit(self.font_cap.render(cap_w_txt, True, TEXT_IVORY), (sx + 18, w_box.top - 28))

        src = self.ai.last_source if self.vs_cpu else "Local Classical Rules"
        self.SCREEN.blit(self.font_small.render(f"Engine: {src}", True, TEXT_MUTED), (sx + 18, b_box.bottom + 34))

        hist_y = b_box.bottom + 62
        pygame.draw.line(self.SCREEN, PANEL_BORDER, (sx + 16, hist_y), (sx + sw - 16, hist_y), 1)
        self.SCREEN.blit(self.font_coords.render("MOVES (SAN)", True, BRASS), (sx + 18, hist_y + 10))
        moves = self.logic.get_san_history()
        pairs = [(i // 2 + 1, moves[i], moves[i + 1] if i + 1 < len(moves) else "") for i in range(0, len(moves), 2)]
        max_rows = max(4, (w_box.top - 40 - (hist_y + 36)) // 24)
        for idx, (num, wm_s, bm_s) in enumerate(pairs[-max_rows:]):
            self.SCREEN.blit(self.font_coords.render(f"{num:>2}.  {wm_s:<8} {bm_s}", True, TEXT_IVORY), (sx + 18, hist_y + 36 + idx * 24))

        hint = self.font_small.render("R: Restart   •   Esc: Menu", True, TEXT_MUTED)
        self.SCREEN.blit(hint, (sx + sw // 2 - hint.get_width() // 2, sy + sh + 10))