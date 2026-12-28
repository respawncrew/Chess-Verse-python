import copy
from collections import Counter


PIECE_VALUES = {
    "P": 100, "N": 320, "B": 330, "R": 500, "Q": 900, "K": 20000,
}

UNICODE_MAP = {
    "K": "♔", "Q": "♕", "R": "♖", "B": "♗", "N": "♘", "P": "♙",
    "k": "♚", "q": "♛", "r": "♜", "b": "♝", "n": "♞", "p": "♟",
    ".": "",
}

OPENING_BOOK = {
    ("e2e4", "e7e5", "g1f3", "b8c6", "f1b5"): "Ruy Lopez",
    ("e2e4", "e7e5", "g1f3", "b8c6", "f1c4"): "Italian Game",
    ("e2e4", "e7e5", "g1f3", "b8c6", "d2d4"): "Scotch Game",
    ("e2e4", "e7e5", "f2f4"): "King's Gambit",
    ("e2e4", "e7e5", "g1f3", "g8f6"): "Petroff Defense",
    ("e2e4", "c7c5"): "Sicilian Defense",
    ("e2e4", "e7e6"): "French Defense",
    ("e2e4", "c7c6"): "Caro-Kann Defense",
    ("e2e4", "d7d5"): "Scandinavian Defense",
    ("e2e4", "d7d6"): "Pirc Defense",
    ("e2e4", "g7g6"): "Modern Defense",
    ("d2d4", "d7d5", "c2c4"): "Queen's Gambit",
    ("d2d4", "g8f6", "c2c4", "g7g6"): "King's Indian Defense",
    ("d2d4", "g8f6", "c2c4", "e7e6"): "Nimzo/Queen's Indian",
    ("d2d4", "d7d5", "g1f3", "g8f6", "c1f4"): "London System",
    ("d2d4", "d7d5"): "Queen's Pawn Game",
    ("c2c4",): "English Opening",
    ("g1f3",): "Reti Opening",
    ("f2f4",): "Bird's Opening",
    ("e2e4",): "King's Pawn Opening",
    ("d2d4",): "Queen's Pawn Opening",
}


class ChessGameLogic:
    def __init__(self):
        self.reset()

    def reset(self):
        self.board = self.initialize_board()
        self.turn = "W"
        self.move_history = []
        self.selected_piece = None
        self.valid_moves = []
        self.last_move = None
        self.castling_rights = {"K": True, "Q": True, "k": True, "q": True}
        self.en_passant_target = None
        self.halfmove_clock = 0
        self.fullmove_number = 1
        self.position_counts = Counter()
        self.is_check = False
        self.game_over = False
        self.winner = None
        self.game_over_reason = ""
        self.captured_by_white = []
        self.captured_by_black = []
        self._record_position()

    def initialize_board(self):
        return [
            ["r", "n", "b", "q", "k", "b", "n", "r"],
            ["p", "p", "p", "p", "p", "p", "p", "p"],
            [".", ".", ".", ".", ".", ".", ".", "."],
            [".", ".", ".", ".", ".", ".", ".", "."],
            [".", ".", ".", ".", ".", ".", ".", "."],
            [".", ".", ".", ".", ".", ".", ".", "."],
            ["P", "P", "P", "P", "P", "P", "P", "P"],
            ["R", "N", "B", "Q", "K", "B", "N", "R"],
        ]

    def clone(self):
        return copy.deepcopy(self)

    def get_piece_symbol_unicode(self, piece_char):
        return UNICODE_MAP.get(piece_char, "")

    @staticmethod
    def is_color(piece, color):
        if piece == ".":
            return False
        return piece.isupper() if color == "W" else piece.islower()

    @staticmethod
    def opposite(color):
        return "B" if color == "W" else "W"

    @staticmethod
    def rc_to_sq(row, col):
        return f"{chr(ord('a') + col)}{8 - row}"

    @staticmethod
    def sq_to_rc(sq):
        if len(sq) < 2 or sq[1] not in "12345678":
            return None
        col = ord(sq[0].lower()) - ord("a")
        row = 8 - int(sq[1])
        return (row, col) if (0 <= row < 8 and 0 <= col < 8) else None

    def find_king(self, color, board=None):
        b = board if board is not None else self.board
        target = "K" if color == "W" else "k"
        for r in range(8):
            for c in range(8):
                if b[r][c] == target:
                    return (r, c)
        return None

    def is_square_attacked(self, row, col, by_color, board=None):
        b = board if board is not None else self.board

        pawn = "P" if by_color == "W" else "p"
        pawn_row = row + 1 if by_color == "W" else row - 1
        if 0 <= pawn_row < 8:
            for dc in (-1, 1):
                pc = col + dc
                if 0 <= pc < 8 and b[pawn_row][pc] == pawn:
                    return True

        knight = "N" if by_color == "W" else "n"
        for dr, dc in ((-2, -1), (-2, 1), (-1, -2), (-1, 2), (1, -2), (1, 2), (2, -1), (2, 1)):
            nr, nc = row + dr, col + dc
            if 0 <= nr < 8 and 0 <= nc < 8 and b[nr][nc] == knight:
                return True

        king = "K" if by_color == "W" else "k"
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                if dr == 0 and dc == 0:
                    continue
                kr, kc = row + dr, col + dc
                if 0 <= kr < 8 and 0 <= kc < 8 and b[kr][kc] == king:
                    return True

        rooks = ("R", "Q") if by_color == "W" else ("r", "q")
        for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            r, c = row + dr, col + dc
            while 0 <= r < 8 and 0 <= c < 8:
                p = b[r][c]
                if p != ".":
                    if p in rooks:
                        return True
                    break
                r += dr
                c += dc

        bishops = ("B", "Q") if by_color == "W" else ("b", "q")
        for dr, dc in ((-1, -1), (-1, 1), (1, -1), (1, 1)):
            r, c = row + dr, col + dc
            while 0 <= r < 8 and 0 <= c < 8:
                p = b[r][c]
                if p != ".":
                    if p in bishops:
                        return True
                    break
                r += dr
                c += dc

        return False

    def is_in_check(self, color=None, board=None):
        c = color if color is not None else self.turn
        kp = self.find_king(c, board)
        return self.is_square_attacked(kp[0], kp[1], self.opposite(c), board) if kp else False

    def _pseudo_legal_moves(self, row, col, piece, color):
        moves = []
        p_type = piece.upper()
        enemy = self.opposite(color)

        if p_type in ("R", "B", "Q"):
            dirs = []
            if p_type in ("R", "Q"):
                dirs += [(-1, 0), (1, 0), (0, -1), (0, 1)]
            if p_type in ("B", "Q"):
                dirs += [(-1, -1), (-1, 1), (1, -1), (1, 1)]
            for dr, dc in dirs:
                r, c = row + dr, col + dc
                while 0 <= r < 8 and 0 <= c < 8:
                    t = self.board[r][c]
                    if t == ".":
                        moves.append((r, c))
                    elif self.is_color(t, enemy):
                        moves.append((r, c))
                        break
                    else:
                        break
                    r += dr
                    c += dc

        elif p_type == "N":
            for dr, dc in ((-2, -1), (-2, 1), (-1, -2), (-1, 2), (1, -2), (1, 2), (2, -1), (2, 1)):
                r, c = row + dr, col + dc
                if 0 <= r < 8 and 0 <= c < 8:
                    t = self.board[r][c]
                    if t == "." or self.is_color(t, enemy):
                        moves.append((r, c))

        elif p_type == "P":
            direction = -1 if color == "W" else 1
            start_row = 6 if color == "W" else 1
            r1 = row + direction
            if 0 <= r1 < 8 and self.board[r1][col] == ".":
                moves.append((r1, col))
                r2 = row + 2 * direction
                if row == start_row and 0 <= r2 < 8 and self.board[r2][col] == ".":
                    moves.append((r2, col))
            for dc in (-1, 1):
                c1 = col + dc
                if 0 <= r1 < 8 and 0 <= c1 < 8:
                    t = self.board[r1][c1]
                    if self.is_color(t, enemy) or self.en_passant_target == (r1, c1):
                        moves.append((r1, c1))

        elif p_type == "K":
            for dr in (-1, 0, 1):
                for dc in (-1, 0, 1):
                    if dr == 0 and dc == 0:
                        continue
                    r, c = row + dr, col + dc
                    if 0 <= r < 8 and 0 <= c < 8:
                        t = self.board[r][c]
                        if t == "." or self.is_color(t, enemy):
                            moves.append((r, c))

            if not self.is_in_check(color):
                home = 7 if color == "W" else 0
                if row == home and col == 4:
                    ks_key = "K" if color == "W" else "k"
                    qs_key = "Q" if color == "W" else "q"
                    rook_char = "R" if color == "W" else "r"
                    if (
                        self.castling_rights.get(ks_key)
                        and self.board[home][7] == rook_char
                        and self.board[home][5] == "."
                        and self.board[home][6] == "."
                        and not self.is_square_attacked(home, 5, enemy)
                        and not self.is_square_attacked(home, 6, enemy)
                    ):
                        moves.append((home, 6))
                    if (
                        self.castling_rights.get(qs_key)
                        and self.board[home][0] == rook_char
                        and self.board[home][1] == "."
                        and self.board[home][2] == "."
                        and self.board[home][3] == "."
                        and not self.is_square_attacked(home, 3, enemy)
                        and not self.is_square_attacked(home, 2, enemy)
                    ):
                        moves.append((home, 2))
        return moves

    def _apply_on_board_copy(self, sr, sc, er, ec):
        b = [r[:] for r in self.board]
        piece = b[sr][sc]
        b[er][ec] = piece
        b[sr][sc] = "."
        if piece.upper() == "P" and (er, ec) == self.en_passant_target and sc != ec:
            b[sr][ec] = "."
        if piece.upper() == "K" and abs(ec - sc) == 2:
            if ec == 6:
                b[sr][5], b[sr][7] = b[sr][7], "."
            elif ec == 2:
                b[sr][3], b[sr][0] = b[sr][0], "."
        return b

    def calculate_legal_moves(self, row, col, piece=None):
        if piece is None:
            piece = self.board[row][col]
        if piece == ".":
            return []
        color = "W" if piece.isupper() else "B"
        legal = []
        for er, ec in self._pseudo_legal_moves(row, col, piece, color):
            if not self.is_in_check(color, self._apply_on_board_copy(row, col, er, ec)):
                legal.append((er, ec))
        return legal

    def get_all_legal_moves(self, color=None):
        c = color if color is not None else self.turn
        all_moves = []
        for r in range(8):
            for col in range(8):
                p = self.board[r][col]
                if self.is_color(p, c):
                    for er, ec in self.calculate_legal_moves(r, col, p):
                        all_moves.append(((r, col), (er, ec)))
        return all_moves

    def get_all_legal_uci_moves(self, color=None):
        c = color if color is not None else self.turn
        uci_list = []
        for (sr, sc), (er, ec) in self.get_all_legal_moves(c):
            p = self.board[sr][sc]
            base = f"{self.rc_to_sq(sr, sc)}{self.rc_to_sq(er, ec)}"
            uci_list.append(base + "q" if (p.upper() == "P" and er in (0, 7)) else base)
        return uci_list

    def parse_uci_move(self, uci_str):
        if not uci_str:
            return None
        cleaned = "".join(ch for ch in uci_str.strip() if ch.isalnum()).lower()
        if len(cleaned) < 4:
            return None
        start = self.sq_to_rc(cleaned[0:2])
        end = self.sq_to_rc(cleaned[2:4])
        if not start or not end:
            return None
        promo = cleaned[4].upper() if len(cleaned) >= 5 and cleaned[4] in "qrbn" else None
        return start, end, promo

    def select_square(self, row, col):
        if self.game_over:
            return False
        piece = self.board[row][col]
        if self.is_color(piece, self.turn):
            self.selected_piece = (row, col)
            self.valid_moves = self.calculate_legal_moves(row, col, piece)
            return True
        self.selected_piece = None
        self.valid_moves = []
        return False

    def _position_key(self):
        rows = ["".join(r) for r in self.board]
        castle = "".join(k for k in ("K", "Q", "k", "q") if self.castling_rights.get(k)) or "-"
        ep = self.rc_to_sq(*self.en_passant_target) if self.en_passant_target else "-"
        return f"{'/'.join(rows)} {self.turn} {castle} {ep}"

    def _record_position(self):
        self.position_counts[self._position_key()] += 1

    def to_fen(self):
        fen_rows = []
        for r in range(8):
            empty = 0
            line = ""
            for c in range(8):
                p = self.board[r][c]
                if p == ".":
                    empty += 1
                else:
                    if empty:
                        line += str(empty)
                        empty = 0
                    line += p
            if empty:
                line += str(empty)
            fen_rows.append(line)
        castle = "".join(k for k in ("K", "Q", "k", "q") if self.castling_rights.get(k)) or "-"
        ep = self.rc_to_sq(*self.en_passant_target) if self.en_passant_target else "-"
        active = "w" if self.turn == "W" else "b"
        return f"{'/'.join(fen_rows)} {active} {castle} {ep} {self.halfmove_clock} {self.fullmove_number}"

    def get_uci_history(self):
        return [m["uci"] for m in self.move_history]

    def get_san_history(self):
        return [m["san"] for m in self.move_history]

    def detect_opening(self):
        uci = tuple(self.get_uci_history())
        best, best_len = "Standard Opening", 0
        for seq, name in OPENING_BOOK.items():
            if len(uci) >= len(seq) and uci[:len(seq)] == seq and len(seq) > best_len:
                best, best_len = name, len(seq)
        return best

    def _build_san(self, start, end, piece, captured, is_castle, is_promo, promo_char):
        _, sc = start
        er, ec = end
        if is_castle == "K":
            return "O-O"
        if is_castle == "Q":
            return "O-O-O"
        p_upper = piece.upper()
        end_sq = self.rc_to_sq(er, ec)
        if p_upper == "P":
            san = f"{chr(ord('a') + sc)}x{end_sq}" if captured != "." else end_sq
        else:
            san = f"{p_upper}{'x' if captured != '.' else ''}{end_sq}"
        if is_promo:
            san += f"={promo_char.upper()}"
        return san

    def is_insufficient_material(self):
        pieces = [
            self.board[r][c].upper()
            for r in range(8) for c in range(8)
            if self.board[r][c] not in (".", "K", "k")
        ]
        if not pieces or pieces in (["N"], ["B"]):
            return True
        if sorted(pieces) == ["B", "B"]:
            b_colors = [(r + c) % 2 for r in range(8) for c in range(8) if self.board[r][c].upper() == "B"]
            if len(b_colors) == 2 and b_colors[0] == b_colors[1]:
                return True
        return False

    def execute_move(self, start_pos, end_pos, promotion_piece="Q"):
        sr, sc = start_pos
        er, ec = end_pos
        piece = self.board[sr][sc]
        if piece == "." or not self.is_color(piece, self.turn):
            return False
        if (er, ec) not in self.calculate_legal_moves(sr, sc, piece):
            return False

        fen_before = self.to_fen()
        captured_piece = self.board[er][ec]
        is_en_passant = False
        is_castle = None
        is_promo = False

        if piece.upper() == "P" and (er, ec) == self.en_passant_target and sc != ec:
            is_en_passant = True
            captured_piece = self.board[sr][ec]
            self.board[sr][ec] = "."

        if piece.upper() == "K" and abs(ec - sc) == 2:
            if ec == 6:
                is_castle = "K"
                self.board[sr][5], self.board[sr][7] = self.board[sr][7], "."
            elif ec == 2:
                is_castle = "Q"
                self.board[sr][3], self.board[sr][0] = self.board[sr][0], "."

        self.board[er][ec] = piece
        self.board[sr][sc] = "."

        if captured_piece != ".":
            if self.turn == "W":
                self.captured_by_white.append(captured_piece)
            else:
                self.captured_by_black.append(captured_piece)

        promo_char = promotion_piece.upper() if promotion_piece and promotion_piece.upper() in ("Q", "R", "B", "N") else "Q"
        if piece == "P" and er == 0:
            self.board[er][ec] = promo_char
            is_promo = True
        elif piece == "p" and er == 7:
            self.board[er][ec] = promo_char.lower()
            is_promo = True

        if piece == "K":
            self.castling_rights["K"] = self.castling_rights["Q"] = False
        elif piece == "k":
            self.castling_rights["k"] = self.castling_rights["q"] = False
        for pos, key in [((7, 0), "Q"), ((7, 7), "K"), ((0, 0), "q"), ((0, 7), "k")]:
            if start_pos == pos or end_pos == pos:
                self.castling_rights[key] = False

        self.en_passant_target = ((sr + er) // 2, sc) if (piece.upper() == "P" and abs(er - sr) == 2) else None
        self.halfmove_clock = 0 if (piece.upper() == "P" or captured_piece != ".") else self.halfmove_clock + 1
        if self.turn == "B":
            self.fullmove_number += 1

        san = self._build_san(start_pos, end_pos, piece, captured_piece, is_castle, is_promo, promo_char)
        uci = f"{self.rc_to_sq(sr, sc)}{self.rc_to_sq(er, ec)}{promo_char.lower() if is_promo else ''}"

        prev_turn = self.turn
        self.turn = self.opposite(self.turn)
        self.last_move = (start_pos, end_pos)
        self.selected_piece = None
        self.valid_moves = []

        self.is_check = self.is_in_check(self.turn)
        legal_next = self.get_all_legal_moves(self.turn)
        self._record_position()

        if len(legal_next) == 0:
            self.game_over = True
            if self.is_check:
                self.winner = "White" if prev_turn == "W" else "Black"
                self.game_over_reason = "Checkmate"
                san += "#"
            else:
                self.winner = "Draw"
                self.game_over_reason = "Stalemate"
        else:
            if self.is_check:
                san += "+"
            if self.halfmove_clock >= 100:
                self.game_over = True
                self.winner = "Draw"
                self.game_over_reason = "50-Move Rule"
            elif self.position_counts[self._position_key()] >= 3:
                self.game_over = True
                self.winner = "Draw"
                self.game_over_reason = "Threefold Repetition"
            elif self.is_insufficient_material():
                self.game_over = True
                self.winner = "Draw"
                self.game_over_reason = "Insufficient Material"

        self.move_history.append({
            "start": start_pos, "end": end_pos, "piece": piece,
            "captured": captured_piece, "is_en_passant": is_en_passant,
            "is_castle": is_castle, "is_promo": is_promo,
            "san": san, "uci": uci, "color": prev_turn,
            "fen_before": fen_before, "fen_after": self.to_fen(),
            "time_spent_seconds": 0.0,
        })
        return True

    def evaluate_material_and_position(self):
        score = 0
        for r in range(8):
            for c in range(8):
                p = self.board[r][c]
                if p == ".":
                    continue
                val = PIECE_VALUES.get(p.upper(), 0)
                if p.upper() in ("P", "N", "B", "Q"):
                    val += int((7.0 - (abs(3.5 - r) + abs(3.5 - c))) * 4)
                score += val if p.isupper() else -val
        return score

    def get_algebraic_notation(self, move):
        if isinstance(move, dict):
            return move.get("san", "")
        start, end, piece = move
        sr, sc = start
        er, ec = end
        start_sq, end_sq = self.rc_to_sq(sr, sc), self.rc_to_sq(er, ec)
        if piece.upper() == "P":
            return f"{start_sq[0]}x{end_sq}" if sc != ec else end_sq
        return f"{piece.upper()}{end_sq}"