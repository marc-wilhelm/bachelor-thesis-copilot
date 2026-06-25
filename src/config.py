"""Anwendungsweite Konfiguration aus .env und Dateisystem

Wissensbasis wird beim Import einmalig von der Platte geladen
"""
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BUSINESS_WORKBENCH_URL = os.getenv("BUSINESS_WORKBENCH_URL")

PROJECT_ROOT = Path(__file__).parent.parent
DATA_DIR = PROJECT_ROOT / "data"


def load_text_file(path: Path) -> str:
    with open(path, 'r', encoding='utf-8') as f:
        return f.read()


SYSTEM_PROMPT = load_text_file(DATA_DIR / "knowledge_base/system_prompt.md")

ROLES_DIR = DATA_DIR / "knowledge_base" / "roles"

INTERACTION_MODES_DIR = DATA_DIR / "knowledge_base" / "interaction_modes"

INTERACTION_MODE_PROMPTS = {
    "ACCELERATION": load_text_file(INTERACTION_MODES_DIR / "acceleration.md"),
    "EXPLORATION": load_text_file(INTERACTION_MODES_DIR / "exploration.md"),
}

AZURE_OPENAI_API_KEY_GERMANY = os.getenv("AZURE_OPENAI_API_KEY_GERMANY")
AZURE_OPENAI_ENDPOINT_GERMANY = os.getenv("AZURE_OPENAI_ENDPOINT_GERMANY")
AZURE_OPENAI_CHAT_DEPLOYMENT_NAME = os.getenv("AZURE_OPENAI_CHAT_DEPLOYMENT_NAME")
AZURE_API_VERSION = os.getenv("AZURE_API_VERSION")