
"""Shared pytest setup using the isolated SecureDocs test database."""

import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from dotenv import load_dotenv

TEST_ENV_FILE = BACKEND_DIR / ".env.test"

if not TEST_ENV_FILE.exists():
    raise RuntimeError("Missing backend/.env.test")

load_dotenv(TEST_ENV_FILE, override=True)

EXPECTED_TEST_DATABASE = "securedocs_test_20261217"

if os.getenv("PGDATABASE") != EXPECTED_TEST_DATABASE:
    raise RuntimeError(
        "Unsafe test database configuration. "
        f"Expected {EXPECTED_TEST_DATABASE}, "
        f"got {os.getenv('PGDATABASE')!r}"
    )

print(f"Pytest database safety check: {EXPECTED_TEST_DATABASE}")
