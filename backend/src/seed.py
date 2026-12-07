"""
This file is part of the Sandy Andryanto Online Store Website.

@author     Sandy Andryanto <sandy.andryanto.official@gmail.com>
@copyright  2025

For the full copyright and license information,
please view the LICENSE.md file that was distributed
with this source code.
"""

"""Development seed data (runs on startup only when APP_ENV=development)."""

import random
from datetime import timedelta

from sqlalchemy.orm import Session
from sqlalchemy.sql.expression import func

from . import config
from .database import SessionLocal
from .model import (Authentication, Brand, Category, Colour, Payment, Product, ProductImage, ProductInventory,
                    ProductReview, Setting, Size, User)
from .utils import hash_password, utcnow

IMAGE_BASE = "https://5an9y4lf0n50.github.io/demo-images/demo-commerce/"


def _image(n: int) -> str:
    return f"{IMAGE_BASE}product{n:02d}.png"


class Seed:

    def run(self):
        if not config.IS_DEV:
            return
        # Faker is a dev-only dependency, so import it lazily.
        from faker import Faker

        self.fake = Faker()
        # One session for everything, always closed (the old code leaked one per seed_* call).
        db = SessionLocal()
        try:
            self.seed_user(db)
            self.seed_setting(db)
            self.seed_category(db)
            self.seed_brand(db)
            self.seed_size(db)
            self.seed_colour(db)
            self.seed_payment(db)
            self.seed_product(db)
        finally:
            db.close()

    def seed_category(self, db: Session):
        if db.query(Category).count() > 0:
            return
        items = ["Laptop", "Smartphone", "Camera", "Accessories", "Others"]
        for index, name in enumerate(items):
            db.add(Category(
                displayed=1 if index < 3 else 0,
                name=name,
                image=_image(index + 1),
                description=self.fake.paragraph(),
                status=1,
            ))
        db.commit()

    def seed_setting(self, db: Session):
        # Bug fix: this used to check the *categories* table, so settings were
        # skipped (or duplicated) depending on the order the tables were seeded.
        if db.query(Setting).count() > 0:
            return
        current = utcnow()
        settings = {
            "about_section": "Lorem ipsum dolor sit amet, consectetur adipisicing elit, sed do eiusmod tempor incididunt ut.",
            "com_location": "West Java, Indonesia",
            "com_phone": "+62-898-921-8470",
            "com_email": "sandy.andryanto.official@gmail.com",
            "com_currency": "USD",
            "installed": 1,
            "discount_active": 1,
            "discount_value": 5,
            "discount_start": current.strftime("%Y-%m-%d %H:%M:%S"),
            "discount_end": (current + timedelta(days=7)).strftime("%Y-%m-%d %H:%M:%S"),
            "taxes_value": 10,
            "total_shipment": 50,
        }
        for key, value in settings.items():
            db.add(Setting(key_name=key, key_value=str(value), status=1))
        db.commit()

    def seed_brand(self, db: Session):
        if db.query(Brand).count() > 0:
            return
        for name in ["Samsung", "LG", "Sony", "Apple", "Microsoft"]:
            db.add(Brand(name=name, description=self.fake.paragraph(), status=1))
        db.commit()

    def seed_colour(self, db: Session):
        if db.query(Colour).count() > 0:
            return
        items = {
            "#FF0000": "Red",
            "#0000FF": "Blue",
            "#FFFF00": "Yellow",
            "#000000": "Black",
            "#FFFFFF": "White",
            "#666": "Dark Gray",
            "#AAA": "Light Gray",
        }
        for code, name in items.items():
            db.add(Colour(code=code, name=name, status=1))
        db.commit()

    def seed_size(self, db: Session):
        if db.query(Size).count() > 0:
            return
        for name in ["11 to 12 Inches", "13 to 14 Inches", "15 to 16 Inches", "17 to 18 Inches"]:
            db.add(Size(name=name, description=self.fake.paragraph(), status=1))
        db.commit()

    def seed_payment(self, db: Session):
        if db.query(Payment).count() > 0:
            return
        for name in ["Direct Bank Transfer", "Cheque Payment", "Paypal System"]:
            db.add(Payment(name=name, description=self.fake.paragraph(), status=1))
        db.commit()

    def seed_product(self, db: Session):
        if db.query(Product).count() > 0:
            return

        images = [_image(n) for n in range(1, 10)]
        colours = db.query(Colour).all()
        sizes = db.query(Size).all()
        now = utcnow()

        for number in range(1, 10):
            product = Product(
                brand=db.query(Brand).order_by(func.rand()).first(),
                image=random.choice(images),
                sku=f"P00{number}",
                name=f"Product {number}",
                price=random.randint(100, 999),
                total_order=random.randint(100, 1000),
                total_rating=random.randint(100, 1000),
                published_date=now,
                details=self.fake.paragraph(),
                description=self.fake.paragraph(),
                status=1,
            )
            product.categories.extend(db.query(Category).order_by(func.rand()).limit(3).all())
            db.add(product)

            for i in range(1, 4):
                db.add(ProductImage(product=product, path=random.choice(images), sort=i, status=1))

            for reviewer in db.query(User).order_by(func.rand()).limit(5).all():
                db.add(ProductReview(
                    product=product,
                    user=reviewer,
                    rating=random.randint(0, 100),
                    review=self.fake.paragraph(),
                    status=1,
                ))

            for colour in colours:
                for size in sizes:
                    db.add(ProductInventory(product=product, colour=colour, size=size, status=1, stock=random.randint(1, 100)))

        db.commit()

    def seed_user(self, db: Session):
        if db.query(User).count() > 0:
            return

        fake = self.fake
        now = utcnow()
        password = hash_password("Qwerty123!")  # hash once - bcrypt is deliberately slow

        for _ in range(10):
            male = random.random() < 0.5
            email = fake.unique.ascii_safe_email()
            user = User(
                email=email,
                phone=fake.unique.phone_number(),
                password=password,
                first_name=fake.first_name_male() if male else fake.first_name_female(),
                last_name=fake.last_name(),
                gender="M" if male else "F",
                country=fake.country(),
                city=fake.city(),
                zip_code=fake.zipcode(),
                address=fake.street_address(),
                status=1,
            )
            db.add(user)
            db.add(Authentication(user=user, type="email-confirm", credential=email, token=fake.uuid4(), expired_at=now, status=1))

        db.commit()
