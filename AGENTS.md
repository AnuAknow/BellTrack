# BellTrack Agent Guide

## Project

BellTrack v0.0.1 is a self-contained Windows desktop application for hotel
luggage-cart tracking and retrieval.

## Architecture

- Keep UI code in `app/ui/`.
- Keep business rules in `app/services/`.
- Keep SQLite access in `app/database/`.
- Keep domain records in `app/models/`.
- Keep background work in `app/workers/` so the UI thread remains responsive.
- Keep notifications, optional AI features, and shared utilities in their named
  packages.

## Engineering rules

- Support Python 3.12 or newer.
- Keep the application self-contained and local-first.
- Add or update pytest coverage with behavioral changes.
- Do not place business logic directly in PySide6 widgets.
- Bind every runtime SQL value with DB-API parameters; never use interpolation,
  concatenation, or formatting to construct SQL from data.
- Store generated QR images under `assets/qr/`, runtime data under `data/`, logs
  under `logs/`, and recoverable database copies under `backup/`.
- Run `python -m pytest` before packaging.
- Package the final Windows application as `BellTrack.exe`.
