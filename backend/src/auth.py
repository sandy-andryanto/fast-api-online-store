"""
This file is part of the Sandy Andryanto Online Store Website.

@author     Sandy Andryanto <sandy.andryanto.official@gmail.com>
@copyright  2025

For the full copyright and license information,
please view the LICENSE.md file that was distributed
with this source code.
"""

import time

import jwt

from . import config


def token_response(token: str) -> dict:
    return {"access_token": token}


def signJWT(UserId: str) -> dict:
    expires = int(time.time()) + config.JWT_EXPIRE_MINUTES * 60
    payload = {
        "UserId": UserId,
        "expires": expires,  # kept for backwards compatibility with existing tokens
        "exp": expires,  # standard claim, also validated by PyJWT
    }
    token = jwt.encode(payload, config.JWT_SECRET_KEY, algorithm=config.ALGORITHM)
    return token_response(token)


def decodeJWT(token: str) -> dict | None:
    """Return the payload of a valid, unexpired token, otherwise None."""
    try:
        decoded = jwt.decode(token, config.JWT_SECRET_KEY, algorithms=[config.ALGORITHM])
    except jwt.PyJWTError:
        return None
    if decoded.get("expires", 0) < time.time():
        return None
    return decoded
