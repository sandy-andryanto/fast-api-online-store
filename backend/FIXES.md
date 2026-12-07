# Bugs fixed during the uv migration

## Auth / security
- **Newly registered users could never log in.** Login required an `email-confirm` row with status 1, but confirming the e-mail sets it to 2. Login now checks `user.status == 1`.
- **Password reset wiped the password** (`'password': hash` then `'password': None` in the same dict) and used an invalid `WHERE` (`User == obj`). Both fixed; reset tokens are now type-checked and expiry-checked.
- **Account takeover:** `/auth/email/forgot` returned the reset token in the response. Tokens (also for register) are now only returned when `APP_ENV=development`.
- E-mail confirm accepted *any* pending token (including reset tokens) and ignored expiry.
- JWTs lasted ~285 years. Now `JWT_EXPIRE_MINUTES` (default 7 days) + standard `exp` claim; old tokens stay valid until their own expiry. `ALGORITHM` is restricted to HS256/384/512.
- `auth_user()` opened a DB session per call and never closed it (connection leak), and mutated the ORM object's `__dict__`. Replaced by a `get_current_user` dependency.
- `POST /api/order/review/{id}` had no JWT check (a bad token caused a 500).
- **SQL injection** via `order`/`dir`/`order_dir`/`order_desc` (interpolated into `text()`): replaced by a column whitelist.
- **IDOR:** any user could view (`/order/detail/{id}`) or delete (`/order/cancel/{id}`) another user's order. Ownership is now enforced.
- Profile image upload: extension allow-list, 5 MB limit, and old-file deletion restricted to the uploads folder.
- CORS `*` combined with `allow_credentials=True` is invalid; credentials are now only enabled with explicit origins (`CORS_ORIGINS`).

## Data / logic
- `/api/profile/activity` filtered with `User.id == ...` on an Activity query -> cross join, returned everyone's activities.
- Cart: the first item was counted twice in the order totals; invalid size/colour left an empty order; no stock/qty validation; unknown product -> 500.
- Cart page: colours were filtered/sorted by `Size` (cross join with sizes).
- Wishlist: `product.users = [user]` removed every other user's wishlist entry for that product.
- Checkout: crashed without an open order; `None` billing fields violated NOT NULL; stock could go negative (unsigned column); totals now derived from the cart lines.
- Cancelling a completed order now returns the stock; `orders_carts` rows are flushed before the delete (autoflush is off).
- Shop list: category filter JOIN duplicated products / inflated counts; bad ids -> 500; price filter needed both bounds.
- Home / shop / cart / reviews crashed on empty catalogue or zero ratings (`None.total_rating`, division by zero, `[...][0]` on empty categories).
- `published_date <= NOW()` compared a UTC value with the DB server's local time; now uses the app's UTC clock.
- Mixed `datetime.now()` / `utcnow()` everywhere -> consistently naive UTC; `updated_at` now auto-updates.
- Seed: `seed_setting` checked the categories table; sessions were never closed.
- DB URL built by string concatenation broke on special characters in the password and crashed on missing env vars (clear error now).
- Register: `name` required >= 8 characters (rejected "Sandy"); now >= 3. Duplicate-email race handled. Password policy message promised a lowercase letter the check never enforced.
- `main.py` created tables and seeded at import time; moved to the app lifespan.

## Packaging
- `requirements.txt` (CRLF, ~50 unpinned packages incl. unused/incompatible ones: `sqlalchemy-migrate`, `mysqlclient`, `mysql-connector`, `python-jose`, `fastapi-utils`, `cbfa`, `importmonkey`, `autopep8`, `ujson`...) -> 8 direct dependencies in `pyproject.toml`.
- `passlib` (unmaintained, needed the `bcrypt==3.2.2` pin) and `password-strength` replaced with ~20 lines using `bcrypt` directly; existing bcrypt hashes keep working.
- `.flake8` (inline comment made it invalid) replaced by ruff config in `pyproject.toml`.

## Left as-is (your call)
- Table name `newsLetters` is camelCase (case-sensitive on Linux MySQL) - renaming needs a migration.
- Checkout still clears the user's whole wishlist (original behaviour, looks odd).
- The `newest` / `discount` flags on products are random per request (original behaviour).
- No e-mail sending exists; wire it up before production.
