from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi import Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
import jwt
from app.routers.auth import TOKEN_KEY
from app.model import User

bearer = HTTPBearer()


def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(bearer),
                      db: Session = Depends(get_db)) -> User:
    try:
        data = jwt.decode(credentials.credentials, TOKEN_KEY, algorithms=['HS256'])
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail='токен недействителен', headers={'WWW-Authenticate': 'Bearer'})
    owner = db.get(User, int(data['sub']))
    if owner is None:
        raise HTTPException(status_code=401, detail='токен недействителен', headers={'WWW-Authenticate': 'Bearer'})
    return owner
