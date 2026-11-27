import os
from pathlib import Path
from dotenv import load_dotenv

# Carrega variáveis do arquivo .env
load_dotenv()

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()

raw_uids = os.getenv("ALLOWED_TELEGRAM_USER_IDS", "").split(",")
ALLOWED_TELEGRAM_USER_IDS = [
    int(uid.strip()) for uid in raw_uids if uid.strip().isdigit()
]

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()

# Caminho padrão identificado no sistema
default_vault = r"C:\Users\User\Documents\Obsidian Vault"
OBSIDIAN_VAULT_PATH = Path(os.getenv("OBSIDIAN_VAULT_PATH", default_vault))
INBOX_SUBFOLDER = os.getenv("INBOX_SUBFOLDER", "00 - Inbox").strip()

# Integração GitHub para execução em nuvem (24/7)
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "").strip()
GITHUB_REPO = os.getenv("GITHUB_REPO", "capellarienrico/obsidian-vault").strip()
GITHUB_BRANCH = os.getenv("GITHUB_BRANCH", "main").strip()
SYNC_MODE = "github" if GITHUB_TOKEN else "local"

def get_inbox_path() -> Path:
    inbox = OBSIDIAN_VAULT_PATH / INBOX_SUBFOLDER
    inbox.mkdir(parents=True, exist_ok=True)
    return inbox

def get_attachments_path() -> Path:
    attachments = get_inbox_path() / "attachments"
    attachments.mkdir(parents=True, exist_ok=True)
    return attachments
