"""
This file is part of the Sandy Andryanto Online Store Website.

@author     Sandy Andryanto <sandy.andryanto.official@gmail.com>
@copyright  2025

For the full copyright and license information,
please view the LICENSE.md file that was distributed
with this source code.
"""

from fastapi import APIRouter, Depends, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from sqlalchemy import and_, desc
from sqlalchemy.orm import Session

from .catalog import product_card, published_filter, top_rating
from .database import get_db
from .model import Category, NewsLetter, Product, Setting
from .schema import NewsLetterSchema
from .utils import serialize, utcnow

view_home = APIRouter()


@view_home.get("/api/ping")
def ping():
    payload = {
        "status": True,
        "message": "Connected Established !!"
    }
    return JSONResponse(content=jsonable_encoder(payload), status_code=200)


def _displayed_categories(db: Session):
    return db.query(Category).filter(and_(Category.status == 1, Category.displayed == 1)).order_by(Category.name)


@view_home.get("/api/home/component")
def view_home_component(db: Session = Depends(get_db)):

    setting = {row.key_name: row.key_value for row in db.query(Setting).all()}
    categories = [serialize(c) for c in _displayed_categories(db).all()]

    return JSONResponse(content=jsonable_encoder({"setting": setting, "categories": categories}), status_code=200)


@view_home.get("/api/home/page")
def view_home_page(db: Session = Depends(get_db)):

    top = top_rating(db)

    def products_by(column, limit):
        rows = db.query(Product).filter(published_filter()).order_by(desc(column)).limit(limit).all()
        return [product_card(row, top) for row in rows]

    payload = {
        "categories": [serialize(c) for c in _displayed_categories(db).limit(3).all()],
        "products": products_by(Product.id, 4),
        "topSellings": products_by(Product.total_rating, 6),
        "bestSellers": products_by(Product.total_order, 3),
    }
    return JSONResponse(content=jsonable_encoder(payload), status_code=200)


@view_home.post("/api/newsletter/send")
def view_newsletter(request: Request, form: NewsLetterSchema, db: Session = Depends(get_db)):

    now = utcnow()
    model = db.query(NewsLetter).filter(NewsLetter.email == form.email).first()

    if model is None:
        model = NewsLetter(
            ip_address=request.client.host if request.client else "0.0.0.0",
            email=form.email,
            status=1,
            created_at=now,
            updated_at=now,
        )
        db.add(model)
        db.commit()
        db.refresh(model)

    payload = {
        "status": True,
        "data": serialize(model),
        "message": "Your subscription request has been sent. Thank you!"
    }
    return JSONResponse(content=jsonable_encoder(payload), status_code=200)
