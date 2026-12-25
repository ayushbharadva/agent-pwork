"""Settings. Each one can be changed with an environment variable."""

import os
from pathlib import Path

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql+psycopg://pwork:pwork@localhost:5433/pwork")
UPLOAD_DIR = Path(os.environ.get("UPLOAD_DIR", "uploads"))
