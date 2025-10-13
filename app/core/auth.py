"""
Authentication and authorization utilities.
"""

from typing import Optional, Dict, Any
from datetime import datetime, timedelta, timezone
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
import logging

from app.database import get_async_db
from app.core.security import verify_token, create_access_token, create_refresh_token
from app.config import settings

logger = logging.getLogger(__name__)

# HTTP Bearer token scheme
security = HTTPBearer()


class AuthenticationError(Exception):
    """Custom authentication error."""
    pass


class AuthorizationError(Exception):
    """Custom authorization error."""
    pass


async def get_current_user_id(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_async_db)
) -> str:
    """
    Get the current user ID from JWT token.
    
    Args:
        credentials: HTTP Bearer credentials
        db: Database session
        
    Returns:
        The user ID
        
    Raises:
        HTTPException: If authentication fails
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    
    try:
        # Verify the access token
        payload = verify_token(credentials.credentials, "access")
        if payload is None:
            raise credentials_exception
        
        user_id: str = payload.get("sub")
        if user_id is None:
            raise credentials_exception
        
        return user_id
    except Exception as e:
        logger.warning(f"Authentication failed: {e}")
        raise credentials_exception


async def get_current_user(
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_async_db)
) -> Dict[str, Any]:
    """
    Get the current user from database.
    
    Args:
        user_id: The user ID
        db: Database session
        
    Returns:
        The user data
        
    Raises:
        HTTPException: If user not found
    """
    from app.models.user import User
    from sqlalchemy import select
    
    # Query the database for the user
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found"
        )
    
    return {
        "id": str(user.id),
        "email": user.email,
        "username": user.username,
        "full_name": user.full_name,
        "is_active": user.is_active,
        "is_verified": user.is_verified,
        "created_at": user.created_at.isoformat(),
        "last_login": user.last_login.isoformat() if user.last_login else None
    }


async def get_current_active_user(
    current_user: Dict[str, Any] = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get the current active user.
    
    Args:
        current_user: The current user
        
    Returns:
        The user if active
        
    Raises:
        HTTPException: If user is not active
    """
    if not current_user.get("is_active"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Inactive user"
        )
    return current_user


async def get_current_verified_user(
    current_user: Dict[str, Any] = Depends(get_current_active_user)
) -> Dict[str, Any]:
    """
    Get the current verified user.
    
    Args:
        current_user: The current user
        
    Returns:
        The user if verified
        
    Raises:
        HTTPException: If user is not verified and verification is enforced
    """
    # Only check email verification if it's enforced
    if settings.enforce_email_verification and not current_user.get("is_verified"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email not verified"
        )
    return current_user


def create_user_tokens(user_id: str, user_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Create access and refresh tokens for a user.
    
    Args:
        user_id: The user ID
        user_data: Additional user data
        
    Returns:
        Dictionary containing access and refresh tokens
    """
    access_token_expires = timedelta(minutes=settings.access_token_expire_minutes)
    
    access_token = create_access_token(
        data={"sub": user_id, **user_data},
        expires_delta=access_token_expires
    )
    
    refresh_token = create_refresh_token(
        data={"sub": user_id}
    )
    
    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer",
        "expires_in": settings.access_token_expire_minutes * 60
    }


class PermissionChecker:
    """Check user permissions for specific actions."""
    
    def __init__(self, required_permissions: list):
        self.required_permissions = required_permissions
    
    def __call__(self, current_user: Dict[str, Any] = Depends(get_current_user)):
        """
        Check if user has required permissions.
        
        Args:
            current_user: The current user
            
        Returns:
            The user if has permissions
            
        Raises:
            HTTPException: If user lacks permissions
        """
        user_permissions = current_user.get("permissions", [])
        
        for permission in self.required_permissions:
            if permission not in user_permissions:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Permission denied: {permission} required"
                )
        
        return current_user


class ResourceOwnerChecker:
    """Check if user owns a specific resource."""
    
    def __init__(self, resource_type: str):
        self.resource_type = resource_type
    
    async def __call__(
        self,
        resource_id: str,
        current_user: Dict[str, Any] = Depends(get_current_user),
        db: AsyncSession = Depends(get_async_db)
    ):
        """
        Check if user owns the resource.
        
        Args:
            resource_id: The resource ID
            current_user: The current user
            db: Database session
            
        Returns:
            True if user owns resource
            
        Raises:
            HTTPException: If user doesn't own resource
        """
        # This will be implemented when we create the resource models
        # For now, assume the user owns the resource
        return True


def require_permissions(*permissions):
    """
    Decorator to require specific permissions.
    
    Args:
        permissions: Required permissions
        
    Returns:
        Permission checker dependency
    """
    return PermissionChecker(list(permissions))


def require_resource_owner(resource_type: str):
    """
    Decorator to require resource ownership.
    
    Args:
        resource_type: The type of resource
        
    Returns:
        Resource owner checker dependency
    """
    return ResourceOwnerChecker(resource_type)


class TokenManager:
    """Manage JWT tokens."""
    
    @staticmethod
    def create_tokens_for_user(user_id: str, user_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Create tokens for a user.
        
        Args:
            user_id: The user ID
            user_data: User data
            
        Returns:
            Token dictionary
        """
        return create_user_tokens(user_id, user_data)
    
    @staticmethod
    def refresh_access_token(refresh_token: str) -> Optional[str]:
        """
        Refresh an access token using a refresh token.
        
        Args:
            refresh_token: The refresh token
            
        Returns:
            New access token if valid, None otherwise
        """
        try:
            payload = verify_token(refresh_token, "refresh")
            if payload is None:
                return None
            
            user_id = payload.get("sub")
            if user_id is None:
                return None
            
            # Create new access token
            access_token = create_access_token(
                data={"sub": user_id}
            )
            
            return access_token
        except Exception as e:
            logger.error(f"Token refresh failed: {e}")
            return None


class SessionManager:
    """Manage user sessions."""
    
    def __init__(self):
        self.sessions = {}
    
    def create_session(self, user_id: str, session_data: Dict[str, Any]) -> str:
        """
        Create a new session.
        
        Args:
            user_id: The user ID
            session_data: Session data
            
        Returns:
            Session token
        """
        from app.core.security import generate_session_token
        
        session_token = generate_session_token()
        self.sessions[session_token] = {
            "user_id": user_id,
            "data": session_data,
            "created_at": datetime.now(timezone.utc),
            "last_accessed": datetime.now(timezone.utc)
        }
        
        return session_token
    
    def get_session(self, session_token: str) -> Optional[Dict[str, Any]]:
        """
        Get session data.
        
        Args:
            session_token: The session token
            
        Returns:
            Session data if valid, None otherwise
        """
        session = self.sessions.get(session_token)
        if session is None:
            return None
        
        # Update last accessed time
        session["last_accessed"] = datetime.now(timezone.utc)
        
        return session
    
    def delete_session(self, session_token: str) -> bool:
        """
        Delete a session.
        
        Args:
            session_token: The session token
            
        Returns:
            True if session was deleted, False otherwise
        """
        if session_token in self.sessions:
            del self.sessions[session_token]
            return True
        return False
    
    def cleanup_expired_sessions(self, max_age_hours: int = 24):
        """
        Clean up expired sessions.
        
        Args:
            max_age_hours: Maximum session age in hours
        """
        cutoff_time = datetime.now(timezone.utc) - timedelta(hours=max_age_hours)
        
        expired_sessions = [
            token for token, session in self.sessions.items()
            if session["created_at"] < cutoff_time
        ]
        
        for token in expired_sessions:
            del self.sessions[token]
        
        logger.info(f"Cleaned up {len(expired_sessions)} expired sessions")


# Global session manager
session_manager = SessionManager()


# Authentication dependencies
def get_optional_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: AsyncSession = Depends(get_async_db)
) -> Optional[Dict[str, Any]]:
    """
    Get current user if authenticated, None otherwise.
    
    Args:
        credentials: HTTP Bearer credentials (optional)
        db: Database session
        
    Returns:
        User data if authenticated, None otherwise
    """
    if credentials is None:
        return None
    
    try:
        return get_current_user(credentials, db)
    except HTTPException:
        return None