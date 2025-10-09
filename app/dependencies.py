"""
FastAPI dependencies for SnapFlow API service.
"""

from typing import Optional, AsyncGenerator
from fastapi import Depends, HTTPException, status, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import get_current_user, get_current_verified_user
from app.core.security import verify_token
from app.config import settings


async def get_db_from_request(request: Request) -> AsyncSession:
    """
    Get the database session from the request state.
    This relies on TransactionMiddleware to have created the session.
    
    Args:
        request: The FastAPI request object
        
    Returns:
        The database session from the request state
        
    Raises:
        RuntimeError: If the database session is not found in request state
    """
    if not hasattr(request.state, 'db'):
        raise RuntimeError(
            "Database session not found in request state. "
            "Ensure TransactionMiddleware is properly configured."
        )
    return request.state.db


async def get_current_active_user(
    current_user: dict = Depends(get_current_user)
) -> dict:
    """
    Get current active user.
    
    Args:
        current_user: Current user from authentication
        
    Returns:
        Current active user
        
    Raises:
        HTTPException: If user is not active
    """
    if not current_user.get("is_active"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Inactive user"
        )
    return current_user


async def get_current_active_verified_user(
    current_user: dict = Depends(get_current_verified_user)
) -> dict:
    """
    Get current active and verified user.
    
    Args:
        current_user: Current user from authentication
        
    Returns:
        Current active and verified user
        
    Raises:
        HTTPException: If user is not active or verified
    """
    if not current_user.get("is_active"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Inactive user"
        )
    return current_user


def get_optional_current_user(
    authorization: Optional[str] = None
) -> Optional[dict]:
    """
    Get current user if authenticated, None otherwise.
    
    Args:
        authorization: Authorization header value
        
    Returns:
        Current user if authenticated, None otherwise
    """
    if not authorization:
        return None
    
    try:
        # Extract token from "Bearer <token>"
        scheme, token = authorization.split()
        if scheme.lower() != "bearer":
            return None
        
        # Verify token
        payload = verify_token(token, "access")
        if payload is None:
            return None
        
        return {
            "id": payload.get("sub"),
            "email": payload.get("email"),
            "is_active": True,
            "is_verified": True
        }
    except Exception:
        return None


def require_permissions(*permissions: str):
    """
    Dependency decorator to require specific permissions.
    
    Args:
        permissions: Required permissions
        
    Returns:
        Dependency function
    """
    async def permission_checker(
        current_user: dict = Depends(get_current_active_user)
    ) -> dict:
        user_permissions = current_user.get("permissions", [])
        
        for permission in permissions:
            if permission not in user_permissions:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Permission denied: {permission} required"
                )
        
        return current_user
    
    return permission_checker


def require_admin():
    """
    Dependency to require admin privileges.
    
    Returns:
        Dependency function
    """
    return require_permissions("admin")


def check_rate_limit(
    key: str,
    limit: int,
    window: int = 60
):
    """
    Dependency to check rate limits.
    
    Args:
        key: Rate limit key
        limit: Maximum requests allowed
        window: Time window in seconds
        
    Returns:
        Dependency function
    """
    async def rate_limit_checker() -> None:
        from app.core.security import rate_limiter
        
        if not rate_limiter.is_allowed(key, limit, window):
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded"
            )
    
    return rate_limit_checker


def check_api_key(
    api_key: str
) -> dict:
    """
    Validate API key and return user information.
    
    Args:
        api_key: API key to validate
        
    Returns:
        User information
        
    Raises:
        HTTPException: If API key is invalid
    """
    # This is a placeholder implementation
    # In a real application, you would validate the API key against your database
    
    if not api_key.startswith("sk-"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API key format"
        )
    
    # For now, return a dummy user
    # In production, this would look up the API key in the database
    return {
        "id": "api-key-user",
        "email": "api-user@example.com",
        "is_active": True,
        "is_verified": True,
        "api_key": api_key
    }


def get_pagination_params(
    page: int = 1,
    size: int = 20,
    max_size: int = 100
) -> dict:
    """
    Get pagination parameters.
    
    Args:
        page: Page number (1-based)
        size: Page size
        max_size: Maximum allowed page size
        
    Returns:
        Pagination parameters
        
    Raises:
        HTTPException: If parameters are invalid
    """
    if page < 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Page number must be >= 1"
        )
    
    if size < 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Page size must be >= 1"
        )
    
    if size > max_size:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Page size must be <= {max_size}"
        )
    
    offset = (page - 1) * size
    
    return {
        "page": page,
        "size": size,
        "offset": offset,
        "limit": size
    }


def get_search_params(
    search: Optional[str] = None,
    sort_by: Optional[str] = None,
    sort_order: str = "asc"
) -> dict:
    """
    Get search and sorting parameters.
    
    Args:
        search: Search query
        sort_by: Field to sort by
        sort_order: Sort order (asc or desc)
        
    Returns:
        Search and sorting parameters
        
    Raises:
        HTTPException: If parameters are invalid
    """
    if sort_order not in ["asc", "desc"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Sort order must be 'asc' or 'desc'"
        )
    
    return {
        "search": search,
        "sort_by": sort_by,
        "sort_order": sort_order
    }


def validate_content_type(
    allowed_types: list
):
    """
    Dependency to validate content type.
    
    Args:
        allowed_types: Allowed content types
        
    Returns:
        Dependency function
    """
    async def content_type_validator(
        content_type: str = None
    ) -> str:
        if content_type not in allowed_types:
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail=f"Content type must be one of: {', '.join(allowed_types)}"
            )
        return content_type
    
    return content_type_validator


def get_client_info(
    request
) -> dict:
    """
    Extract client information from request.
    
    Args:
        request: FastAPI request object
        
    Returns:
        Client information
    """
    return {
        "ip": request.client.host,
        "user_agent": request.headers.get("user-agent"),
        "referer": request.headers.get("referer"),
        "request_id": getattr(request.state, "request_id", None)
    }


def verify_webhook_signature(
    payload: bytes,
    signature: str,
    secret: str
) -> bool:
    """
    Verify webhook signature.
    
    Args:
        payload: Request payload
        signature: Signature from request headers
        secret: Webhook secret
        
    Returns:
        True if signature is valid
        
    Raises:
        HTTPException: If signature is invalid
    """
    import hmac
    import hashlib
    
    expected_signature = hmac.new(
        secret.encode(),
        payload,
        hashlib.sha256
    ).hexdigest()
    
    if not hmac.compare_digest(signature, expected_signature):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid webhook signature"
        )
    
    return True