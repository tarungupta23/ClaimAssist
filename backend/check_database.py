"""Explicit, read-only development probe. Never print raw driver errors."""
import re

from pydantic import SecretStr
from sqlalchemy import text

from app.core.config import Settings
from app.core.database import build_engine


def check(label: str, secret: SecretStr | None, direct: bool) -> bool:
    stage = "configuration"
    try:
        engine = build_engine(secret, direct=direct)
        try:
            stage = "connection"
            with engine.connect() as conn:
                conn.execute(text("SET TRANSACTION READ ONLY"))
                stage = "SELECT 1"
                if conn.scalar(text("SELECT 1")) != 1:
                    raise ValueError
                stage = "server version"
                version = conn.scalar(text("SHOW server_version"))
                stage = "vector extension"
                extension = conn.scalar(text(
                    "SELECT extversion FROM pg_extension WHERE extname = 'vector'"
                ))
                if not extension:
                    raise ValueError
                stage = "distance"
                distance = conn.scalar(text("SELECT '[0,0,0]'::vector <-> '[3,4,0]'::vector"))
                if distance != 5:
                    raise ValueError
                stage = "version format"
                pg = re.match(r"[0-9]+(?:\.[0-9]+)*", version)
                if not pg or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)*", extension):
                    raise ValueError
        finally:
            engine.dispose()
    except Exception as exc:
        if stage == "connection":
            for phrase, category in (("resolve", "DNS"), ("translate host", "DNS"),
                                     ("authentication failed", "authentication"),
                                     ("timeout", "timeout"), ("certificate", "TLS")):
                if phrase in str(exc).lower():
                    stage = category
                    break
        print(label, "failed at", stage)
        return False
    print(label, "SELECT 1 OK, PostgreSQL", pg.group(), "pgvector", extension, "distance 5")
    return True


if __name__ == "__main__":
    settings = Settings()
    pooled = check("Pooled", settings.database_url, False)
    direct = check("Direct", settings.direct_database_url, True)
    raise SystemExit(0 if pooled and direct else 1)
