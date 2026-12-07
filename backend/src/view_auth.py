"""
This file is part of the Sandy Andryanto Online Store Website.

@author     Sandy Andryanto <sandy.andryanto.official@gmail.com>
@copyright  2025

For the full copyright and license information,
please view the LICENSE.md file that was distributed
with this source code.
"""

import uuid
from datetime import timedelta

from fastapi import APIRouter, Depends
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from sqlalchemy import and_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import config
from .auth import signJWT
from .database import get_db
from .model import Activity, Authentication, User
from .schema import UserForgotSchema, UserLoginSchema, UserRegisterSchema, UserResetSchema
from .utils import WEAK_PASSWORD_MESSAGE, hash_password, password_is_strong, utcnow, verify_password

view_auth = APIRouter()

TOKEN_TTL = timedelta(minutes=30)


def _token_valid(auth: Authentication | None, now) -> bool:
    return auth is not None and (auth.expired_at is None or auth.expired_at >= now)


@view_auth.post("/api/auth/login")
def view_auth_login(form: UserLoginSchema, db: Session = Depends(get_db)):

    user = db.query(User).filter(User.email == form.email).first()

    # Account was not found
    if user is None:
        return JSONResponse(content="You have entered an invalid credential and password. Please try again.", status_code=401)

    if not verify_password(form.password, user.password):
        return JSONResponse(content="The password your entered is incorrect. Please try again.", status_code=401)

    # The account is activated (status = 1) once the e-mail confirmation succeeded.
    # (The old check required an e-mail-confirm row with status 1, but confirming an
    # e-mail sets that row to status 2 - so every newly registered user was locked out.)
    if user.status != 1:
        return JSONResponse(content="We have sent you an email confirmation. Please confirm your email and then we will active your account.", status_code=401)

    now = utcnow()
    db.add(Activity(
        user_id=user.id,
        subject="Sign In To Application",
        event="Sign In",
        description="Sign in to application",
        created_at=now,
        updated_at=now,
    ))
    db.commit()

    return signJWT(user.email)


@view_auth.post("/api/auth/register")
def view_auth_register(form: UserRegisterSchema, db: Session = Depends(get_db)):

    now = utcnow()

    if db.query(User).filter(User.email == form.email).first() is not None:
        return JSONResponse(content="User with e-mail address `" + form.email + "` already exists. Please try with another one.", status_code=400)

    if form.password != form.password_confirm:
        return JSONResponse(content="Please make sure your passwords match.", status_code=400)

    if not password_is_strong(form.password):
        return JSONResponse(content=WEAK_PASSWORD_MESSAGE, status_code=400)

    names = form.name.split()
    first_name = names[0]
    last_name = " ".join(names[1:]) or None
    token = str(uuid.uuid4())

    new_user = User(
        first_name=first_name,
        last_name=last_name,
        email=form.email,
        password=hash_password(form.password),
        created_at=now,
        updated_at=now,
        status=0,
    )

    db.add(Authentication(
        user=new_user,
        type="email-confirm",
        credential=form.email,
        expired_at=now + TOKEN_TTL,
        status=0,
        token=token,
    ))
    db.add(Activity(
        user=new_user,
        subject="Sign Up To Application",
        event="Sign Up",
        description="Register new user account",
        created_at=now,
        updated_at=now,
    ))

    try:
        db.commit()
    except IntegrityError:  # two simultaneous registrations with the same e-mail
        db.rollback()
        return JSONResponse(content="User with e-mail address `" + form.email + "` already exists. Please try with another one.", status_code=400)

    payload = {"message": "Your account has been created. Please check your email for the confirmation message we just sent you"}
    if config.IS_DEV:
        # There is no mail service wired up yet; outside development the token must
        # only ever travel by e-mail, otherwise confirmation proves nothing.
        payload["token"] = token

    return JSONResponse(content=jsonable_encoder(payload), status_code=200)


@view_auth.get("/api/auth/confirm/{token}")
def view_auth_confirm(token: str, db: Session = Depends(get_db)):

    now = utcnow()
    confirmation = db.query(Authentication).filter(and_(
        Authentication.token == token,
        Authentication.type == "email-confirm",
        Authentication.status == 0,
    )).first()

    if not _token_valid(confirmation, now):
        return JSONResponse(content="This e-mail confirmation token is invalid.", status_code=400)

    user = db.query(User).filter(User.id == confirmation.user_id).first()
    user.status = 1
    user.updated_at = now

    confirmation.status = 2
    confirmation.expired_at = now

    db.add(Activity(
        user_id=user.id,
        subject="Confirmation",
        event="E-mail Confirmation",
        description="Your has been confirmed a registration account.",
        created_at=now,
        updated_at=now,
    ))
    db.commit()

    return JSONResponse(content="Your e-mail is verified. You can now login.", status_code=200)


@view_auth.post("/api/auth/email/forgot")
def view_auth_email_forgot(form: UserForgotSchema, db: Session = Depends(get_db)):

    now = utcnow()
    user = db.query(User).filter(User.email == form.email).first()

    if user is None:
        return JSONResponse(content="We can't find a user with that e-mail address.", status_code=400)

    token = str(uuid.uuid4())

    db.add(Authentication(
        user_id=user.id,
        type="reset-password",
        credential=form.email,
        expired_at=now + TOKEN_TTL,
        status=0,
        token=token,
    ))
    db.add(Activity(
        user_id=user.id,
        subject="Forgot Password",
        event="Forgot Password",
        description="Request a password reset link.",
        created_at=now,
        updated_at=now,
    ))
    db.commit()

    payload = {"message": "An email has been sent to " + user.email + " with further password reset information. Thank you."}
    if config.IS_DEV:
        # Returning the reset token to the caller would let anybody take over any
        # account, so it is only exposed in development (no mail service yet).
        payload["token"] = token

    return JSONResponse(content=jsonable_encoder(payload), status_code=200)


@view_auth.post("/api/auth/email/reset/{token}")
def view_auth_email_reset(token: str, form: UserResetSchema, db: Session = Depends(get_db)):

    now = utcnow()
    reset = db.query(Authentication).filter(and_(
        Authentication.token == token,
        Authentication.type == "reset-password",
        Authentication.credential == form.email,
        Authentication.status == 0,
    )).first()

    if not _token_valid(reset, now):
        return JSONResponse(content="We can't find a user with that e-mail address or password reset token is invalid.", status_code=400)

    if form.password != form.password_confirm:
        return JSONResponse(content="Please make sure your passwords match.", status_code=400)

    if not password_is_strong(form.password):
        return JSONResponse(content=WEAK_PASSWORD_MESSAGE, status_code=400)

    user = db.query(User).filter(User.id == reset.user_id).first()
    # Bug fix: the old code built the update dict with 'password': hash and then
    # 'password': None, so a reset wiped the password; its WHERE clause
    # (`User == password_reset.user`) was not valid SQLAlchemy either.
    user.password = hash_password(form.password)
    user.status = 1
    user.updated_at = now

    reset.status = 2
    reset.expired_at = now

    db.add(Activity(
        user_id=user.id,
        subject="Update Current Password",
        event="Reset Password",
        description="Your has been changed a current password.",
        created_at=now,
        updated_at=now,
    ))
    db.commit()

    return JSONResponse(content="You have successfully updated your password.", status_code=200)
