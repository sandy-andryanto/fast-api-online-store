"""
This file is part of the Sandy Andryanto Online Store Website.

@author     Sandy Andryanto <sandy.andryanto.official@gmail.com>
@copyright  2025

For the full copyright and license information,
please view the LICENSE.md file that was distributed
with this source code.
"""

from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, Depends, Query
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from sqlalchemy import desc, func, or_
from sqlalchemy.orm import Session

from .catalog import product_card, published_filter, top_rating
from .database import get_db
from .model import Brand, Category, Product, products_categories
from .utils import order_clause, parse_id_list

view_shop = APIRouter()


@view_shop.get("/api/shop/filter")
def view_shop_filter(db: Session = Depends(get_db)):

    top = top_rating(db)
    top_selling = db.query(Product).filter(published_filter()).order_by(desc(Product.total_rating)).limit(3).all()
    max_price, min_price = db.query(func.max(Product.price), func.min(Product.price)).filter(published_filter()).one()

    categories = (
        db.query(Category.id, Category.name, func.count(products_categories.c.product_id).label("total"))
        .join(products_categories, Category.id == products_categories.c.category_id)
        .group_by(Category.id, Category.name)
        .all()
    )
    brands = (
        db.query(Brand.id, Brand.name, func.count(Product.id).label("total"))
        .join(Product, Brand.id == Product.brand_id)
        .group_by(Brand.id, Brand.name)
        .all()
    )

    payload = {
        "categories": [{"id": r.id, "name": r.name, "total": r.total} for r in categories],
        "brands": [{"id": r.id, "name": r.name, "total": r.total} for r in brands],
        "tops": [product_card(row, top) for row in top_selling],
        # An empty catalogue used to crash here with AttributeError on None.
        "maxPrice": max_price or 0,
        "minPrice": min_price or 0,
    }
    return JSONResponse(content=jsonable_encoder(payload), status_code=200)


def _decimal(value: str) -> Decimal | None:
    try:
        return Decimal(value)
    except InvalidOperation:
        return None


@view_shop.get("/api/shop/list")
def view_shop_list(
        db: Session = Depends(get_db),
        page: int = Query(1, ge=1),
        limit: int = Query(10, ge=1, le=100),
        order: str = "products.id",
        dir: str = "desc",
        search: str | None = None,
        brand: str | None = None,
        category: str | None = None,
        priceMin: str | None = None,
        priceMax: str | None = None
    ):

    top = top_rating(db)
    total = db.query(Product).filter(published_filter()).count()
    data = db.query(Product).filter(published_filter())

    if search:
        like = f"%{search}%"
        data = data.filter(or_(Product.name.ilike(like), Product.sku.ilike(like), Product.description.ilike(like), Product.details.ilike(like)))

    try:
        if category:
            # any() avoids the duplicate rows (and wrong counts) a JOIN produced
            # when a product matched several of the selected categories.
            data = data.filter(Product.categories.any(Category.id.in_(parse_id_list(category))))
        if brand:
            data = data.filter(Product.brand_id.in_(parse_id_list(brand)))
    except ValueError:
        return JSONResponse(content="brand and category must be comma separated ids.", status_code=400)

    if priceMin and (price_min := _decimal(priceMin)) is not None:
        data = data.filter(Product.price >= price_min)
    if priceMax and (price_max := _decimal(priceMax)) is not None:
        data = data.filter(Product.price <= price_max)

    total_filtered = data.count()
    rows = data.order_by(order_clause(Product, order, dir)).limit(limit).offset((page - 1) * limit).all()

    result = [{**product_card(row, top), "category": ", ".join(c.name for c in row.categories)} for row in rows]

    payload = {
        "total_filtered": total_filtered,
        "total_all": total,
        "list": result,
        "limit": limit,
        "order": order,
        "sort": dir,
    }
    return JSONResponse(content=jsonable_encoder(payload), status_code=200)
