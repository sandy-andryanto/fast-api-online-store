"""
This file is part of the Sandy Andryanto Online Store Website.

@author     Sandy Andryanto <sandy.andryanto.official@gmail.com>
@copyright  2025

For the full copyright and license information,
please view the LICENSE.md file that was distributed
with this source code.
"""

"""Shared product helpers used by the home, shop and order views."""

import math
import random
from decimal import Decimal

from sqlalchemy import and_, func
from sqlalchemy.orm import Session

from .model import Product
from .utils import utcnow


def published_filter():
    # Compare against the application's UTC clock (the same clock that wrote
    # published_date) instead of the DB server's local NOW().
    return and_(Product.status == 1, Product.published_date <= utcnow())


def top_rating(db: Session) -> int:
    return db.query(func.max(Product.total_rating)).filter(published_filter()).scalar() or 0


def stars(rating, top) -> int:
    """Rating relative to the best product, on a 0-5 scale."""
    if not top:
        return 0
    return math.ceil(Decimal(rating or 0) / Decimal(top) * 100 / 20)


def price_old(price) -> Decimal:
    return Decimal(price) + Decimal(price) * Decimal("0.05")


def product_card(row: Product, top: int) -> dict:
    return {
        "id": row.id,
        "name": row.name,
        "image": row.image,
        "category": row.categories[0].name if row.categories else None,
        "price": row.price,
        "price_old": price_old(row.price),
        "newest": random.choice([True, False]),
        "discount": random.choice([True, False]),
        "total_rating": stars(row.total_rating, top),
    }
