# BellTrack v0.0.1 Design and Implementation Specification

- Status: active specification
- Target platform: Windows 10/11
- Desktop deliverable: `BellTrack.exe`
- Mobile client: standards-based phone browser opened by the default QR scanner

## Settings interface

`SettingsDialog` is a modal, categorized PySide6 interface. Widgets collect
typed values only; `SettingsService` owns validation and manager authorization,
while `SettingsRepository` owns every SQLite statement. A single explicit
`app_settings` row supplies idempotent global defaults and rejects unknown
settings by schema design.

Implemented categories are General, QR Labels, Cart Operations, Backup and
Database preferences, Appearance, Employees, and read-only Diagnostics. The
Employees page requires first name, last name, permission, position, active
state, and a confirmed 4-to-8 digit PIN; SQLite generates its permanent ID and
creation date. Only a salted PBKDF2 PIN hash is persisted. The first employee
must be an active manager, after which an active manager authorizes new employees. Deferred pages
are visible but non-operational for Mobile Access, Printing, and Notifications.
Destructive restore, cart deletion, QR-token replacement,
mobile-service actions, and external notification credentials remain deferred.

### Internal retrieval queue

The Notifications setting selects 5, 10, 15, 20, 30, or 40 minutes. A durable
`cart_notification_queue` row is created only when a cart enters `assigned`.
The internal worker checks every five seconds and atomically changes expired
carts to `retrieval_needed`, writes a cart audit event, and removes the queue
row. The overview highlights retrieval-needed rows in yellow. Queue insertion
and processing are idempotent, status changes cancel stale entries, and an
interval-setting change reschedules pending entries from `queued_at`.

## 1. Product definition

BellTrack is a self-contained, local-first luggage-cart tracking and retrieval
application for a hotel. The Windows desktop application is the operational
control center. Authorized staff may also scan a printed cart label with a
phone's default QR scanner and open a mobile BellTrack page over the hotel's
local network.

BellTrack must continue operating without a cloud database. SQLite is the
system of record. GitHub stores source history; it does not store hotel runtime
data.

## 2. Prompt traceability

### Prompt 1 — Project foundation: complete

- Python 3.12+
- PySide6 desktop UI
- Python services
- SQLite local database
- QR workflow
- pytest testing
- PyInstaller packaging
- Target executable: `BellTrack.exe`
- Required project directory structure

### Prompt 2 — SQLite foundation: complete

- Database path: `data/belltrack.db`
- `PRAGMA foreign_keys = ON`
- `PRAGMA journal_mode = WAL`
- Managed connections and transactions

### Prompt 3 — Employee data: complete

- `employees` table
- Supported hotel roles and access levels
- Maximum of eight active employees
- Database enforcement and tests

### Prompt 4 — Operational data: complete

- `carts`
- `cart_events`
- `retrieval_tasks`
- `notification_events`
- Foreign keys, repositories, parameterized SQL, rollback, persistence, and
  initialization tests

### Prompt 5 — Domain layer: complete locally

- Domain enums
- Immutable domain models
- Custom exception hierarchy
- Repository serialization and hydration
- Unit tests

### Prompt 6 — Dynamic fleet and printable QR labels: planned

- Seed Cart 01 through Cart 08
- Permit managers to add Cart 09 and later carts
- Preserve permanent identifiers
- Generate printable PNG and SVG labels
- Support individual and multi-label printing

This supersedes the earlier fixed maximum of eight carts. Eight is the initial
fleet size, not the lifetime maximum.

### Prompt 7 — Mobile QR access: planned

- QR URLs open in default iPhone and Android scanners
- Mobile-responsive cart page
- Employee authentication
- Authorized cart updates over the hotel network
- Audit events for every successful update

### Prompt 8 — Manual desktop updates: planned

- PySide6 cart details and update form
- Enum-backed controls
- Shared validation and authorization services
- Transactional updates and audit events

## 3. Architecture

```text
PySide6 desktop UI ─┐
                    ├─> application services ─> repositories ─> SQLite
Mobile web UI ──────┘             │
                                  ├─> audit/event service
                                  ├─> QR/label service
                                  └─> notification service
```

### Layer responsibilities

- `app/ui/`: PySide6 presentation only; no SQL or business rules.
- `app/mobile/`: local HTTP routes, forms, templates, and session handling.
- `app/services/`: authorization, validation, state transitions, workflows,
  and transaction coordination.
- `app/database/`: connection management, migrations, and repositories.
- `app/models/`: domain models, enums, and expected domain exceptions.
- `app/workers/`: web-service lifecycle and other non-blocking work.
- `app/notifications/`: notification composition and delivery providers.
- `app/utils/`: QR encoding, label rendering, room validation, and common tools.

The desktop and mobile interfaces must call the same application services.
Neither interface may bypass validation, authorization, or audit creation.

## 4. Domain definitions

### CartStatus

`available`, `assigned`, `check_in`, `check_out`, `event`, `storage`,
`in_use`, `retrieval_needed`, `returning`, `maintenance`, `missing`

### CartPurpose

`check_in`, `check_out`, `event`, `storage`

### TakenBy

`guest`, `front_desk`, `valet`, `bell_attendant`, `shift_manager`

### RetrievalStatus

`open`, `assigned`, `returning`, `completed`, `cancelled`

### NotificationType

`checkout_cart_offer`, `cart_retrieval_request`, `checkout_reminder`

### Domain models

- `Cart`
- `Employee`
- `CartEvent`
- `RetrievalTask`
- `NotificationEvent`

### Domain exceptions

- `CartNotFound`
- `EmployeeNotFound`
- `UnauthorizedOperation`
- `InvalidStateTransition`
- `InvalidRoomNumber`
- `InvalidQRPayload`
- `EmployeeLimitReached`
- `RetrievalConflict`

## 5. Data design

The current five-table schema remains the foundation. Prompt 6 requires a
schema migration rather than destructive recreation.

### Required cart migration

Add the following field to `carts`:

| Field | Type | Rules |
| --- | --- | --- |
| `qr_token` | TEXT | NOT NULL, UNIQUE, opaque, permanent |

Migration rules:

1. Preserve all existing carts and history.
2. Generate a cryptographically random token for any cart missing one.
3. Remove the `carts_limit_insert` trigger.
4. Retain the triggers preventing identifier changes and cart deletion.
5. Never reuse a retired cart number or QR token.
6. Seed only missing carts from Cart 01 through Cart 08.

Cart numbers are display identifiers. QR tokens are routing identifiers. Phone
URLs must never rely on a sequential database ID alone.

### Cart numbering

`CartService.add_cart()` determines the next unused numeric label and formats
it as `Cart NN`, expanding beyond two digits if required. Number selection and
insertion occur in one immediate transaction so concurrent requests cannot
allocate the same number.

Only an authenticated employee with access level `manager` may add a cart.

## 6. Printable QR design

### Python package

Use the declared `qrcode[pil]>=8,<9` dependency for QR generation. Pillow
provides raster PNG output, and `qrcode.image.svg.SvgPathImage` provides
scalable SVG output. Do not introduce a second QR library unless a documented
requirement cannot be satisfied by this package.

The current `belltrack://` helper payload is development-only. Prompt 6 must
replace it with the browser-compatible payload below before labels are approved
for printing or hotel deployment.

### Payload

```text
https://<configured-hotel-host>/c/<opaque-qr-token>
```

The base URL is configuration, not hard-coded source. A deployment may use a
stable hotel hostname or a reserved LAN address. QR payloads must not contain
guest information, employee information, PIN data, or raw database credentials.

### Generated assets

For each cart, create:

```text
assets/qr/cart-01.png
assets/qr/cart-01.svg
```

Label requirements:

- QR error correction suitable for printed operational labels.
- Quiet zone preserved around the symbol.
- Human-readable cart number below the symbol.
- Black on white by default for scanner reliability.
- PNG resolution sufficient for the configured physical label size.
- SVG available for lossless resizing.
- Regeneration produces the same URL while the cart token is unchanged.

PySide6 printing should support one selected label or a sheet of labels. A PDF
export may use Qt's print support so another PDF dependency is not required.

## 7. Mobile access design

### Local service

The desktop process starts a lightweight Python HTTP service in a background
worker. Recommended implementation dependencies are FastAPI, Uvicorn, and
Jinja2. The worker must not block the Qt event loop and must shut down cleanly
when BellTrack exits.

Minimum routes:

| Method | Route | Purpose |
| --- | --- | --- |
| GET | `/health` | Local service readiness |
| GET | `/c/{token}` | Resolve a QR token and show cart details/login |
| POST | `/login` | Verify employee PIN and create a short session |
| POST | `/c/{token}/update` | Apply an authorized cart update |
| POST | `/c/{token}/retrieve` | Create a retrieval request |
| POST | `/logout` | End the mobile session |

### Authentication and authorization

- Store PINs only as modern password hashes.
- Never log PINs or hashes.
- Require an active employee for updates.
- Use short-lived, signed, HTTP-only session cookies.
- Apply access-level checks in services, not route templates.
- Require manager access to add carts, replace tokens, or perform other
  manager-only operations.
- Prefer HTTPS. Plain HTTP is acceptable only for an explicitly approved,
  isolated hotel LAN deployment where its risks are documented.

### Mobile update fields

- Status from `CartStatus`
- Current floor
- Room number
- Purpose from `CartPurpose`
- Taken by from `TakenBy`
- Destination
- Optional retrieval reason and notes

All input is validated server-side. A successful mutation and its `cart_events`
record must commit in one transaction.

## 8. Manual desktop update design

The cart overview opens a cart detail dialog. Enum values populate combo boxes;
users cannot type arbitrary statuses, purposes, or custody values.

The form supports:

- Status
- Current floor
- Room number
- Purpose
- Guest name, email, and phone
- Taken by
- Assigned employee
- Destination
- Notes for the audit event

Saving calls the same cart-update service used by mobile routes. Cancelling the
dialog performs no write. Repository or audit failure rolls back the complete
operation.

### Implemented desktop behavior

- The main overview has **Update** and **Status** buttons.
- **Update** is enabled only when exactly one cart row is selected.
- The modal form loads the selected cart's current values.
- Enum-backed combo boxes display readable labels while preserving enum values.
- The form requires an active employee in the **Updated by** field.
- Active staff and managers may update operational fields.
- Guest contact fields are included.
- Room numbers accept 1-10 letters, numbers, or hyphens.
- Save updates the cart and inserts its audit event atomically.
- Cancel and failed saves do not partially modify the database.
- **Status** refreshes all carts, preserves selection, and reports refresh time.

The state-transition matrix remains deliberately unimplemented pending approval;
BellTrack accepts transitions between supported `CartStatus` values but rejects
uncontrolled non-enum status input.

## 9. State-transition policy

State transitions belong in a service-level policy map. The UI may hide invalid
choices for convenience, but the service must independently reject them with
`InvalidStateTransition`.

The exact transition matrix must be approved before Prompt 7 or Prompt 8 is
considered complete. Until then, no interface should invent transition rules.

## 10. Retrieval workflow

Only one nonterminal retrieval task may exist for a cart. Nonterminal states are
`open`, `assigned`, and `returning`. Attempts to create a second nonterminal
task raise `RetrievalConflict`.

Completing a task sets `completed_at` and records a cart event. Cancelling a
task records the responsible employee and reason. Task mutation and cart-event
creation are atomic.

## 11. Notifications

Notification records support the three approved `NotificationType` values.
Delivery providers remain replaceable and may initially be local/mock providers.
No external SMS or email integration is assumed without a separate requirement
and credentials plan.

## 12. Error handling and logging

- Domain exceptions produce safe user-facing messages.
- Unexpected exceptions are logged under `logs/` without secrets or guest data
  beyond what is operationally necessary.
- Mobile responses must not include stack traces.
- Database writes use transactions and roll back on any exception.
- A failed QR asset write must not silently leave a cart without a printable
  label; the service reports the failure and permits regeneration.

## 13. Test strategy

### Existing foundation coverage

- Initialization and repeated initialization
- Persistence
- Foreign keys
- Inserts and updates
- Transaction rollback
- WAL mode
- Initial cart seeding
- Repository behavior
- Domain enums, models, and exceptions

### Prompt 6 coverage

- Cart 01 through Cart 08 remain idempotent seeds.
- Managers can add Cart 09 and later carts.
- Staff cannot add carts.
- Concurrent allocation cannot duplicate cart numbers.
- Identifiers and QR tokens remain permanent and unique.
- Carts cannot be deleted.
- PNG and SVG labels are valid and printable.
- Reprinting preserves the QR payload.

### Prompt 7 coverage

- Valid tokens resolve the correct cart.
- Invalid tokens raise `InvalidQRPayload` or `CartNotFound` as appropriate.
- Anonymous, inactive, and unauthorized employees cannot update carts.
- Mobile input is validated.
- Updates and audit events commit atomically.
- Retrieval conflicts are rejected.
- Mobile routes contain no direct SQL.

### Prompt 8 coverage

- Enum controls contain exactly the approved options.
- Valid manual updates persist and create audit events.
- Invalid room numbers and state transitions are rejected.
- Cancelling makes no changes.
- Database failure rolls back both cart and audit updates.
- PySide6 widgets contain no SQL.

## 14. Implementation sequence

1. Commit the completed domain-model and documentation changes.
2. Implement a schema migration for `qr_token` and remove the eight-cart cap.
3. Add manager authorization and dynamic cart allocation services.
4. Replace the legacy custom QR payload with stable browser URLs.
5. Generate and verify printable PNG/SVG labels.
6. Add individual-label and label-sheet printing.
7. Add the background mobile web service and lifecycle worker.
8. Add PIN authentication and session authorization.
9. Implement shared cart-update and retrieval services.
10. Build the mobile cart page.
11. Build the PySide6 manual-update dialog.
12. Run the full suite, rebuild `BellTrack.exe`, and perform phone/print QA.

Each step must keep the test suite green. Schema changes must be forward
migrations that preserve existing hotel data.

## 15. Definition of done

BellTrack v0.0.1 is complete when:

- The Windows desktop application launches from `BellTrack.exe`.
- SQLite remains local, uses WAL, and enforces foreign keys.
- The initial eight carts are seeded without duplicates.
- Managers can add carts beyond Cart 08.
- Every cart has a permanent, printable QR label.
- Default phone scanners open the correct BellTrack mobile page.
- Authorized staff can update carts from mobile and desktop interfaces.
- Every mutation is validated, authorized, transactional, and audited.
- No runtime SQL is built from interpolated data or placed in UI code.
- Automated tests and manual phone/print checks pass.
- README and deployment instructions match the delivered behavior.
