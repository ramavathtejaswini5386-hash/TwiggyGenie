
import json
from getpass import getpass
from pathlib import Path

from backend.database import SessionLocal
from backend.auth import create_user_token

db = SessionLocal()

try:
    result = create_user_token(
        diet="veg",
        allergens=["peanut"],
        city="Bengaluru",
        budget=500,
        db=db
    )

    token = result["token"]

    token_file = Path(__file__).resolve().parent.parent / ".local_token"
    token_file.write_text(token, encoding="utf-8")

    print("Fresh user created successfully.")
    print("User ID:", result["user_id"])
    print("Token saved locally in .local_token")
    print("Token is not displayed.")

finally:
    db.close()
