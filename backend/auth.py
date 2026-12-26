
import hashlib
import secrets
import json

from fastapi import Header, HTTPException, Depends
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import User


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_user_token(
    diet: str,
    allergens: list[str],
    city: str,
    budget: float,
    db: Session
):
    raw_token = secrets.token_urlsafe(32)

    user = User(
        token_hash=hash_token(raw_token),
        diet=diet,
        allergens=json.dumps(allergens),
        city=city,
        budget=budget
    )

    db.add(user)
    db.commit()
    db.refresh(user)

    return {
        "token": raw_token,
        "user_id": user.id,
        "diet": user.diet,
        "allergens": allergens,
        "city": user.city,
        "budget": user.budget
    }


def get_current_user(
    authorization: str = Header(default=None),
    db: Session = Depends(get_db)
):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=401,
            detail="Missing or invalid Bearer token"
        )

    token = authorization.replace("Bearer ", "", 1).strip()

    user = db.query(User).filter(
        User.token_hash == hash_token(token)
    ).first()

    if not user:
        raise HTTPException(
            status_code=401,
            detail="Invalid authentication token"
        )

    return user
