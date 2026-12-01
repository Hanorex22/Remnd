"""Authentication endpoints: register, login, token refresh, profile, password security."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    get_current_user,
    hash_password,
    rate_limit_auth,
    verify_password,
)
from app.models.tasks import TaskCategory, TaskList
from app.models.user import User, UserSettings
from app.schemas.auth import (
    PasswordChangeRequest,
    RefreshTokenRequest,
    TokenResponse,
    UserLogin,
    UserOut,
    UserProfileUpdate,
    UserRegister,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])

DEFAULT_CATEGORIES = [
    ("Study", "#6366f1", "book"),
    ("Personal", "#10b981", "user"),
    ("College", "#8b5cf6", "graduation-cap"),
    ("Work", "#0ea5e9", "briefcase"),
    ("Projects", "#f59e0b", "layers"),
    ("Health", "#ef4444", "heart"),
    ("Shopping", "#ec4899", "shopping-cart"),
    ("Finance", "#14b8a6", "wallet"),
    ("Other", "#64748b", "folder"),
]


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED, dependencies=[Depends(rate_limit_auth)])
def register(payload: UserRegister, db: Session = Depends(get_db)):
    email_norm = payload.email.strip().lower()
    if db.query(User).filter(User.email == email_norm).first():
        raise HTTPException(status_code=400, detail="An account with this email already exists.")

    user = User(
        email=email_norm,
        username=payload.username.strip(),
        full_name=payload.full_name.strip() or payload.username.strip(),
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    db.flush()

    db.add(UserSettings(user_id=user.id))
    for name, color, icon in DEFAULT_CATEGORIES:
        db.add(TaskCategory(user_id=user.id, name=name, color=color, icon=icon, is_default=True))
    db.add(TaskList(user_id=user.id, name="Inbox", description="Default quick capture list", color="#6366f1"))
    db.commit()
    db.refresh(user)

    return TokenResponse(
        access_token=create_access_token(user.id),
        refresh_token=create_refresh_token(user.id),
        user=UserOut.model_validate(user),
    )


@router.post("/login", response_model=TokenResponse, dependencies=[Depends(rate_limit_auth)])
def login(payload: UserLogin, db: Session = Depends(get_db)):
    email_norm = payload.email.strip().lower()
    user = db.query(User).filter(User.email == email_norm).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is disabled.")

    return TokenResponse(
        access_token=create_access_token(user.id),
        refresh_token=create_refresh_token(user.id),
        user=UserOut.model_validate(user),
    )


@router.post("/refresh", response_model=TokenResponse)
def refresh(payload: RefreshTokenRequest, db: Session = Depends(get_db)):
    data = decode_token(payload.refresh_token)
    if data.get("type") != "refresh":
        raise HTTPException(status_code=401, detail="Invalid refresh token.")
    user = db.query(User).filter(User.id == data.get("sub"), User.is_active == True).first()  # noqa: E712
    if not user:
        raise HTTPException(status_code=401, detail="User not found.")
    return TokenResponse(
        access_token=create_access_token(user.id),
        refresh_token=create_refresh_token(user.id),
        user=UserOut.model_validate(user),
    )


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)):
    return current_user


@router.patch("/me", response_model=UserOut)
def update_me(
    payload: UserProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.username is not None:
        current_user.username = payload.username.strip()
    if payload.full_name is not None:
        current_user.full_name = payload.full_name.strip()
    if payload.avatar_url is not None:
        current_user.avatar_url = payload.avatar_url
    current_user.sync_version += 1
    db.commit()
    db.refresh(current_user)
    return current_user


@router.post("/change-password")
def change_password(
    payload: PasswordChangeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(payload.current_password, current_user.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect.")
    current_user.password_hash = hash_password(payload.new_password)
    db.commit()
    return {"message": "Password updated successfully."}
