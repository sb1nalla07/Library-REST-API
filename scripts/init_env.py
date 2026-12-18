"""Создать локальную конфигурацию без перезаписи существующих ключей."""

import re
import secrets
from pathlib import Path

root = Path(__file__).resolve().parents[1]
env = root / ".env"
if env.exists():
    print("Сохранена действующая конфигурация .env")
else:
    template = (root / ".env.example").read_text(encoding="utf-8")
    config = re.sub("(?<==)GENERATE_[A-Z_]+", lambda _: secrets.token_hex(24), template)
    with env.open("x", encoding="utf-8") as file:
        file.write(config)
    env.chmod(0o600)
    print("Создан .env. Данные для входа — ADMIN_EMAIL и ADMIN_PASSWORD.")
