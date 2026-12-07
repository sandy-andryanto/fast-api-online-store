"""
This file is part of the Sandy Andryanto Online Store Website.

@author     Sandy Andryanto <sandy.andryanto.official@gmail.com>
@copyright  2025

For the full copyright and license information,
please view the LICENSE.md file that was distributed
with this source code.
"""

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .auth import decodeJWT
from .database import get_db
from .model import User


class JWTBearer(HTTPBearer):
    def __init__(self, auto_error: bool = True):
        super().__init__(auto_error=auto_error)

    async def __call__(self, request: Request):
        credentials: HTTPAuthorizationCredentials | None = await super().__call__(request)
        if not credentials:
            raise HTTPException(status_code=403, detail="Invalid authorization code.")
        if credentials.scheme.lower() != "bearer":
            raise HTTPException(status_code=403, detail="Invalid authentication scheme.")
        if decodeJWT(credentials.credentials) is None:
            raise HTTPException(status_code=403, detail="Invalid token or expired token.")
        return credentials.credentials


bearer = JWTBearer()


def get_current_user(token: str = Depends(bearer), db: Session = Depends(get_db)) -> User:
    """Authenticated, active user for the request (shares the request's DB session)."""
    payload = decodeJWT(token)
    email = payload.get("UserId") if payload else None
    user = db.query(User).filter(User.email == email).first() if email else None
    if user is None or user.status != 1:
        raise HTTPException(status_code=401, detail="User not found or inactive.")
    return user
