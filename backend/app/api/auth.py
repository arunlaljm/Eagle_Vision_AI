from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.core.config import get_settings
from app.core.security import (
    create_access_token,
    hash_password,
    verify_password
)
from app.database.database import get_db
from app.models.account import Account
from app.models.user import User
from app.schemas.auth import (
    LoginRequest,
    ProfileUpdateRequest,
    RegistrationResponse,
    RegisterRequest,
    TokenResponse,
    UserResponse
)
from app.services.account_service import (
    generate_account_number,
    generate_upi_id
)


router = APIRouter(prefix="/auth", tags=["authentication"])


@router.post(
    "/register",
    response_model=RegistrationResponse,
    status_code=status.HTTP_201_CREATED
)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    settings = get_settings()
    user = User(
        username=payload.username,
        display_name=payload.display_name or payload.username,
        email=str(payload.email).lower(),
        password_hash=hash_password(payload.password),
        role="CUSTOMER"
    )
    try:
        db.add(user)
        db.flush()
        account = Account(
            user_id=user.id,
            account_number=generate_account_number(db),
            account_type="VIRTUAL",
            upi_id=generate_upi_id(
                db,
                payload.display_name or payload.username
            ),
            balance=Decimal("0.00"),
            daily_transfer_limit=settings.daily_transfer_limit,
            behaviour_profile="REGULAR_CUSTOMER",
            status="ACTIVE",
            balance_is_synthetic=False
        )
        db.add(account)
        db.commit()
        db.refresh(user)
        db.refresh(account)
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Username or email is already registered."
        ) from error
    return RegistrationResponse(user=user, account=account)


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(
        (User.username == payload.username)
        | (User.email == payload.username.lower())
    ).first()
    if user is None or not verify_password(
        payload.password,
        user.password_hash
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password.",
            headers={"WWW-Authenticate": "Bearer"}
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account is inactive."
        )
    token = create_access_token(user.id, user.role)
    return TokenResponse(
        access_token=token,
        expires_in=get_settings().access_token_expire_minutes * 60
    )


@router.get("/me", response_model=UserResponse)
def get_profile(user: User = Depends(get_current_user)):
    return user


@router.patch("/me", response_model=UserResponse)
def update_profile(
    payload: ProfileUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if payload.display_name is not None:
        user.display_name = payload.display_name.strip() or user.username
    if payload.email is not None:
        user.email = str(payload.email).lower()
    try:
        db.commit()
        db.refresh(user)
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email is already registered."
        ) from error
    return user
