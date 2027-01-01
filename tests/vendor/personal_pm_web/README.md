Vendored read-only copies of personal-pm-web backup code, used by archive round-trip tests.

- `backup.py` from `src/app/services/backup.py`
- `app/blobs.py` from `src/app/blobs.py`

The web repository is not modified. `app/db.py` only supplies `to_py` so the vendored blob helper can import.
