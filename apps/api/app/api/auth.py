from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.security import (
    DUMMY_HASH,
    current_user,
    digest,
    hasher,
    new_session,
    password_matches,
    public_user,
    revoke_sessions,
)
from app.core.config import settings
from app.core.limits import limit
from app.db.session import get_db
from app.models.entities import AuthToken, Profile, User
from app.schemas.contracts import Credentials, EmailInput, Registration, ResetInput, TokenInput
from app.services.mail import schedule

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.post("/register", status_code=201)
def register(
    body: Registration,
    request: Request,
    response: Response,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
):
    limit(request, "register", 5)
    user = User(
        name=body.name.strip(),
        email=str(body.email).lower(),
        password_hash=hasher.hash(body.password),
    )
    db.add(user)
    try:
        db.flush()
        db.add(Profile(user_id=user.id, data={"full_name": user.name}))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "An account with this email already exists") from None
    schedule(background, db, user, "verify")  # sent after the response; failures are recorded
    return new_session(db, user, response)


@router.post("/login")
def login(body: Credentials, request: Request, response: Response, db: Session = Depends(get_db)):
    limit(request, "login", 10)
    user = db.scalar(select(User).where(User.email == str(body.email).lower()))
    valid = password_matches(user.password_hash if user else DUMMY_HASH, body.password)
    if not user or not valid:
        raise HTTPException(401, "Email or password is incorrect")
    return new_session(db, user, response)


@router.post("/demo")
def demo_login(request: Request, response: Response, db: Session = Depends(get_db)):
    """Open the synthetic workspace without exposing or requiring its password."""
    if not settings.free_deployment_mode:
        raise HTTPException(404, "Demo login is available on the hosted free application")
    limit(request, "demo-login", 5)
    user = db.scalar(select(User).where(User.email == "alex@scholarai.demo"))
    if not user:
        raise HTTPException(
            503, "The synthetic demo is still being prepared. Please retry shortly."
        )
    return new_session(db, user, response)


@router.get("/me")
def me(request: Request, user=Depends(current_user)):
    return {"user": public_user(user), "csrf_token": request.state.session.csrf_token}


@router.post("/logout")
def logout(
    request: Request, response: Response, user=Depends(current_user), db: Session = Depends(get_db)
):
    db.delete(request.state.session)
    db.commit()
    response.delete_cookie("scholarai_session")
    return {"ok": True}


FORGOT_MESSAGE = (
    "If an account exists for this email, we have sent a password reset link. "
    "It expires in one hour. Check your spam folder if it does not arrive within a few minutes."
)


@router.post("/forgot-password")
def forgot(
    body: EmailInput,
    request: Request,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
):
    # Same answer and timing for unknown addresses: the e-mail is sent after the response.
    limit(request, "password-reset", 3)
    email = str(body.email).lower()
    limit(request, "password-reset-address", 5, user_id=digest(email))
    user = db.scalar(select(User).where(User.email == email))
    if user:
        schedule(background, db, user, "reset")  # at most one e-mail per minute per account
    return {"message": FORGOT_MESSAGE}


@router.post("/resend-verification")
def resend_verification(
    request: Request,
    background: BackgroundTasks,
    user=Depends(current_user),
    db: Session = Depends(get_db),
):
    limit(request, "resend-verification", 3, user_id=user.id)
    if user.email_verified:
        return {"message": "Your email address is already verified."}
    if not schedule(background, db, user, "verify"):
        raise HTTPException(
            429,
            "A verification email was sent less than a minute ago. Please check your inbox.",
            headers={"Retry-After": "60"},
        )
    return {"message": "We have sent a new verification link. It expires in 24 hours."}


def consume_token(db, token, purpose):
    # Atomic DELETE RETURNING ensures a token is single-use even under concurrent requests.
    user_id = db.execute(
        delete(AuthToken)
        .where(
            AuthToken.token_hash == digest(token),
            AuthToken.purpose == purpose,
            AuthToken.expires_at > datetime.now(timezone.utc),
        )
        .returning(AuthToken.user_id)
    ).scalar_one_or_none()
    if not user_id:
        raise HTTPException(400, "This link is invalid or has expired")
    return db.get(User, user_id)


@router.post("/reset-password")
def reset(body: ResetInput, request: Request, db: Session = Depends(get_db)):
    limit(request, "reset", 5)
    user = consume_token(db, body.token, "reset")
    user.password_hash = hasher.hash(body.password)
    user.email_verified = True  # the link proved control of the mailbox
    revoke_sessions(db, user.id)  # every device signs in again
    db.execute(delete(AuthToken).where(AuthToken.user_id == user.id, AuthToken.purpose == "reset"))
    db.commit()
    return {"message": "Password updated. Please sign in."}


@router.post("/verify-email")
def verify(body: TokenInput, request: Request, db: Session = Depends(get_db)):
    limit(request, "verify", 5)
    user = consume_token(db, body.token, "verify")
    user.email_verified = True
    db.commit()
    return {"message": "Email verified"}
