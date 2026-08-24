# BellTrack

BellTrack v0.0.1 is a self-contained Windows desktop application for tracking
and retrieving luggage carts in a hotel environment.

## Project structure

```text
main.py
app/
  models/
  services/
  database/
  ui/
  workers/
  notifications/
  ai/
  utils/
data/
assets/qr/
logs/
backup/
tests/
requirements.txt
pyproject.toml
AGENTS.md
README.md
```

## Development

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
.venv\Scripts\belltrack
```

Run tests with `.venv\Scripts\python -m pytest` and package with
`.venv\Scripts\pyinstaller BellTrack.spec --clean`. The executable is written
to `dist\BellTrack.exe`.

BellTrack stores its local SQLite database at `data/belltrack.db`. Foreign-key
constraints and write-ahead logging (WAL) are enabled for every connection.
