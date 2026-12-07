"""
This file is part of the Sandy Andryanto Online Store Website.

@author     Sandy Andryanto <sandy.andryanto.official@gmail.com>
@copyright  2025

For the full copyright and license information,
please view the LICENSE.md file that was distributed
with this source code.
"""

import random
from datetime import datetime
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, Depends, Query
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from sqlalchemy import desc, func
from sqlalchemy.orm import Session

from .catalog import price_old, published_filter, stars, top_rating
from .database import get_db
from .model import (Activity, Colour, Order, OrderBilling, OrderDetail, Payment, Product, ProductImage,
                    ProductInventory, ProductReview, Setting, Size, User)
from .schema import CheckoutSchema, CreateCartSchema, CreateReviewSchema
from .security import get_current_user
from .utils import order_clause, serialize, utcnow

view_order = APIRouter()


# ---- helpers -----------------------------------------------------------------
def _error(message: str, status_code: int = 400):
    return JSONResponse(content=message, status_code=status_code)


def _log(db: Session, user: User, subject: str, event: str, description: str):
    now = utcnow()
    db.add(Activity(user_id=user.id, subject=subject, event=event, description=description, created_at=now, updated_at=now))


def open_order(db: Session, user_id: int) -> Order | None:
    return db.query(Order).filter(Order.status == 0, Order.user_id == user_id).order_by(desc(Order.id)).first()


def cart_items(db: Session, order_id: int) -> list[dict]:
    rows = (
        db.query(OrderDetail, Product.name, Product.image)
        .join(ProductInventory, OrderDetail.inventory_id == ProductInventory.id)
        .join(Product, ProductInventory.product_id == Product.id)
        .filter(OrderDetail.order_id == order_id)
        .all()
    )
    return [{"name": name, "image": image, "price": d.price, "qty": d.qty, "total": d.total} for d, name, image in rows]


def pricing(db: Session) -> tuple[Decimal, Decimal, Decimal]:
    """(discount %, taxes %, shipment) from the settings table."""
    keys = ("discount_value", "taxes_value", "total_shipment")
    values = {s.key_name: s.key_value for s in db.query(Setting).filter(Setting.key_name.in_(keys)).all()}

    def dec(key: str) -> Decimal:
        try:
            return Decimal(str(values.get(key, 0)))
        except InvalidOperation:
            return Decimal(0)

    return dec("discount_value"), dec("taxes_value"), dec("total_shipment")


def recalc_cart(db: Session, order: Order, now: datetime):
    """Derive the cart totals from its lines (autoflush is off, so flush first)."""
    db.flush()
    subtotal, items = (
        db.query(func.coalesce(func.sum(OrderDetail.total), 0), func.coalesce(func.sum(OrderDetail.qty), 0))
        .filter(OrderDetail.order_id == order.id)
        .one()
    )
    order.subtotal = Decimal(subtotal)
    order.total_item = int(items)
    order.total_paid = order.subtotal
    order.updated_at = now


def invoice_ticks(now: datetime) -> str:
    delta = now - datetime(1, 1, 1)
    return str((delta.days * 86400 + delta.seconds) * 10_000_000 + delta.microseconds * 10)


# ---- wishlist / session ------------------------------------------------------
@view_order.get("/api/order/wishlist/{id}")
def view_order_wishlist(id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):

    product = db.get(Product, id)
    if product is None:
        return _error("We can't find a product with that id.", 404)

    # Bug fix: `product.users = [user]` replaced every other user's wishlist entry.
    if user not in product.users:
        product.users.append(user)
        _log(db, user, "Add Wishlist", "Add Product To Wishlist", "Your has been added product to your wishlist.")
        db.commit()
        db.refresh(product)

    return JSONResponse(content=jsonable_encoder(serialize(product)), status_code=200)


@view_order.get("/api/order/session")
def view_order_session(db: Session = Depends(get_db), user: User = Depends(get_current_user)):

    order = open_order(db, user.id)
    payload = {
        "carts": cart_items(db, order.id) if order else [],
        "order": serialize(order),
        "whislists": [serialize(p) for p in user.products],
    }
    return JSONResponse(content=jsonable_encoder(payload), status_code=200)


# ---- cart --------------------------------------------------------------------
@view_order.get("/api/order/cart/{id}")
def view_order_list_cart(id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):

    product = db.get(Product, id)
    if product is None:
        return _error("We can't find a product with that id.", 404)

    top = top_rating(db)
    related = (
        db.query(Product)
        .filter(published_filter(), Product.id != id)
        .order_by(desc(Product.total_order))
        .limit(3)
        .all()
    )

    payload = {
        "images": [serialize(i) for i in db.query(ProductImage).filter(ProductImage.product_id == id).order_by(ProductImage.sort).all()],
        "product": {
            "id": product.id,
            "name": product.name,
            "image": product.image,
            "categories": [serialize(c) for c in product.categories],
            "price": product.price,
            "price_old": price_old(product.price),
            "newest": random.choice([True, False]),
            "discount": random.choice([True, False]),
            "total_rating": stars(product.total_rating, top),
            "description": product.description,
            "details": product.details,
        },
        "productRelated": [
            {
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
            for row in related
        ],
        "sizes": [serialize(s) for s in db.query(Size).filter(Size.status == 1).order_by(Size.name.asc()).all()],
        # Bug fix: this filtered/sorted on Size, which cross-joined colours with sizes.
        "colours": [serialize(c) for c in db.query(Colour).filter(Colour.status == 1).order_by(Colour.name.asc()).all()],
        "inventories": [serialize(i) for i in db.query(ProductInventory).filter(ProductInventory.product_id == id).all()],
    }
    return JSONResponse(content=jsonable_encoder(payload), status_code=200)


@view_order.post("/api/order/cart/{id}")
def view_order_create_cart(id: int, form: CreateCartSchema, db: Session = Depends(get_db), user: User = Depends(get_current_user)):

    now = utcnow()
    product = db.get(Product, id)
    if product is None:
        return _error("We can't find a product with that id.", 404)

    inventory = db.query(ProductInventory).filter(
        ProductInventory.product_id == id,
        ProductInventory.size_id == form.size_id,
        ProductInventory.colour_id == form.colour_id,
        ProductInventory.status == 1,
    ).first()
    if inventory is None:
        return _error("The selected size and colour are not available for this product.")

    order = open_order(db, user.id)
    cart = None
    if order is not None:
        cart = db.query(OrderDetail).filter(OrderDetail.inventory_id == inventory.id, OrderDetail.order_id == order.id).first()

    new_qty = form.qty + (cart.qty if cart else 0)
    if new_qty > (inventory.stock or 0):
        return _error("Not enough stock available for the selected size and colour.")

    if order is None:
        order = Order(
            user_id=user.id,
            invoice_number=invoice_ticks(now),
            total_item=0,
            subtotal=0,
            total_paid=0,
            status=0,
            created_at=now,
            updated_at=now,
        )
        db.add(order)
        db.flush()

    # Bug fix: the order used to be created already holding this line's qty/total and
    # then had them added again, so the first item was always counted twice.
    if cart is not None:
        cart.price = product.price
        cart.qty = new_qty
        cart.total = product.price * new_qty
        cart.updated_at = now
    else:
        db.add(OrderDetail(
            order_id=order.id,
            inventory_id=inventory.id,
            price=product.price,
            qty=form.qty,
            total=product.price * form.qty,
            created_at=now,
            updated_at=now,
        ))

    recalc_cart(db, order, now)
    _log(db, user, "Add Cart", "Add Product To Cart", "Your has been added product to cart.")
    db.commit()

    return JSONResponse(content=jsonable_encoder(serialize(order)), status_code=200)


# ---- reviews -----------------------------------------------------------------
@view_order.get("/api/order/review/{id}")
def view_order_review(id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):

    reviews = db.query(ProductReview).filter(ProductReview.product_id == id).order_by(desc(ProductReview.id)).all()
    top = max((r.rating or 0 for r in reviews), default=0)  # no reviews / all zero used to divide by zero

    def index(row) -> Decimal:
        return (Decimal(row.rating or 0) / Decimal(top) * 100) if top else Decimal(0)

    result = [
        {
            "id": r.id,
            "created_at": r.created_at,
            "review": r.review,
            "rating_index": index(r) / 20,
            "percentage": int(-(-index(r) // 1)),  # ceil
        }
        for r in reviews
    ]
    return JSONResponse(content=jsonable_encoder(result), status_code=200)


@view_order.post("/api/order/review/{id}")
def view_order_create_review(id: int, form: CreateReviewSchema, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    # Bug fix: this route had no JWT dependency, so a bad token produced a 500 (KeyError).

    product = db.get(Product, id)
    if product is None:
        return _error("We can't find a product with that id.", 404)

    review = ProductReview(product_id=id, user_id=user.id, rating=form.rating, review=form.review)
    db.add(review)
    _log(db, user, "Create new review", "Add review to " + product.name, "Your has been added new review to " + product.name)
    db.commit()
    db.refresh(review)

    return JSONResponse(content=jsonable_encoder(serialize(review)), status_code=200)


# ---- checkout ----------------------------------------------------------------
@view_order.get("/api/order/initial")
def view_order_initial(db: Session = Depends(get_db), user: User = Depends(get_current_user)):

    order = open_order(db, user.id)
    if order is None:
        return _error("You don't have an active order.")  # used to crash with AttributeError

    discount, taxes, shipment = pricing(db)
    subtotal = Decimal(order.subtotal)
    total_discount = subtotal * (discount / 100)
    total_taxes = subtotal * (taxes / 100)
    total_item = db.query(func.sum(OrderDetail.qty)).filter(OrderDetail.order_id == order.id).scalar() or 0

    payload = {
        "order": {
            "id": order.id,
            "invoice_number": order.invoice_number,
            "total_item": total_item,
            "subtotal": subtotal,
            "total_discount": total_discount,
            "total_taxes": total_taxes,
            "total_shipment": shipment,
            "total_paid": (subtotal + total_taxes + shipment) - total_discount,
        },
        "carts": cart_items(db, order.id),
        "user": {
            "email": user.email,
            "phone": user.phone,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "gender": user.gender,
            "country": user.country,
            "city": user.city,
            "zip_code": user.zip_code,
            "address": user.address,
            "notes": "",
        },
        "payments": [serialize(p) for p in db.query(Payment).filter(Payment.status == 1).order_by(Payment.name.asc()).all()],
        "discount": discount,
        "taxes": taxes,
        "shipment": shipment,
    }
    return JSONResponse(content=jsonable_encoder(payload), status_code=200)


@view_order.post("/api/order/checkout")
def view_order_checkout_submit(form: CheckoutSchema, db: Session = Depends(get_db), user: User = Depends(get_current_user)):

    now = utcnow()
    order = open_order(db, user.id)
    if order is None:
        return _error("You don't have an active order.")

    details = db.query(OrderDetail).filter(OrderDetail.order_id == order.id).all()
    if not details:
        return _error("Your cart is empty.")

    payment = db.query(Payment).filter(Payment.id == form.payment_id, Payment.status == 1).first()
    if payment is None:
        return _error("Please choose a valid payment method.")

    # Lock the inventory rows so two simultaneous checkouts can't oversell.
    for detail in details:
        inventory = db.query(ProductInventory).filter(ProductInventory.id == detail.inventory_id).with_for_update().first()
        if inventory is None or (inventory.stock or 0) < detail.qty:
            db.rollback()
            return _error("Some items in your cart are no longer in stock.")
        inventory.stock = inventory.stock - detail.qty
        product = db.get(Product, inventory.product_id)
        product.total_order = (product.total_order or 0) + detail.qty

    # The old code cleared the wishlist inside the loop above; once is enough.
    user.products = []

    discount, taxes, shipment = pricing(db)
    subtotal = sum((Decimal(d.total) for d in details), Decimal(0))
    order.subtotal = subtotal
    order.total_shipment = shipment
    order.total_discount = subtotal * (discount / 100)
    order.total_taxes = subtotal * (taxes / 100)
    order.total_paid = (subtotal + order.total_taxes + shipment) - order.total_discount
    order.total_item = sum(d.qty for d in details)
    order.payment_id = payment.id
    order.status = 1
    order.updated_at = now

    # description is NOT NULL, but optional form fields can be None -> IntegrityError before.
    for name in ("first_name", "last_name", "gender", "email", "phone", "address", "country", "city", "zip_code", "notes"):
        db.add(OrderBilling(order_id=order.id, name=name, description=getattr(form, name) or ""))

    _log(db, user, "Checkout Order", "Completed Checkout Current Order", "Your order has been finished.")
    db.commit()

    return JSONResponse(content=jsonable_encoder(serialize(order)), status_code=200)


# ---- order history -----------------------------------------------------------
@view_order.get("/api/order/list")
def view_order_list(
        db: Session = Depends(get_db),
        user: User = Depends(get_current_user),
        page: int = Query(1, ge=1),
        limit: int = Query(10, ge=1, le=100),
        order: str = "orders.id",
        dir: str = "desc",
        search: str | None = None
    ):

    query = db.query(Order).filter(Order.user_id == user.id)
    total = query.count()

    if search:
        query = query.filter(Order.invoice_number.ilike(f"%{search}%"))

    total_filtered = query.count()
    rows = query.order_by(order_clause(Order, order, dir)).limit(limit).offset((page - 1) * limit).all()

    payload = {
        "list": [serialize(r) for r in rows],
        "total_all": total,
        "total_filtered": total_filtered,
        "limit": limit,
    }
    return JSONResponse(content=jsonable_encoder(payload), status_code=200)


@view_order.get("/api/order/detail/{id}")
def view_order_detail(id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):

    # Bug fix: any logged-in user could read any other user's order (no ownership check).
    order = db.query(Order).filter(Order.id == id, Order.user_id == user.id).first()
    if order is None:
        return _error("We can't find a record with id is invalid")

    subtotal = Decimal(order.subtotal or 0)
    payload = {
        "discount": (Decimal(order.total_discount) / subtotal * 100) if subtotal else Decimal(0),
        "taxes": (Decimal(order.total_taxes) / subtotal * 100) if subtotal else Decimal(0),
        "shipment": order.total_shipment,
        "carts": cart_items(db, order.id),
        "order": serialize(order),
        "payment": serialize(db.query(Payment).filter(Payment.id == order.payment_id).first()),
        "billing": {b.name: b.description for b in db.query(OrderBilling).filter(OrderBilling.order_id == order.id).all()},
    }
    return JSONResponse(content=jsonable_encoder(payload), status_code=200)


@view_order.get("/api/order/cancel/{id}")
def view_order_cancel(id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):

    # Bug fix: previously any user could delete any order.
    order = db.query(Order).filter(Order.id == id, Order.user_id == user.id).first()
    if order is None:
        return _error("We can't find a record with id is invalid")

    if order.status != 0:
        # A completed order had its stock deducted at checkout - give it back.
        for detail in db.query(OrderDetail).filter(OrderDetail.order_id == order.id).all():
            inventory = db.get(ProductInventory, detail.inventory_id)
            if inventory is not None:
                inventory.stock = (inventory.stock or 0) + detail.qty
                product = db.get(Product, inventory.product_id)
                product.total_order = max(0, (product.total_order or 0) - detail.qty)

    db.query(OrderDetail).filter(OrderDetail.order_id == order.id).delete(synchronize_session=False)
    db.query(OrderBilling).filter(OrderBilling.order_id == order.id).delete(synchronize_session=False)
    order.products = []
    db.flush()  # autoflush is off: make sure orders_carts rows are gone before deleting the order
    db.query(Order).filter(Order.id == order.id).delete(synchronize_session=False)

    _log(db, user, "Cancel Order", "Canceling Current Order", "Your has been canceling current order.")
    db.commit()

    return JSONResponse(content=jsonable_encoder({"status": True}), status_code=200)
