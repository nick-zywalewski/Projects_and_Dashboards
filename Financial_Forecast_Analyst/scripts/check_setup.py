"""Confirms packages import and API keys are present. Prints no secret values."""
import os
from dotenv import load_dotenv

load_dotenv()

for pkg in ["pandas", "numpy", "requests", "yaml", "sklearn", "lightgbm", "statsmodels"]:
    __import__(pkg)
    print(f"ok: {pkg}")

for key in ["OPENAI_API_KEY", "FRED_API_KEY", "EDGAR_USER_AGENT"]:
    print(f"{key}: {'set' if os.getenv(key) else 'MISSING'}")