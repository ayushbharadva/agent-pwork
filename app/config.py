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

# Where every run is recorded. See docker-compose.langfuse.yml. Empty means: do not record.
LANGFUSE_URL = os.environ.get("LANGFUSE_URL", "http://localhost:3001")
LANGFUSE_PUBLIC_KEY = os.environ.get("LANGFUSE_PUBLIC_KEY", "pk-lf-agent-pwork-local")
LANGFUSE_SECRET_KEY = os.environ.get("LANGFUSE_SECRET_KEY", "sk-lf-agent-pwork-local")

# When to look for a reply. Use 1 to try it quickly.
FOLLOW_UP_MINUTES = int(os.environ.get("FOLLOW_UP_MINUTES", 3 * 24 * 60))

# With "1" the browser sends the login cookie only over HTTPS. Must be "1" on a public server.
HTTPS_ONLY = os.environ.get("HTTPS_ONLY", "0") == "1"

UPLOAD_DIR = Path(os.environ.get("UPLOAD_DIR", "uploads"))
# With a name here, the papers live in this S3 bucket, and UPLOAD_DIR only holds copies.
S3_BUCKET = os.environ.get("S3_BUCKET", "")

# In 24 hours: how many for one person, for one internet connection, and for everybody together. 0 means no limit.
LIMITS = {
    kind: tuple(int(number) for number in os.environ.get(name, "0 0 0").split())
    for kind, name in {"paper": "PAPERS", "request": "REQUESTS", "sample": "SAMPLES"}.items()
}
# Rupees that the server may spend at Sarvam in 24 hours, and in total over all days. Then it stops. 0 means no limit.
BUDGET_A_DAY = float(os.environ.get("BUDGET_A_DAY", "0"))
BUDGET = float(os.environ.get("BUDGET", "0"))
# With "1", the sample papers of the web app are not read again: we use the saved reading in samples.json.
FREE_SAMPLES = os.environ.get("FREE_SAMPLES", "0") == "1"
MAX_PAGES = int(os.environ.get("MAX_PAGES", "0"))  # of one paper. Sarvam wants money for every page
