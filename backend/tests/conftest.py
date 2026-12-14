"""Shared pytest setup: backend on sys.path, local .env loaded.

Tests run against the LOCAL SCRATCH database configured in backend/.env
(securedocs_dev on the disposable P0 cluster). Never point backend/.env
at a production database while running tests.
"""

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from dotenv import load_dotenv

load_dotenv(BACKEND_DIR / ".env")
