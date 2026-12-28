import os
import sys
import math

current_dir = os.path.dirname(os.path.abspath(__file__))
if current_dir not in sys.path:
    sys.path.insert(0, current_dir)

import pygame
from ui.board_ui import ChessUI
from ui.dashboard_ui import ChessAnalyticsDashboard

pygame.init()
WIDTH, HEIGHT = 1140, 800
screen = pygame.display.set_mode((WIDTH, HEIGHT), pygame.RESIZABLE)
pygame.display.set_caption("ChessVerse // Grandmaster Edition")
clock = pygame.time.Clock()

BG = (18, 16, 14)
CARD = (28, 25, 22)
CARD_HOVER = (40, 34, 28)
BORDER = (72, 58, 44)
BRASS = (206, 169, 98)
IVORY = (242, 236, 224)
MUTED = (164, 152, 136)

font_brand = pygame.font.SysFont("Georgia", 52, bold=True)
font_sub = pygame.font.SysFont("Segoe UI", 16)
font_btn = pygame.font.SysFont("Georgia", 20, bold=True)
font_desc = pygame.font.SysFont("Segoe UI", 13)
font_footer = pygame.font.SysFont("Segoe UI", 12)


def draw_subtle_3d_tiles(surf, tick):
    w, h = surf.get_size()
    tile = 76
    offset = int(math.sin(tick * 0.008) * 18)
    for r in range(-1, h // tile + 2):
        for c in range(-1, w // tile + 2):
            if (r + c) % 2 == 0:
                rect = pygame.Rect(c * tile + offset, r * tile, tile, tile)
                pygame.draw.rect(surf, (24, 21, 18), rect)


def fade_out(surf):
    w, h = surf.get_size()
    overlay = pygame.Surface((w, h))
    overlay.fill(BG)
    for alpha in range(0, 255, 32):
        overlay.set_alpha(alpha)
        surf.blit(overlay, (0, 0))
        pygame.display.flip()
        pygame.time.delay(10)


def main():
    global screen
    options = [
        ("Play vs Player", "Local 1v1 classical match with real clocks, castling & en passant"),
        ("Play vs DeepSeek GM", "Grandmaster prompt + strict legal-move validation + Alpha-Beta fallback"),
        ("Match Analytics", "Stockfish move quality, player metrics & six analytics graphs"),
    ]
    tick = 0
    running = True

    while running:
        tick += 1
        w, h = screen.get_size()
        mx, my = pygame.mouse.get_pos()

        screen.fill(BG)
        draw_subtle_3d_tiles(screen, tick)

        # Warm spotlight behind title
        glow = pygame.Surface((620, 260), pygame.SRCALPHA)
        pygame.draw.ellipse(glow, (140, 102, 58, 30), glow.get_rect())
        screen.blit(glow, (w // 2 - 310, int(h * 0.12)))

        title = font_brand.render("CHESSVERSE", True, IVORY)
        sub = font_sub.render("Stockfish Move Analysis  •  Match Trends  •  Interactive Explorer", True, BRASS)
        screen.blit(title, (w // 2 - title.get_width() // 2, int(h * 0.18)))
        screen.blit(sub, (w // 2 - sub.get_width() // 2, int(h * 0.18) + 64))
        pygame.draw.line(screen, BORDER, (w // 2 - 180, int(h * 0.18) + 104), (w // 2 + 180, int(h * 0.18) + 104), 1)

        card_w, card_h = min(540, w - 80), 82
        start_y = int(h * 0.39)
        hover_idx = -1
        card_rects = []

        for i, (label, desc) in enumerate(options):
            rect = pygame.Rect(w // 2 - card_w // 2, start_y + i * 102, card_w, card_h)
            card_rects.append(rect)
            is_hover = rect.collidepoint(mx, my)
            if is_hover:
                hover_idx = i
            pygame.draw.rect(screen, CARD_HOVER if is_hover else CARD, rect, border_radius=10)
            pygame.draw.rect(screen, BRASS if is_hover else BORDER, rect, 2 if is_hover else 1, border_radius=10)

            lt = font_btn.render(label, True, BRASS if is_hover else IVORY)
            dt_surf = font_desc.render(desc, True, MUTED)
            screen.blit(lt, (rect.x + 26, rect.y + 16))
            screen.blit(dt_surf, (rect.x + 26, rect.y + 46))

        footer = font_footer.render("Developed by Vansh, Lakshay, Ujjwal & Yash  •  School Project Edition", True, MUTED)
        screen.blit(footer, (w // 2 - footer.get_width() // 2, h - 42))

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                sys.exit()
            elif event.type == pygame.VIDEORESIZE:
                screen = pygame.display.set_mode((max(860, event.w), max(640, event.h)), pygame.RESIZABLE)
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and hover_idx != -1:
                fade_out(screen)
                if hover_idx == 0:
                    ChessUI(vs_cpu=False).run()
                elif hover_idx == 1:
                    ChessUI(vs_cpu=True).run()
                elif hover_idx == 2:
                    ChessAnalyticsDashboard(screen=screen).run()
                screen = pygame.display.set_mode((w, h), pygame.RESIZABLE)

        pygame.display.flip()
        clock.tick(60)


if __name__ == "__main__":
    main()