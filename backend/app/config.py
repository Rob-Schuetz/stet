"""Configuration, read from environment variables. See .env.example."""

import os
from functools import lru_cache
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent

# Deck that collects the words added in the app.
MY_WORDS_DECK = "My words"

# A word's strength comes from its stability: the days until the chance of
# remembering it falls to 90%. These cutoffs are starting guesses.
WEAK_BELOW_DAYS = 7
STRONG_ABOVE_DAYS = 30

# Share of questions about strong words that are typed. The rest are multiple choice.
STRONG_TYPED_SHARE = 0.8

# A word marked "know it" is checked within this many days. Until then it is
# treated as if it would be remembered for about this long.
KNOWN_CHECK_DAYS = 14
KNOWN_STABILITY_DAYS = 14.0


class Settings:
    def __init__(self) -> None:
        self.database_url: str = os.getenv(
            "STET_DATABASE_URL", "postgresql+psycopg2://stet:stet@db:5432/stet"
        )
        # Where the backup container leaves its files.
        self.backup_dir: Path = Path(os.getenv("STET_BACKUP_DIR", "/backups"))
        self.seed_dir: Path = Path(os.getenv("STET_SEED_DIR", str(BACKEND_DIR / "seed_data")))

        # Claude fills in the words you add. Without a token, you fill them in.
        self.claude_token: str = os.getenv("CLAUDE_CODE_OAUTH_TOKEN", "").strip()
        self.claude_model: str = os.getenv("STET_CLAUDE_MODEL", "").strip() or "opus"
        self.claude_bin: str = os.getenv("STET_CLAUDE_BIN", "claude")


@lru_cache
def get_settings() -> Settings:
    return Settings()
