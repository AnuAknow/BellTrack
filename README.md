# BellTrack

BellTrack v0.0.1 is a self-contained Windows desktop application for tracking
and retrieving luggage carts in a hotel environment. It is local-first and does
not require an external database or hosted service.

The consolidated product requirements, architecture, and implementation plan
are maintained in [DESIGN_SPEC.md](DESIGN_SPEC.md).

## Technology stack

- Python 3.12+
- PySide6 desktop UI
- Python service and repository layers
- SQLite local database
- Python QR generation with `qrcode[pil]>=8,<9`
- pytest automated testing
- PyInstaller Windows packaging
- Final executable: `BellTrack.exe`

## Fixed luggage-cart fleet

BellTrack supports exactly eight permanent carts:

- Cart 01
- Cart 02
- Cart 03
- Cart 04
- Cart 05
- Cart 06
- Cart 07
- Cart 08

Each cart is initialized with status `available` and destination `Lobby`.
Initialization is idempotent, so reopening the application never creates
duplicates. Database triggers prevent a ninth cart, cart deletion, or changes
to permanent cart identifiers.

## Domain layer

Immutable Python domain models represent:

- `Cart`
- `Employee`
- `CartEvent`
- `RetrievalTask`
- `NotificationEvent`

Controlled values use Python enums rather than arbitrary status strings:

- `CartStatus`
- `CartPurpose`
- `TakenBy`
- `RetrievalStatus`
- `NotificationType`

Expected business failures use a shared `BellTrackError` hierarchy, including
not-found, authorization, validation, employee-limit, state-transition, and
retrieval-conflict errors.

## Data layer

The SQLite database is stored at `data/belltrack.db`. Every connection enables:

```sql
PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;
```

The schema contains:

- `employees`
- `carts`
- `cart_events`
- `retrieval_tasks`
- `notification_events`

Repository classes own runtime SQL and transaction handling. PySide6 widgets do
not contain SQL. Runtime values are always passed through DB-API bound
parameters—never through string interpolation or concatenation.

BellTrack permits at most eight active employees. Supported employee roles are
`front_desk`, `valet`, `bell_attendant`, and `shift_manager`; supported access
levels are `staff` and `manager`.

## Project structure

```text
main.py
app/
  models/          Domain models, enums, and exceptions
  services/        Business workflows
  database/        SQLite connection and repositories
  ui/              PySide6 windows and widgets
  workers/         Background work
  notifications/   Notification providers
  ai/              Optional local AI capabilities
  utils/           Shared utilities and QR helpers
data/               Local SQLite database
assets/qr/          Generated QR assets
logs/               Runtime logs
backup/             Recoverable database copies
tests/              pytest suite
requirements.txt
pyproject.toml
BellTrack.spec
AGENTS.md
README.md
```

## Development setup

From the repository root:

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install --upgrade pip
.venv\Scripts\python -m pip install -e ".[dev]"
```

Launch BellTrack:

```powershell
.venv\Scripts\belltrack
```

Alternatively:

```powershell
.venv\Scripts\python main.py
```

## Automated tests

Run the complete suite before packaging:

```powershell
.venv\Scripts\python -m pytest
```

Coverage includes database initialization and repeated initialization,
persistence, foreign keys, inserts, updates, transaction rollback, WAL mode,
the permanent eight-cart seed, repositories, QR generation, enums, domain
models, and custom exceptions.

## Build BellTrack.exe

```powershell
.venv\Scripts\pyinstaller BellTrack.spec --clean
```

The packaged application is written to:

```text
dist/BellTrack.exe
```

Virtual environments, build output, test caches, logs, and runtime database
files are excluded from Git.

## QR generation dependency

BellTrack uses the Python [`qrcode`](https://pypi.org/project/qrcode/) package
with Pillow support. It is declared in both `pyproject.toml` and
`requirements.txt`, so the normal installation commands install it
automatically.

The QR helper currently produces high-resolution PNG bytes and scalable SVG
bytes. Prompt 6 will connect these renderers to permanent cart QR tokens,
printable labels, and browser-compatible mobile URLs. Until that migration is
implemented, the existing `belltrack://` payload is a development placeholder
and must not be printed for deployment.
