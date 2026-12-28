import os
import math
import re
import sqlite3
import pandas as pd

try:
    import mysql.connector
    MYSQL_AVAILABLE = True
except ImportError:
    MYSQL_AVAILABLE = False

from .deepseek_ai import load_dotenv
from .match_analytics import MatchAnalyticsEngine, DEFAULT_CSV_PATH, EXPECTED_COLUMNS


ANALYSIS_COLUMN_DEFINITIONS = {
    "analysis_status": ("TEXT NOT NULL DEFAULT 'legacy'", "VARCHAR(20) NOT NULL DEFAULT 'legacy'"),
    "analysis_engine": ("TEXT NOT NULL DEFAULT ''", "VARCHAR(100) NOT NULL DEFAULT ''"),
    "analysis_error": ("TEXT NOT NULL DEFAULT ''", "VARCHAR(255) NOT NULL DEFAULT ''"),
    "white_accuracy": ("REAL", "FLOAT NULL"),
    "black_accuracy": ("REAL", "FLOAT NULL"),
    "white_acpl": ("REAL", "FLOAT NULL"),
    "black_acpl": ("REAL", "FLOAT NULL"),
    "white_blunders": ("INTEGER NOT NULL DEFAULT 0", "INT NOT NULL DEFAULT 0"),
    "black_blunders": ("INTEGER NOT NULL DEFAULT 0", "INT NOT NULL DEFAULT 0"),
}


class ChessDBManager:
    """
    MySQL-first match storage with a transactional SQLite fallback and CSV export.
    """

    def __init__(self, csv_path=None):
        load_dotenv()
        self.csv_path = os.path.abspath(csv_path or DEFAULT_CSV_PATH)
        self.data_dir = os.path.dirname(self.csv_path)
        if self.data_dir:
            os.makedirs(self.data_dir, exist_ok=True)
        self.sqlite_path = os.path.join(self.data_dir, "chess_verse.db")

        self.host = os.environ.get("MYSQL_HOST", "localhost").strip() or "localhost"
        self.user = os.environ.get("MYSQL_USER", "root").strip() or "root"
        self.env_password = os.environ.get("MYSQL_PASSWORD", "").strip()
        self.database_name = os.environ.get("MYSQL_DB", "chess_verse").strip() or "chess_verse"

        if not re.fullmatch(r"[A-Za-z0-9_$]+", self.database_name):
            raise ValueError("MYSQL_DB may contain only letters, numbers, underscores, and dollar signs.")

        self.mysql_connected = False
        self.db_mode = "CSV"
        self.analytics = MatchAnalyticsEngine(self.csv_path)

        self.init_database()

    def get_connection(self, use_db=True):
        if not MYSQL_AVAILABLE or not self.env_password:
            return None
        cfg = {
            "host": self.host,
            "user": self.user,
            "password": self.env_password,
            "connection_timeout": 2,
        }
        if use_db:
            cfg["database"] = self.database_name
        return mysql.connector.connect(**cfg)

    def _connect_sqlite(self):
        conn = sqlite3.connect(self.sqlite_path, timeout=10)
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 5000")
        return conn

    def _init_sqlite(self):
        conn = self._connect_sqlite()
        cur = conn.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS matches (
                match_id INTEGER PRIMARY KEY AUTOINCREMENT,
                white_player TEXT NOT NULL,
                black_player TEXT NOT NULL,
                winner TEXT NOT NULL,
                total_moves INTEGER NOT NULL DEFAULT 0,
                duration_mins REAL NOT NULL DEFAULT 0.0,
                accuracy REAL NOT NULL DEFAULT 0.0,
                opening TEXT NOT NULL DEFAULT 'Standard Opening',
                mode TEXT NOT NULL DEFAULT 'Player vs Player',
                reason TEXT NOT NULL DEFAULT 'Completed',
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        cur.execute("PRAGMA table_info(matches)")
        existing_columns = {row[1] for row in cur.fetchall()}
        missing_columns = {
            "white_player": "TEXT NOT NULL DEFAULT 'Player 1'",
            "black_player": "TEXT NOT NULL DEFAULT 'Player 2'",
            "total_moves": "INTEGER NOT NULL DEFAULT 0",
            "mode": "TEXT NOT NULL DEFAULT 'Player vs Player'",
            "reason": "TEXT NOT NULL DEFAULT 'Completed'",
        }
        missing_columns.update({
            name: definitions[0]
            for name, definitions in ANALYSIS_COLUMN_DEFINITIONS.items()
        })
        for column, definition in missing_columns.items():
            if column not in existing_columns:
                cur.execute(f"ALTER TABLE matches ADD COLUMN {column} {definition}")
        cur.execute("""
            CREATE TABLE IF NOT EXISTS match_moves (
                match_id INTEGER NOT NULL,
                ply INTEGER NOT NULL,
                color TEXT NOT NULL CHECK (color IN ('W', 'B')),
                uci TEXT NOT NULL,
                san TEXT NOT NULL,
                fen_before TEXT NOT NULL,
                fen_after TEXT NOT NULL,
                time_spent_seconds REAL NOT NULL DEFAULT 0,
                best_move_uci TEXT NOT NULL DEFAULT '',
                score_before_cp INTEGER,
                score_after_cp INTEGER,
                centipawn_loss INTEGER,
                classification TEXT NOT NULL DEFAULT 'pending',
                accuracy REAL,
                analysis_depth INTEGER,
                analysis_engine TEXT NOT NULL DEFAULT '',
                PRIMARY KEY (match_id, ply),
                FOREIGN KEY (match_id) REFERENCES matches(match_id) ON DELETE CASCADE
            )
        """)
        cur.execute("CREATE INDEX IF NOT EXISTS idx_matches_timestamp ON matches(timestamp)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_match_moves_match_color ON match_moves(match_id, color)")
        cur.execute("""
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version INTEGER PRIMARY KEY,
                applied_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        cur.execute("INSERT OR IGNORE INTO schema_migrations (version) VALUES (2)")
        conn.commit()
        cur.close()
        conn.close()

    @staticmethod
    def _ensure_mysql_match_columns(cur):
        cur.execute("SHOW COLUMNS FROM matches")
        existing_columns = {row[0].lower() for row in cur.fetchall()}
        missing_columns = {
            "white_player": "VARCHAR(64) NOT NULL DEFAULT 'Player 1'",
            "black_player": "VARCHAR(64) NOT NULL DEFAULT 'Player 2'",
            "total_moves": "INT NOT NULL DEFAULT 0",
            "mode": "VARCHAR(50) NOT NULL DEFAULT 'Player vs Player'",
            "reason": "VARCHAR(64) NOT NULL DEFAULT 'Completed'",
        }
        missing_columns.update({
            name: definitions[1]
            for name, definitions in ANALYSIS_COLUMN_DEFINITIONS.items()
        })
        for column, definition in missing_columns.items():
            if column not in existing_columns:
                cur.execute(f"ALTER TABLE matches ADD COLUMN `{column}` {definition}")

    @staticmethod
    def _ensure_mysql_analytics_tables(cur):
        cur.execute("""
            CREATE TABLE IF NOT EXISTS match_moves (
                match_id INT NOT NULL,
                ply INT NOT NULL,
                color CHAR(1) NOT NULL,
                uci VARCHAR(8) NOT NULL,
                san VARCHAR(16) NOT NULL,
                fen_before VARCHAR(120) NOT NULL,
                fen_after VARCHAR(120) NOT NULL,
                time_spent_seconds DOUBLE NOT NULL DEFAULT 0,
                best_move_uci VARCHAR(8) NOT NULL DEFAULT '',
                score_before_cp INT NULL,
                score_after_cp INT NULL,
                centipawn_loss INT NULL,
                classification VARCHAR(16) NOT NULL DEFAULT 'pending',
                accuracy FLOAT NULL,
                analysis_depth INT NULL,
                analysis_engine VARCHAR(100) NOT NULL DEFAULT '',
                PRIMARY KEY (match_id, ply),
                KEY idx_match_moves_match_color (match_id, color),
                CONSTRAINT fk_match_moves_match
                    FOREIGN KEY (match_id) REFERENCES matches(match_id) ON DELETE CASCADE
            ) ENGINE=InnoDB
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version INT PRIMARY KEY,
                applied_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
            ) ENGINE=InnoDB
        """)
        cur.execute("INSERT IGNORE INTO schema_migrations (version) VALUES (%s)", (2,))
        cur.execute("SHOW INDEX FROM matches")
        index_names = {row[2] for row in cur.fetchall()}
        if "idx_matches_timestamp" not in index_names:
            cur.execute("CREATE INDEX idx_matches_timestamp ON matches (`timestamp`)")

    def _sync_csv_into_mysql_if_empty(self):
        """Teacher ke PC pe fresh MySQL DB milne par CSV ke purane matches auto-import karta hai."""
        if not os.path.exists(self.csv_path) or os.path.getsize(self.csv_path) == 0:
            return
        conn = None
        cur = None
        try:
            conn = self.get_connection(use_db=True)
            if not conn:
                return
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*) FROM matches")
            if cur.fetchone()[0] == 0:
                df = self.analytics.load_data()
                if not df.empty:
                    rows = [
                        (
                            str(r["white_player"]), str(r["black_player"]), str(r["winner"]),
                            int(r["total_moves"]), float(r["duration_mins"]), float(r["accuracy"]),
                            str(r["opening"]), str(r["mode"]), str(r["reason"]),
                        )
                        for _, r in df.iterrows()
                    ]
                    cur.executemany(
                        """
                        INSERT INTO matches
                            (white_player, black_player, winner, total_moves, duration_mins, accuracy, opening, mode, reason)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                        """,
                        rows,
                    )
                    conn.commit()
                    print(f"--> Auto-imported {len(rows)} matches from CSV into MySQL!")
        except Exception as e:
            print(f"--> CSV->MySQL sync skipped: {e}")
        finally:
            if cur:
                cur.close()
            if conn:
                conn.close()

    def init_database(self):
        try:
            self._init_sqlite()
        except Exception as e:
            print(f"--> SQLite init warning: {e}")

        if MYSQL_AVAILABLE:
            conn = None
            cur = None
            server_conn = None
            server_cur = None
            try:
                try:
                    conn = self.get_connection(use_db=True)
                except mysql.connector.Error:
                    server_conn = self.get_connection(use_db=False)
                    if server_conn is None:
                        raise
                    server_cur = server_conn.cursor()
                    server_cur.execute(f"CREATE DATABASE IF NOT EXISTS `{self.database_name}`")
                    server_conn.commit()
                    conn = self.get_connection(use_db=True)
                if conn is None:
                    raise RuntimeError("MySQL credentials are not configured.")

                cur = conn.cursor()
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS matches (
                        match_id INT AUTO_INCREMENT PRIMARY KEY,
                        white_player VARCHAR(64) NOT NULL,
                        black_player VARCHAR(64) NOT NULL,
                        winner VARCHAR(64) NOT NULL,
                        total_moves INT NOT NULL DEFAULT 0,
                        duration_mins FLOAT NOT NULL DEFAULT 0.0,
                        accuracy FLOAT NOT NULL DEFAULT 0.0,
                        opening VARCHAR(100) NOT NULL DEFAULT 'Standard Opening',
                        mode VARCHAR(50) NOT NULL DEFAULT 'Player vs Player',
                        reason VARCHAR(64) NOT NULL DEFAULT 'Completed',
                        timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    ) ENGINE=InnoDB
                """)
                self._ensure_mysql_match_columns(cur)
                self._ensure_mysql_analytics_tables(cur)
                conn.commit()
                self.mysql_connected = True
                self.db_mode = "MySQL"
                print(f"--> Database Mode: MySQL ({self.database_name}) auto-connected!")
            except Exception as e:
                print(f"--> MySQL unavailable ({e}).")
            finally:
                if cur:
                    cur.close()
                if conn:
                    conn.close()
                if server_cur:
                    server_cur.close()
                if server_conn:
                    server_conn.close()

        if self.mysql_connected:
            self._sync_csv_into_mysql_if_empty()
        else:
            self.db_mode = "SQLite (Auto)"
            print("--> Database Mode: SQLite + CSV (MySQL not detected; will auto-switch if present).")

    def save_match(
        self,
        white_player="Player 1",
        black_player="DeepSeek GM",
        winner="Draw",
        total_moves=0,
        duration_mins=0.0,
        accuracy=0.0,
        opening="Standard Opening",
        mode="Player vs Player",
        reason="Completed",
    ):
        return self.save_match_with_moves(
            white_player=white_player,
            black_player=black_player,
            winner=winner,
            total_moves=total_moves,
            duration_mins=duration_mins,
            accuracy=accuracy,
            opening=opening,
            mode=mode,
            reason=reason,
            moves=[],
        ) is not None

    @staticmethod
    def _normalize_match_values(total_moves, duration_mins, accuracy):
        try:
            moves_value = max(0, int(total_moves))
            duration_value = max(0.0, float(duration_mins))
            accuracy_value = float(str(accuracy).replace("%", "").strip())
        except (TypeError, ValueError, OverflowError) as error:
            raise ValueError("Match metrics must be valid numeric values.") from error
        if not math.isfinite(duration_value) or not math.isfinite(accuracy_value):
            raise ValueError("Match metrics must be finite numbers.")
        return moves_value, round(duration_value, 2), round(min(100.0, max(0.0, accuracy_value)), 1)

    @staticmethod
    def _move_insert_rows(match_id, moves):
        rows = []
        for index, move in enumerate(moves, start=1):
            rows.append((
                match_id,
                int(move.get("ply", index)),
                str(move["color"]),
                str(move["uci"]),
                str(move["san"]),
                str(move["fen_before"]),
                str(move["fen_after"]),
                max(0.0, float(move.get("time_spent_seconds", 0.0))),
            ))
        return rows

    def save_match_with_moves(
        self,
        *,
        white_player="Player 1",
        black_player="DeepSeek GM",
        winner="Draw",
        total_moves=0,
        duration_mins=0.0,
        accuracy=0.0,
        opening="Standard Opening",
        mode="Player vs Player",
        reason="Completed",
        moves,
    ):
        moves_value, duration_value, accuracy_value = self._normalize_match_values(
            total_moves, duration_mins, accuracy
        )
        move_records = list(moves)
        analysis_status = "pending" if move_records else "unavailable"
        values = (
            str(white_player), str(black_player), str(winner), moves_value, duration_value,
            accuracy_value, str(opening), str(mode), str(reason), analysis_status,
        )

        if self.mysql_connected:
            match_id = self._save_mysql_match(values, move_records)
            if match_id is not None:
                self.export_mysql_to_csv()
                return match_id

        match_id = self._save_sqlite_match(values, move_records)
        if match_id is not None:
            self.export_sqlite_to_csv()
        return match_id

    def _save_mysql_match(self, values, move_rows):
        conn = None
        cur = None
        try:
            conn = self.get_connection(use_db=True)
            if conn is None:
                return None
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO matches
                    (white_player, black_player, winner, total_moves, duration_mins, accuracy,
                     opening, mode, reason, analysis_status)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                values,
            )
            match_id = int(cur.lastrowid)
            if move_rows:
                cur.executemany(
                    """
                    INSERT INTO match_moves
                        (match_id, ply, color, uci, san, fen_before, fen_after, time_spent_seconds)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    self._move_insert_rows(match_id, move_rows),
                )
            conn.commit()
            return match_id
        except Exception as error:
            if conn:
                conn.rollback()
            self.mysql_connected = False
            self.db_mode = "SQLite (Auto)"
            print(f"--> MySQL match save failed; falling back to SQLite: {error}")
            return None
        finally:
            if cur:
                cur.close()
            if conn:
                conn.close()

    def _save_sqlite_match(self, values, move_rows):
        conn = None
        cur = None
        try:
            conn = self._connect_sqlite()
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO matches
                    (white_player, black_player, winner, total_moves, duration_mins, accuracy,
                     opening, mode, reason, analysis_status)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                values,
            )
            match_id = int(cur.lastrowid)
            if move_rows:
                cur.executemany(
                    """
                    INSERT INTO match_moves
                        (match_id, ply, color, uci, san, fen_before, fen_after, time_spent_seconds)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    self._move_insert_rows(match_id, move_rows),
                )
            conn.commit()
            return match_id
        except Exception as error:
            if conn:
                conn.rollback()
            print(f"--> SQLite match save error: {error}")
            return None
        finally:
            if cur:
                cur.close()
            if conn:
                conn.close()

    def save_engine_analysis(self, match_id, analysis):
        summary = analysis["summary"]
        move_results = analysis["moves"]
        values = (
            summary["accuracy"],
            summary["white_accuracy"],
            summary["black_accuracy"],
            summary["white_acpl"],
            summary["black_acpl"],
            summary["white_blunders"],
            summary["black_blunders"],
            analysis["engine"],
            match_id,
        )

        if self.mysql_connected:
            conn = None
            cur = None
            try:
                conn = self.get_connection(use_db=True)
                cur = conn.cursor()
                self._validate_analysis_moves(cur, match_id, move_results, "%s")
                cur.executemany(
                    """
                    UPDATE match_moves
                    SET best_move_uci=%s, score_before_cp=%s, score_after_cp=%s,
                        centipawn_loss=%s, classification=%s, accuracy=%s,
                        analysis_depth=%s, analysis_engine=%s
                    WHERE match_id=%s AND ply=%s
                    """,
                    [(
                        row["best_move_uci"], row["score_before_cp"], row["score_after_cp"],
                        row["centipawn_loss"], row["classification"], row["accuracy"],
                        row["analysis_depth"], row["analysis_engine"], match_id, row["ply"],
                    ) for row in move_results],
                )
                cur.execute(
                    """
                    UPDATE matches
                    SET accuracy=%s, white_accuracy=%s, black_accuracy=%s,
                        white_acpl=%s, black_acpl=%s, white_blunders=%s,
                        black_blunders=%s, analysis_engine=%s,
                        analysis_status='complete', analysis_error=''
                    WHERE match_id=%s
                    """,
                    values,
                )
                if cur.rowcount != 1:
                    raise ValueError(f"Match {match_id} was not found for analysis update.")
                conn.commit()
            except Exception as error:
                if conn:
                    conn.rollback()
                print(f"--> MySQL analysis save failed: {error}")
                return False
            finally:
                if cur:
                    cur.close()
                if conn:
                    conn.close()
            self.export_mysql_to_csv()
            return True

        conn = None
        cur = None
        try:
            conn = self._connect_sqlite()
            cur = conn.cursor()
            self._validate_analysis_moves(cur, match_id, move_results, "?")
            cur.executemany(
                """
                UPDATE match_moves
                SET best_move_uci=?, score_before_cp=?, score_after_cp=?,
                    centipawn_loss=?, classification=?, accuracy=?,
                    analysis_depth=?, analysis_engine=?
                WHERE match_id=? AND ply=?
                """,
                [(
                    row["best_move_uci"], row["score_before_cp"], row["score_after_cp"],
                    row["centipawn_loss"], row["classification"], row["accuracy"],
                    row["analysis_depth"], row["analysis_engine"], match_id, row["ply"],
                ) for row in move_results],
            )
            cur.execute(
                """
                UPDATE matches
                SET accuracy=?, white_accuracy=?, black_accuracy=?,
                    white_acpl=?, black_acpl=?, white_blunders=?,
                    black_blunders=?, analysis_engine=?,
                    analysis_status='complete', analysis_error=''
                WHERE match_id=?
                """,
                values,
            )
            if cur.rowcount != 1:
                raise ValueError(f"Match {match_id} was not found for analysis update.")
            conn.commit()
        except Exception as error:
            if conn:
                conn.rollback()
            print(f"--> SQLite analysis save failed: {error}")
            return False
        finally:
            if cur:
                cur.close()
            if conn:
                conn.close()
        self.export_sqlite_to_csv()
        return True

    @staticmethod
    def _validate_analysis_moves(cur, match_id, move_results, placeholder):
        cur.execute(
            f"SELECT ply FROM match_moves WHERE match_id={placeholder}",
            (match_id,),
        )
        recorded_plies = {int(row[0]) for row in cur.fetchall()}
        analyzed_plies = {int(move["ply"]) for move in move_results}
        if not recorded_plies or recorded_plies != analyzed_plies:
            raise ValueError("Engine results do not match the stored move list.")

    def set_analysis_status(self, match_id, status, error_message=""):
        status = str(status)
        error_message = str(error_message)[:255]
        if self.mysql_connected:
            conn = None
            cur = None
            try:
                conn = self.get_connection(use_db=True)
                cur = conn.cursor()
                cur.execute(
                    "UPDATE matches SET analysis_status=%s, analysis_error=%s WHERE match_id=%s",
                    (status, error_message, match_id),
                )
                conn.commit()
            except Exception as error:
                if conn:
                    conn.rollback()
                print(f"--> MySQL analysis status update failed: {error}")
                return False
            finally:
                if cur:
                    cur.close()
                if conn:
                    conn.close()
            self.export_mysql_to_csv()
            return True

        conn = None
        cur = None
        try:
            conn = self._connect_sqlite()
            cur = conn.cursor()
            cur.execute(
                "UPDATE matches SET analysis_status=?, analysis_error=? WHERE match_id=?",
                (status, error_message, match_id),
            )
            conn.commit()
        except Exception as error:
            if conn:
                conn.rollback()
            print(f"--> SQLite analysis status update failed: {error}")
            return False
        finally:
            if cur:
                cur.close()
            if conn:
                conn.close()
        self.export_sqlite_to_csv()
        return True

    def export_mysql_to_csv(self):
        conn = None
        cur = None
        try:
            conn = self.get_connection(use_db=True)
            if not conn:
                return False
            cur = conn.cursor(dictionary=True)
            cur.execute(
                "SELECT match_id, white_player, black_player, winner, total_moves, duration_mins, "
                "accuracy, opening, mode, reason, timestamp, analysis_status, analysis_engine, "
                "analysis_error, white_accuracy, black_accuracy, white_acpl, black_acpl, "
                "white_blunders, black_blunders "
                "FROM matches ORDER BY match_id ASC"
            )
            rows = cur.fetchall()
            df = pd.DataFrame(rows) if rows else pd.DataFrame(columns=EXPECTED_COLUMNS)
            df = self.analytics.clean_dataframe(df)
            df.to_csv(self.csv_path, index=False)
            return True
        except Exception as e:
            print(f"--> MySQL -> CSV export error: {e}")
            return False
        finally:
            if cur:
                cur.close()
            if conn:
                conn.close()

    def export_sqlite_to_csv(self):
        conn = None
        try:
            conn = self._connect_sqlite()
            df = pd.read_sql_query(
                """
                SELECT match_id, white_player, black_player, winner, total_moves, duration_mins,
                       accuracy, opening, mode, reason, timestamp, analysis_status, analysis_engine,
                       analysis_error, white_accuracy, black_accuracy, white_acpl, black_acpl,
                       white_blunders, black_blunders
                FROM matches ORDER BY match_id ASC
                """,
                conn,
            )
            self.analytics.clean_dataframe(df).to_csv(self.csv_path, index=False)
            return True
        except Exception as error:
            print(f"--> SQLite -> CSV export error: {error}")
            return False
        finally:
            if conn:
                conn.close()

    def fetch_all_matches(self):
        if self.mysql_connected:
            conn = None
            cur = None
            try:
                conn = self.get_connection(use_db=True)
                if conn:
                    cur = conn.cursor(dictionary=True)
                    cur.execute(
                        "SELECT match_id, white_player, black_player, winner, total_moves, duration_mins, "
                        "accuracy, opening, mode, reason, timestamp, analysis_status, analysis_engine, "
                        "analysis_error, white_accuracy, black_accuracy, white_acpl, black_acpl, "
                        "white_blunders, black_blunders "
                        "FROM matches ORDER BY match_id ASC"
                    )
                    rows = cur.fetchall()
                    if rows:
                        return self.analytics.clean_dataframe(pd.DataFrame(rows))
            except Exception as e:
                print(f"--> MySQL fetch error: {e}")
            finally:
                if cur:
                    cur.close()
                if conn:
                    conn.close()

        conn = None
        try:
            if os.path.exists(self.sqlite_path):
                conn = self._connect_sqlite()
                df = pd.read_sql_query(
                    "SELECT match_id, white_player, black_player, winner, total_moves, duration_mins, "
                    "accuracy, opening, mode, reason, timestamp, analysis_status, analysis_engine, "
                    "analysis_error, white_accuracy, black_accuracy, white_acpl, black_acpl, "
                    "white_blunders, black_blunders "
                    "FROM matches ORDER BY match_id ASC",
                    conn,
                )
                if not df.empty:
                    return self.analytics.clean_dataframe(df)
        except Exception as e:
            print(f"--> SQLite fetch error: {e}")
        finally:
            if conn:
                conn.close()

        return self.analytics.load_data()

    def fetch_all_moves(self, match_id=None):
        columns = (
            "match_id, ply, color, uci, san, fen_before, fen_after, time_spent_seconds, "
            "best_move_uci, score_before_cp, score_after_cp, centipawn_loss, "
            "classification, accuracy, analysis_depth, analysis_engine"
        )
        if self.mysql_connected:
            conn = None
            cur = None
            try:
                conn = self.get_connection(use_db=True)
                cur = conn.cursor(dictionary=True)
                if match_id is None:
                    cur.execute(f"SELECT {columns} FROM match_moves ORDER BY match_id, ply")
                else:
                    cur.execute(
                        f"SELECT {columns} FROM match_moves WHERE match_id=%s ORDER BY ply",
                        (match_id,),
                    )
                return pd.DataFrame(cur.fetchall())
            except Exception as error:
                print(f"--> MySQL move history fetch error: {error}")
            finally:
                if cur:
                    cur.close()
                if conn:
                    conn.close()

        conn = None
        try:
            conn = self._connect_sqlite()
            query = f"SELECT {columns} FROM match_moves"
            if match_id is not None:
                return pd.read_sql_query(
                    query + " WHERE match_id=? ORDER BY ply",
                    conn,
                    params=(match_id,),
                )
            return pd.read_sql_query(query + " ORDER BY match_id, ply", conn)
        except Exception as error:
            print(f"--> SQLite move history fetch error: {error}")
            return pd.DataFrame(columns=columns.split(", "))
        finally:
            if conn:
                conn.close()