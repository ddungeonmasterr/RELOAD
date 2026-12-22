"""Create private first-run owner credentials. Never resets an initialized owner."""

from pathlib import Path
import sys, json, secrets

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from reload_app.services.accounts import password_hash

root = Path(__file__).resolve().parents[1]
password = "".join(
    secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789-_")
    for _ in range(22)
)
email = "owner@reload.local"
payload = {
    "email": email,
    "name": "Вильнур · Владелец RELOAD",
    "password_hash": password_hash(password),
}
(root / "owner_bootstrap.json").write_text(
    json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
)
(root / "OWNER_ACCESS.txt").write_text(
    "RELOAD 2.2 · единственный владелец\n\nЛогин: "
    + email
    + "\nПароль: "
    + password
    + "\n\nАккаунт будет создан при первом запуске обновления. На первом входе смените пароль в профиле. Логин .local — локальный идентификатор, не почтовый ящик. Не публикуйте этот файл и owner_bootstrap.json. Если владелец уже инициализирован, повторный запуск не меняет его пароль.\n",
    encoding="utf-8",
)
print("Созданы owner_bootstrap.json и OWNER_ACCESS.txt. Не добавляйте их в Git.")
