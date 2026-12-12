from dotenv import load_dotenv
import os


load_dotenv()

OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
OPENROUTER_MODEL = os.getenv("OPENROUTER_MODEL")
QDRANT_URL = os.getenv("QDRANT_URL")

# Where the user database, its encryption key and the job database live.
# Unset: next to the code (fine for local development).
STATE_DIR = os.getenv("STATE_DIR")

# When set, registering requires this code, so a public server cannot be used
# by strangers to run Moodle downloads and embeddings at your expense.
INVITE_CODE = os.getenv("INVITE_CODE")