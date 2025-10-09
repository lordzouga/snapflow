"""
Authentication API endpoints.
"""

from fastapi import APIRouter, Depends, HTTPException, status, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_db_from_request
from app.services.auth_service import AuthService
from app.schemas.auth import (
    UserRegister,
    UserLogin,
    UserResponse,
    TokenResponse,
    RefreshTokenRequest,
    PasswordResetRequest,
    PasswordResetConfirm,
    EmailVerificationRequest,
    ChangePasswordRequest
)
from app.dependencies import get_client_info, check_rate_limit, get_current_user
from app.core.exceptions import (
    AuthenticationError,
    ValidationError,
    NotFoundError,
    ConflictError
)
from app.core.logging import get_logger

logger = get_logger(__name__)
router = APIRouter()


@router.post("/register", response_model=dict, status_code=status.HTTP_201_CREATED)
async def register(
    user_data: UserRegister,
    request: Request,
    db: AsyncSession = Depends(get_db_from_request),
    _: None = Depends(check_rate_limit("register", 5, 300))  # 5 registrations per 5 minutes
):
    """
    Register a new user.
    
    - **email**: User email address
    - **username**: Unique username
    - **password**: Strong password (min 8 chars, uppercase, lowercase, digit, special char)
    - **full_name**: Optional full name
    
    Returns user data and authentication tokens.
    """
    try:
        client_info = get_client_info(request)
        auth_service = AuthService(db)
        
        result = await auth_service.register_user(
            user_data=user_data,
            client_ip=client_info.get("ip")
        )
        
        logger.info(
            f"User registered successfully",
            extra={
                "user_id": result["user"]["id"],
                "email": result["user"]["email"],
                "client_ip": client_info.get("ip"),
                "request_id": client_info.get("request_id")
            }
        )
        
        return result
        
    except ConflictError as e:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(e)
        )
    except ValidationError as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(e)
        )
    except Exception as e:
        logger.error(
            f"Registration failed: {str(e)}",
            extra={
                "email": user_data.email,
                "request_id": getattr(request.state, "request_id", None)
            }
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Registration failed"
        )


@router.post("/login", response_model=dict)
async def login(
    login_data: UserLogin,
    request: Request,
    db: AsyncSession = Depends(get_db_from_request),
    _: None = Depends(check_rate_limit("login", 10, 60))  # 10 login attempts per minute
):
    """
    Authenticate user and return tokens.
    
    - **email**: User email address
    - **password**: User password
    
    Returns user data and authentication tokens.
    """
    try:
        client_info = get_client_info(request)
        auth_service = AuthService(db)
        
        result = await auth_service.login_user(
            login_data=login_data,
            client_ip=client_info.get("ip"),
            user_agent=client_info.get("user_agent")
        )
        
        logger.info(
            f"User logged in successfully",
            extra={
                "user_id": result["user"]["id"],
                "email": result["user"]["email"],
                "client_ip": client_info.get("ip"),
                "request_id": client_info.get("request_id")
            }
        )
        
        return result
        
    except AuthenticationError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(e)
        )
    except Exception as e:
        logger.error(
            f"Login failed: {str(e)}",
            extra={
                "email": login_data.email,
                "request_id": getattr(request.state, "request_id", None)
            }
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Login failed"
        )


@router.post("/refresh", response_model=TokenResponse)
async def refresh_token(
    token_data: RefreshTokenRequest,
    request: Request,
    db: AsyncSession = Depends(get_db_from_request)
):
    """
    Refresh access token using refresh token.
    
    - **refresh_token**: Valid refresh token
    
    Returns new access token.
    """
    try:
        client_info = get_client_info(request)
        auth_service = AuthService(db)
        
        result = await auth_service.refresh_token(
            refresh_token=token_data.refresh_token,
            client_ip=client_info.get("ip")
        )
        
        return result
        
    except AuthenticationError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(e)
        )
    except Exception as e:
        logger.error(
            f"Token refresh failed: {str(e)}",
            extra={
                "request_id": getattr(request.state, "request_id", None)
            }
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Token refresh failed"
        )


@router.post("/verify-email", response_model=dict)
async def verify_email(
    verification_data: EmailVerificationRequest,
    request: Request,
    db: AsyncSession = Depends(get_db_from_request)
):
    """
    Verify user email address.
    
    - **token**: Email verification token
    
    Returns verification status.
    """
    try:
        client_info = get_client_info(request)
        auth_service = AuthService(db)
        
        result = await auth_service.verify_email(
            token=verification_data.token,
            client_ip=client_info.get("ip")
        )
        
        logger.info(
            f"Email verified successfully",
            extra={
                "client_ip": client_info.get("ip"),
                "request_id": client_info.get("request_id")
            }
        )
        
        return result
        
    except ValidationError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except NotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )
    except Exception as e:
        logger.error(
            f"Email verification failed: {str(e)}",
            extra={
                "request_id": getattr(request.state, "request_id", None)
            }
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Email verification failed"
        )


@router.post("/password-reset", response_model=dict)
async def request_password_reset(
    reset_data: PasswordResetRequest,
    request: Request,
    db: AsyncSession = Depends(get_db_from_request),
    _: None = Depends(check_rate_limit("password_reset", 3, 300))  # 3 requests per 5 minutes
):
    """
    Request password reset.
    
    - **email**: User email address
    
    Returns password reset status.
    """
    try:
        client_info = get_client_info(request)
        auth_service = AuthService(db)
        
        result = await auth_service.request_password_reset(
            email=reset_data.email,
            client_ip=client_info.get("ip")
        )
        
        logger.info(
            f"Password reset requested",
            extra={
                "email": reset_data.email,
                "client_ip": client_info.get("ip"),
                "request_id": client_info.get("request_id")
            }
        )
        
        return result
        
    except Exception as e:
        logger.error(
            f"Password reset request failed: {str(e)}",
            extra={
                "email": reset_data.email,
                "request_id": getattr(request.state, "request_id", None)
            }
        )
        # Don't expose errors to prevent user enumeration
        return {"message": "Password reset email sent"}


@router.post("/password-reset/confirm", response_model=dict)
async def reset_password(
    reset_data: PasswordResetConfirm,
    request: Request,
    db: AsyncSession = Depends(get_db_from_request)
):
    """
    Reset user password.
    
    - **token**: Password reset token
    - **new_password**: New password
    
    Returns password reset status.
    """
    try:
        client_info = get_client_info(request)
        auth_service = AuthService(db)
        
        result = await auth_service.reset_password(
            token=reset_data.token,
            new_password=reset_data.new_password,
            client_ip=client_info.get("ip")
        )
        
        logger.info(
            f"Password reset successfully",
            extra={
                "client_ip": client_info.get("ip"),
                "request_id": client_info.get("request_id")
            }
        )
        
        return result
        
    except ValidationError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except NotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )
    except Exception as e:
        logger.error(
            f"Password reset failed: {str(e)}",
            extra={
                "request_id": getattr(request.state, "request_id", None)
            }
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Password reset failed"
        )


@router.post("/logout", response_model=dict)
async def logout(
    request: Request,
    db: AsyncSession = Depends(get_db_from_request),
    current_user: dict = Depends(get_current_user)
):
    """
    Logout user by invalidating all sessions.
    
    Returns logout status.
    """
    try:
        client_info = get_client_info(request)
        auth_service = AuthService(db)
        
        result = await auth_service.logout_user_all_sessions(
            user_id=current_user["id"],
            client_ip=client_info.get("ip")
        )
        
        logger.info(
            f"User logged out successfully",
            extra={
                "user_id": current_user["id"],
                "client_ip": client_info.get("ip"),
                "request_id": client_info.get("request_id")
            }
        )
        
        return result
        
    except Exception as e:
        logger.error(
            f"Logout failed: {str(e)}",
            extra={
                "user_id": current_user["id"],
                "request_id": getattr(request.state, "request_id", None)
            }
        )
        # Don't fail logout on errors
        return {"message": "Logged out successfully"}


@router.post("/logout/session", response_model=dict)
async def logout_session(
    token_data: RefreshTokenRequest,
    request: Request,
    db: AsyncSession = Depends(get_db_from_request),
    current_user: dict = Depends(get_current_user)
):
    """
    Logout user by invalidating a specific session.
    
    - **refresh_token**: Refresh token of the specific session to invalidate
    
    Returns logout status.
    """
    try:
        client_info = get_client_info(request)
        auth_service = AuthService(db)
        
        result = await auth_service.logout_user(
            refresh_token=token_data.refresh_token,
            client_ip=client_info.get("ip")
        )
        
        logger.info(
            f"User session logged out successfully",
            extra={
                "user_id": current_user["id"],
                "client_ip": client_info.get("ip"),
                "request_id": client_info.get("request_id")
            }
        )
        
        return result
        
    except Exception as e:
        logger.error(
            f"Session logout failed: {str(e)}",
            extra={
                "user_id": current_user["id"],
                "request_id": getattr(request.state, "request_id", None)
            }
        )
        # Don't fail logout on errors
        return {"message": "Logged out successfully"}


@router.post("/change-password", response_model=dict)
async def change_password(
    password_data: ChangePasswordRequest,
    request: Request,
    db: AsyncSession = Depends(get_db_from_request),
    current_user: dict = Depends(get_current_user)  # This would be imported from auth
):
    """
    Change user password.
    
    - **current_password**: Current password
    - **new_password**: New password
    
    Returns password change status.
    """
    try:
        client_info = get_client_info(request)
        auth_service = AuthService(db)
        
        result = await auth_service.change_password(
            user_id=current_user["id"],
            current_password=password_data.current_password,
            new_password=password_data.new_password,
            client_ip=client_info.get("ip")
        )
        
        logger.info(
            f"Password changed successfully",
            extra={
                "user_id": current_user["id"],
                "client_ip": client_info.get("ip"),
                "request_id": client_info.get("request_id")
            }
        )
        
        return result
        
    except AuthenticationError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(e)
        )
    except ValidationError as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(e)
        )
    except Exception as e:
        logger.error(
            f"Password change failed: {str(e)}",
            extra={
                "user_id": current_user["id"],
                "request_id": getattr(request.state, "request_id", None)
            }
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Password change failed"
        )


@router.get("/me", response_model=UserResponse)
async def get_current_user_info(
    current_user: dict = Depends(get_current_user)  # This would be imported from auth
):
    """
    Get current user information.
    
    Returns current user data.
    """
    return current_user