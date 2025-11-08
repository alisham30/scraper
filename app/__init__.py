"""Tender parsing service package."""

from pathlib import Path

from dotenv import load_dotenv

# Load environment variables from .env located in this package.
load_dotenv(Path(__file__).resolve().parent / ".env", override=False)



