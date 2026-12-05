import jwt
from fastapi import APIRouter, Depends, HTTPException
from pwdlib import PasswordHash
from sqlalchemy.orm import Session
from sqlalchemy import select
from datetime import datetime, timezone, timedelta
import logging
from app.config import settings
from app.database import get_db
from app.model import User
from app.schemas import RegistrationSchema, LoginSchema, UserResponseSchema, TokenResponseSchema

router = APIRouter(prefix="/auth", tags=["auth"])

logger = logging.getLogger(__name__)

password_hasher = PasswordHash.recommended()
fake_hash = password_hasher.hash("random")

TOKEN_KEY = settings.token_key


def generate_token(user_id):
    token = jwt.encode({"sub": str(user_id), "exp": datetime.now(timezone.utc) + timedelta(minutes=settings.token_minutes)}, TOKEN_KEY,
                       algorithm="HS256")
    return token


@router.post("/register", status_code=201, response_model=UserResponseSchema)
def post_registration(data: RegistrationSchema, db: Session = Depends(get_db)):
    existing = db.scalar(select(User).where(User.email == data.email))
    if existing is not None:
        raise HTTPException(status_code=409, detail='email уже зарегистрирован')
    hashed = password_hasher.hash(data.password)
    user = User(email=data.email, password_hash=hashed)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.post("/login", status_code=200, response_model=TokenResponseSchema)
def post_login(data: LoginSchema, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == data.email))
    hashed = user.password_hash if user is not None else fake_hash
    password_check = password_hasher.verify(data.password, hashed)
    if user is None or not password_check:
        logger.warning("неудачная попытка входа")
        raise HTTPException(status_code=401, detail='неверный email или пароль')
    token = generate_token(user.id)
    return {"access_token": token, "token_type": "bearer"}
