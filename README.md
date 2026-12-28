# ChessVerse

ChessVerse is a Windows-friendly chess application with local player-vs-player and AI games, match history, and a Stockfish-powered analytics dashboard.

## Features

- Play local two-player chess or play against the built-in AI.
- Optionally use DeepSeek for AI moves and coach commentary; a local chess AI is used when the API key is missing or unavailable.
- Review match results, opening and time trends, move quality, centipawn loss, and blunders.
- Open **Games** in the analytics dashboard to inspect a match's evaluation graph and per-move details.
- Save match and move history in SQLite, or use MySQL when configured. Existing match tables are migrated additively.
- Export match history to `data/match_history.csv`.

## Requirements

- Windows
- Python 3.10 or newer
- Internet access on the first launch so pip can install packages from `requirements.txt`
- Stockfish is optional and must be installed separately to produce engine analysis
- MySQL is optional; SQLite is used when MySQL is not configured or unavailable

## Run on Windows

Double-click `start.bat` or run it from a terminal. The launcher:

1. Checks for Python 3.10+.
2. Creates the project-local `venv` virtual environment if needed.
3. Installs or updates the packages in `requirements.txt`.
4. Creates `.env` from `.env.example` if `.env` does not already exist.
5. Starts the game.

The launcher does not overwrite an existing `.env`. It installs Python packages only; it does not download or install Stockfish or MySQL.

### Manual setup

From the project directory in PowerShell:

```powershell
py -3 -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
.\venv\Scripts\python.exe main.py
```

If `.env` already exists, do not run the `Copy-Item` command; edit the existing file instead.

## Optional configuration

Edit the project-root `.env` file:

| Setting | Purpose |
| --- | --- |
| `STOCKFISH_PATH` | Full path to an installed Stockfish executable, for example `C:\Engines\stockfish.exe`. Required for real per-move engine scores and classifications. |
| `DEEPSEEK_API_KEY` | Enables DeepSeek AI moves and coach commentary. Without it, the local AI remains available. |
| `MYSQL_HOST`, `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_DB` | Connects to MySQL when the server is running and credentials are configured. The account needs permission to create the configured database if it does not exist. |

Stockfish is a separate executable and is not a pip package. Until it is installed and `STOCKFISH_PATH` is set, matches can still be saved and browsed, but engine analysis will be unavailable. Older matches without stored move history are shown as legacy and cannot be retroactively analyzed.

When MySQL is not configured, ChessVerse uses SQLite and CSV. Match data is stored under `data/`; do not delete that folder if you want to keep local history.

## Run tests

```powershell
.\venv\Scripts\python.exe -m unittest discover -s tests -v
```

