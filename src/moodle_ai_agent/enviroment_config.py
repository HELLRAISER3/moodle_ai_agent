from dotenv import load_dotenv
import os


load_dotenv()

OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
OPENROUTER_MODEL = os.getenv("OPENROUTER_MODEL")
QDRANT_URL = os.getenv("QDRANT_URL")