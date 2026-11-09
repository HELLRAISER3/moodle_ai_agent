from dotenv import load_dotenv
import os


load_dotenv()

OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "NO api key")
OPENROUTER_MODEL = os.getenv("OPENROUTER_MODEL", "no model specified")