"""Creates backend/.env with random secrets if it does not exist yet.

Usage: python scripts/setup.py [database-password]
"""

import secrets
import sys
from pathlib import Path

backend = Path(__file__).resolve().parent.parent
target = backend / ".env"

if target.exists():
    print(".env already exists; leaving it unchanged.")
    sys.exit(0)

db_password = sys.argv[1] if len(sys.argv) > 1 else "CHANGE_ME"
admin_password = secrets.token_urlsafe(10) + "7k"
lines = []
for line in (backend / ".env.example").read_text(encoding="utf-8").splitlines():
    if line.startswith("JWT_ACCESS_SECRET="):
        line = f"JWT_ACCESS_SECRET={secrets.token_urlsafe(48)}"
    elif line.startswith("ADMIN_PASSWORD="):
        line = f"ADMIN_PASSWORD={admin_password}"
    elif line.startswith(("DATABASE_URL=", "TEST_DATABASE_URL=")):
        line = line.replace("CHANGE_ME", db_password)
    lines.append(line)

target.write_text("\n".join(lines) + "\n", encoding="utf-8")
print("Created backend/.env with fresh secrets.")
print(f"Admin password (also saved in .env): {admin_password}")
