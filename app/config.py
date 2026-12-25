"""Settings. Each one can be changed with an environment variable."""

import os
from pathlib import Path

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql+psycopg://pwork:pwork@localhost:5433/pwork")
REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379/0")

# The test inbox. See it at http://127.0.0.1:8025
MAIL_HOST = os.environ.get("MAIL_HOST", "127.0.0.1")
MAIL_PORT = int(os.environ.get("MAIL_PORT", "1025"))
MAIL_API = os.environ.get("MAIL_API", "http://127.0.0.1:8025/api/v1")
MAIL_FROM = os.environ.get("MAIL_FROM", "me@agent-pwork.example")

# When to look for a reply. Use 1 to try it quickly.
FOLLOW_UP_MINUTES = int(os.environ.get("FOLLOW_UP_MINUTES", 3 * 24 * 60))

UPLOAD_DIR = Path(os.environ.get("UPLOAD_DIR", "uploads"))
