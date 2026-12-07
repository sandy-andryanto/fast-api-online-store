"""
This file is part of the Sandy Andryanto Online Store Website.

@author     Sandy Andryanto <sandy.andryanto.official@gmail.com>
@copyright  2025

For the full copyright and license information,
please view the LICENSE.md file that was distributed
with this source code.
"""

"""Small helpers that do not depend on the models."""

import string
from datetime import datetime, timezone

import bcrypt
from sqlalchemy import inspect as sa_inspect


def utcnow() -> datetime:
    """Naive UTC timestamp (the DB columns are naive DateTime)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


# ---- passwords -------------------------------------------------------------
# bcrypt only looks at the first 72 bytes; newer bcrypt releases raise instead of
# silently truncating, so truncate explicitly (same behaviour passlib had).
def _pw_bytes(password: str) -> bytes:
    return password.encode("utf-8")[:72]


def hash_password(password: str) -> str:
    return bcrypt.hashpw(_pw_bytes(password), bcrypt.gensalt()).decode("ascii")


def verify_password(password: str, hashed: str | None) -> bool:
    if not hashed:
        return False
    try:
        return bcrypt.checkpw(_pw_bytes(password), hashed.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def password_is_strong(password: str) -> bool:
    """>= 8 chars with an uppercase, a lowercase, a digit and a special character."""
    return (
        len(password) >= 8
        and any(c.isupper() for c in password)
        and any(c.islower() for c in password)
        and any(c.isdigit() for c in password)
        and any(c in string.punctuation for c in password)
    )


WEAK_PASSWORD_MESSAGE = (
    "Password is weak. Recommended passwords contain at least 8 characters, "
    "one uppercase, one lowercase, one number, and one special character."
)


# ---- querying / serialising ------------------------------------------------
def order_clause(model, column: str | None, direction: str | None, default: str = "id"):
    """Build an ORDER BY from user input without ever putting it into raw SQL.

    Accepts "id" or "products.id"; unknown columns fall back to `default`.
    """
    columns = model.__table__.columns
    col = columns.get((column or default).split(".")[-1])
    if col is None:
        col = columns[default]
    return col.asc() if (direction or "desc").lower() == "asc" else col.desc()


def serialize(obj, exclude: tuple[str, ...] = ()) -> dict | None:
    """Column values of an ORM object as a plain dict (never touches relationships)."""
    if obj is None:
        return None
    return {attr.key: getattr(obj, attr.key) for attr in sa_inspect(obj).mapper.column_attrs if attr.key not in exclude}


def parse_id_list(value: str) -> list[int]:
    return [int(x) for x in value.split(",") if x.strip()]
