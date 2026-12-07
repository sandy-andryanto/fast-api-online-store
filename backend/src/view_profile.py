"""
This file is part of the Sandy Andryanto Online Store Website.

@author     Sandy Andryanto <sandy.andryanto.official@gmail.com>
@copyright  2025

For the full copyright and license information,
please view the LICENSE.md file that was distributed
with this source code.
"""

import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Query, UploadFile
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from . import config
from .auth import signJWT
from .database import get_db
from .model import Activity, User
from .schema import UserPasswordSchema, UserProfileSchema
from .security import get_current_user
from .utils import WEAK_PASSWORD_MESSAGE, hash_password, order_clause, password_is_strong, serialize, utcnow, verify_password

view_profile = APIRouter()

ALLOWED_IMAGE_EXTENSIONS = {"jpg", "jpeg", "png", "gif", "webp"}
MAX_IMAGE_BYTES = 5 * 1024 * 1024


def _log(db: Session, user: User, subject: str, event: str, description: str):
    now = utcnow()
    db.add(Activity(user_id=user.id, subject=subject, event=event, description=description, created_at=now, updated_at=now))


@view_profile.get("/api/profile/detail")
def view_profile_me(user: User = Depends(get_current_user)):
    return JSONResponse(content=jsonable_encoder(serialize(user, exclude=("password",))), status_code=200)


@view_profile.get("/api/profile/activity")
def view_profile_activity(
        db: Session = Depends(get_db),
        user: User = Depends(get_current_user),
        page: int = Query(1, ge=1),
        limit: int = Query(10, ge=1, le=100),
        order_dir: str = "activities.id",
        order_desc: str = "desc",
        search: str | None = None
    ):

    # Bug fix: this used `filter(User.id == user_id)` on an Activity query, which
    # produced a cross join and returned *every* user's activities.
    query = db.query(Activity).filter(Activity.user_id == user.id)
    total = query.count()

    if search:
        query = query.filter(or_(Activity.event.ilike(f"%{search}%"), Activity.description.ilike(f"%{search}%")))

    rows = query.order_by(order_clause(Activity, order_dir, order_desc)).limit(limit).offset((page - 1) * limit).all()

    payload = {"total": total, "data": [serialize(r) for r in rows]}
    return JSONResponse(content=jsonable_encoder(payload), status_code=200)


@view_profile.post("/api/profile/update")
def view_profile_update(form: UserProfileSchema, db: Session = Depends(get_db), user: User = Depends(get_current_user)):

    if db.query(User).filter(and_(User.email == form.email, User.id != user.id)).count() > 0:
        return JSONResponse(content="The e-mail address has already been taken.!", status_code=400)

    if db.query(User).filter(and_(User.phone == form.phone, User.id != user.id)).count() > 0:
        return JSONResponse(content="The phone number has already been taken.!", status_code=400)

    for field in ("email", "phone", "first_name", "last_name", "gender", "country", "city", "address", "zip_code"):
        setattr(user, field, getattr(form, field))
    user.updated_at = utcnow()

    _log(db, user, "Update Current User Profile", "Update Profile", "Edit user profile account")
    db.commit()

    payload = signJWT(form.email)  # the token is keyed by e-mail, which may just have changed
    payload["message"] = "Your profile has been changed"
    return JSONResponse(content=jsonable_encoder(payload), status_code=200)


@view_profile.post("/api/profile/upload")
def view_profile_upload(file_image: UploadFile = File(...), db: Session = Depends(get_db), user: User = Depends(get_current_user)):

    ext = Path(file_image.filename or "").suffix.lstrip(".").lower()
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        return JSONResponse(content="Only jpg, jpeg, png, gif and webp images are allowed.", status_code=400)

    data = file_image.file.read(MAX_IMAGE_BYTES + 1)
    if len(data) > MAX_IMAGE_BYTES:
        return JSONResponse(content="The image may not be larger than 5 MB.", status_code=400)

    file_name = f"{uuid.uuid4()}.{ext}"
    (config.UPLOAD_DIR / file_name).write_bytes(data)

    old_image = user.image
    user.image = f"uploads/{file_name}"
    user.updated_at = utcnow()
    _log(db, user, "Upload Current User Image", "Upload Profile Image", "Upload new user profile image")
    db.commit()

    # Remove the previous file only after the new one is safely stored, and never
    # anything outside the uploads folder.
    if old_image and old_image.startswith("uploads/"):
        (config.UPLOAD_DIR / Path(old_image).name).unlink(missing_ok=True)

    payload = {"image": user.image, "message": "Your profile image has been changed"}
    return JSONResponse(content=jsonable_encoder(payload), status_code=200)


@view_profile.post("/api/profile/password")
def view_profile_password(form: UserPasswordSchema, db: Session = Depends(get_db), user: User = Depends(get_current_user)):

    if form.password != form.password_confirm:
        return JSONResponse(content="Please make sure your passwords match.", status_code=400)

    if not verify_password(form.current_password, user.password):
        return JSONResponse(content="Your password was not updated, since the provided current password does not match.!!", status_code=400)

    if not password_is_strong(form.password):
        return JSONResponse(content=WEAK_PASSWORD_MESSAGE, status_code=400)

    user.password = hash_password(form.password)
    user.updated_at = utcnow()
    _log(db, user, "Update Current User Password", "Change Password", "Change new password account")
    db.commit()

    return JSONResponse(content="Your password has been changed!!", status_code=200)
