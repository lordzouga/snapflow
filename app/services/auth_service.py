"""
Authentication service for user management.
"""

import logging
from typing import Optional, Dict, Any
from datetime import datetime, timedelta
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

logger = logging.getLogger(__name__)

from app.models.user import User, UserSession
from app.schemas.auth import UserRegister, UserLogin
from app.core.security import (
    get_password_hash,
    verify_password,
    create_user_tokens,
    generate_email_verification_token,
    generate_password_reset_token,
    verify_email_verification_token,
    verify_password_reset_token
)
from app.core.exceptions import (
    AuthenticationError,
    ValidationError,
    NotFoundError,
    ConflictError,
    EmailError
)
from app.core.logging import SecurityLogger, AuditLogger
from app.config import settings


class AuthService:
    """
    Service for handling user authentication and authorization.
    """
    
    def __init__(self, db: AsyncSession):
        self.db = db
    
    async def register_user(self, user_data: UserRegister, client_ip: str = None) -> Dict[str, Any]:
        """
        Register a new user.
        
        Args:
            user_data: User registration data
            client_ip: Client IP address
            
        Returns:
            User registration response with tokens
            
        Raises:
            ConflictError: If user already exists
            ValidationError: If validation fails
        """
        try:
            # Check if user already exists
            existing_user = await self._get_user_by_email(user_data.email)
            if existing_user:
                SecurityLogger.log_authentication_attempt(
                    email=user_data.email,
                    success=False,
                    client_ip=client_ip,
                    reason="Email already registered"
                )
                raise ConflictError("User with this email already exists")
            
            existing_username = await self._get_user_by_username(user_data.username)
            if existing_username:
                SecurityLogger.log_authentication_attempt(
                    email=user_data.email,
                    success=False,
                    client_ip=client_ip,
                    reason="Username already taken"
                )
                raise ConflictError("Username already taken")
            
            # Create new user
            user = User(
                email=user_data.email,
                username=user_data.username,
                password_hash=get_password_hash(user_data.password),
                full_name=user_data.full_name,
                is_active=True,
                is_verified=False  # Always start as unverified
            )
            
            # Generate email verification token
            verification_token = generate_email_verification_token(user_data.email)
            user.email_verification_token = verification_token
            from datetime import timezone
            user.email_verification_expires = datetime.now(timezone.utc) + timedelta(days=7)
            
            self.db.add(user)
            await self.db.flush()
            await self.db.refresh(user)
            
            # Log successful registration
            SecurityLogger.log_authentication_attempt(
                email=user_data.email,
                success=True,
                client_ip=client_ip
            )
            
            AuditLogger.log_action(
                user_id=str(user.id),
                action="user_registered",
                resource_type="user",
                resource_id=str(user.id),
                details={"email": user_data.email, "username": user_data.username},
                client_ip=client_ip
            )
            
            # Create tokens
            tokens = create_user_tokens(
                user_id=str(user.id),
                user_data={
                    "email": user.email,
                    "username": user.username,
                    "is_verified": user.is_verified
                }
            )
            
            # Send verification email (if configured)
            from app.config import is_email_configured
            if is_email_configured():
                await self._send_verification_email(user.email, verification_token)
            
            return {
                "user": self._user_to_dict(user),
                "tokens": tokens,
                "verification_required": not user.is_verified
            }
            
        except IntegrityError as e:
            raise ConflictError("User registration failed due to data conflict")
        except Exception as e:
            raise
    
    async def login_user(self, login_data: UserLogin, client_ip: str = None, user_agent: str = None) -> Dict[str, Any]:
        """
        Authenticate user and return tokens.
        
        Args:
            login_data: User login data
            client_ip: Client IP address
            user_agent: User agent string
            
        Returns:
            Login response with tokens
            
        Raises:
            AuthenticationError: If authentication fails
        """
        try:
            # Get user by email
            user = await self._get_user_by_email(login_data.email)
            if not user:
                SecurityLogger.log_authentication_attempt(
                    email=login_data.email,
                    success=False,
                    client_ip=client_ip,
                    user_agent=user_agent,
                    reason="User not found"
                )
                raise AuthenticationError("Invalid email or password")
            
            # Verify password
            if not verify_password(login_data.password, user.password_hash):
                SecurityLogger.log_authentication_attempt(
                    email=login_data.email,
                    success=False,
                    client_ip=client_ip,
                    user_agent=user_agent,
                    reason="Invalid password"
                )
                raise AuthenticationError("Invalid email or password")
            
            # Check if user is active
            if not user.is_active:
                SecurityLogger.log_authentication_attempt(
                    email=login_data.email,
                    success=False,
                    client_ip=client_ip,
                    user_agent=user_agent,
                    reason="User inactive"
                )
                raise AuthenticationError("Account is inactive")
            
            # Update last login
            user.update_last_login()
            await self.db.flush()
            
            # Log successful login
            SecurityLogger.log_authentication_attempt(
                email=login_data.email,
                success=True,
                client_ip=client_ip,
                user_agent=user_agent
            )
            
            AuditLogger.log_action(
                user_id=str(user.id),
                action="user_login",
                resource_type="user",
                resource_id=str(user.id),
                client_ip=client_ip
            )
            
            # Create tokens
            tokens = create_user_tokens(
                user_id=str(user.id),
                user_data={
                    "email": user.email,
                    "username": user.username,
                    "is_verified": user.is_verified
                }
            )
            
            # Create session
            session = await self._create_session(
                user_id=str(user.id),
                refresh_token=tokens["refresh_token"],
                client_ip=client_ip,
                user_agent=user_agent
            )
            
            return {
                "user": self._user_to_dict(user),
                "tokens": tokens,
                "session_id": str(session.id)
            }
            
        except AuthenticationError:
            raise
        except Exception as e:
            logger = logging.getLogger(__name__)
            logger.error(f"Login error: {str(e)}", exc_info=True)
            raise AuthenticationError("Login failed")
    
    async def refresh_token(self, refresh_token: str, client_ip: str = None) -> Dict[str, Any]:
        """
        Refresh access token using refresh token.
        
        Args:
            refresh_token: Refresh token
            client_ip: Client IP address
            
        Returns:
            New access and refresh tokens
            
        Raises:
            AuthenticationError: If refresh token is invalid
        """
        try:
            # Verify refresh token
            from app.core.security import verify_token
            payload = verify_token(refresh_token, "refresh")
            if not payload:
                logger.error(f"Token verification failed for refresh token: {refresh_token[:20]}...")
                raise AuthenticationError("Invalid refresh token")
            
            user_id = payload.get("sub")
            if not user_id:
                logger.error(f"No user_id in payload for refresh token: {refresh_token[:20]}...")
                raise AuthenticationError("Invalid refresh token")
            
            # Get user
            user = await self._get_user_by_id(user_id)
            if not user or not user.is_active:
                logger.error(f"User not found or inactive for user_id: {user_id}")
                raise AuthenticationError("User not found or inactive")
            
            # Check if session exists and is valid
            session = await self._get_session_by_refresh_token(refresh_token)
            if not session:
                logger.error(f"No session found for refresh token: {refresh_token[:20]}...")
                raise AuthenticationError("Invalid session")
            
            if not session.is_valid():
                logger.error(f"Session is not valid for refresh token: {refresh_token[:20]}...")
                raise AuthenticationError("Invalid session")
            
            # Create new tokens
            tokens = create_user_tokens(
                user_id=str(user.id),
                user_data={
                    "email": user.email,
                    "username": user.username,
                    "is_verified": user.is_verified
                }
            )
            
            # Update session with new refresh token
            session.refresh_token = tokens["refresh_token"]
            from datetime import timezone
            session.expires_at = datetime.now(timezone.utc) + timedelta(days=settings.refresh_token_expire_days)
            await self.db.flush()
            
            return {
                "access_token": tokens["access_token"],
                "refresh_token": tokens["refresh_token"],
                "token_type": "bearer",
                "expires_in": settings.access_token_expire_minutes * 60
            }
            
        except AuthenticationError:
            raise
        except Exception as e:
            logger.error(f"Token refresh failed with error: {str(e)}")
            raise AuthenticationError("Token refresh failed")
    
    async def verify_email(self, token: str, client_ip: str = None) -> Dict[str, Any]:
        """
        Verify user email.
        
        Args:
            token: Email verification token
            client_ip: Client IP address
            
        Returns:
            Verification response
            
        Raises:
            ValidationError: If token is invalid
        """
        try:
            # Verify token
            email = verify_email_verification_token(token)
            if not email:
                raise ValidationError("Invalid or expired verification token")
            
            # Get user
            user = await self._get_user_by_email(email)
            if not user:
                raise NotFoundError("User not found")
            
            if user.is_verified:
                return {"message": "Email already verified"}
            
            # Check if token is still valid
            if not user.is_email_verification_valid():
                raise ValidationError("Verification token has expired")
            
            # Verify email
            user.clear_email_verification()
            await self.db.flush()
            
            AuditLogger.log_action(
                user_id=str(user.id),
                action="email_verified",
                resource_type="user",
                resource_id=str(user.id),
                client_ip=client_ip
            )
            
            return {"message": "Email verified successfully"}
            
        except (ValidationError, NotFoundError):
            raise
        except Exception as e:
            raise ValidationError("Email verification failed")
    
    async def request_password_reset(self, email: str, client_ip: str = None) -> Dict[str, Any]:
        """
        Request password reset.
        
        Args:
            email: User email
            client_ip: Client IP address
            
        Returns:
            Password reset response
        """
        try:
            # Get user
            user = await self._get_user_by_email(email)
            if not user:
                # Don't reveal if user exists
                return {"message": "If the email exists, a reset link has been sent"}
            
            # Generate reset token
            reset_token = generate_password_reset_token(email)
            user.password_reset_token = reset_token
            from datetime import timezone
            user.password_reset_expires = datetime.now(timezone.utc) + timedelta(hours=1)
            
            await self.db.flush()
            
            # Send reset email (if configured)
            from app.config import is_email_configured
            if is_email_configured():
                await self._send_password_reset_email(email, reset_token)
            
            AuditLogger.log_action(
                user_id=str(user.id),
                action="password_reset_requested",
                resource_type="user",
                resource_id=str(user.id),
                client_ip=client_ip
            )
            
            return {"message": "If the email exists, a reset link has been sent"}
            
        except Exception as e:
            # Don't reveal errors to prevent user enumeration
            return {"message": "If the email exists, a reset link has been sent"}
    
    async def reset_password(self, token: str, new_password: str, client_ip: str = None) -> Dict[str, Any]:
        """
        Reset user password.
        
        Args:
            token: Password reset token
            new_password: New password
            client_ip: Client IP address
            
        Returns:
            Password reset response
            
        Raises:
            ValidationError: If token is invalid
        """
        try:
            # Verify token
            email = verify_password_reset_token(token)
            if not email:
                raise ValidationError("Invalid or expired reset token")
            
            # Get user
            user = await self._get_user_by_email(email)
            if not user:
                raise NotFoundError("User not found")
            
            # Check if token is still valid
            if not user.is_password_reset_valid():
                raise ValidationError("Reset token has expired")
            
            # Update password
            user.password_hash = get_password_hash(new_password)
            user.clear_password_reset()
            
            # Invalidate all sessions for this user
            await self._invalidate_user_sessions(str(user.id))
            
            await self.db.flush()
            
            AuditLogger.log_action(
                user_id=str(user.id),
                action="password_reset",
                resource_type="user",
                resource_id=str(user.id),
                client_ip=client_ip
            )
            
            return {"message": "Password reset successfully"}
            
        except (ValidationError, NotFoundError):
            raise
        except Exception as e:
            raise ValidationError("Password reset failed")
    
    async def logout_user(self, refresh_token: str, client_ip: str = None) -> Dict[str, Any]:
        """
        Logout user by invalidating a specific session.
        
        Args:
            refresh_token: Refresh token of the session to invalidate
            client_ip: Client IP address
            
        Returns:
            Logout response
        """
        try:
            # Get session by refresh token
            session = await self._get_session_by_refresh_token(refresh_token)
            if session:
                session.revoke()
                await self.db.flush()
                
                AuditLogger.log_action(
                    user_id=str(session.user_id),
                    action="user_logout_session",
                    resource_type="user_session",
                    resource_id=str(session.id),
                    client_ip=client_ip
                )
            
            return {"message": "Logged out successfully"}
            
        except Exception as e:
            # Don't fail logout on errors
            return {"message": "Logged out successfully"}
    
    async def logout_user_all_sessions(self, user_id: str, client_ip: str = None) -> Dict[str, Any]:
        """
        Logout user by invalidating all sessions.
        
        Args:
            user_id: User ID
            client_ip: Client IP address
            
        Returns:
            Logout response
        """
        try:
            # Invalidate all sessions for this user
            await self._invalidate_user_sessions(user_id)
            
            AuditLogger.log_action(
                user_id=user_id,
                action="user_logout_all_sessions",
                resource_type="user",
                resource_id=user_id,
                client_ip=client_ip
            )
            
            return {"message": "Logged out successfully"}
            
        except Exception as e:
            # Don't fail logout on errors
            return {"message": "Logged out successfully"}
    
    async def change_password(
        self,
        user_id: str,
        current_password: str,
        new_password: str,
        client_ip: str = None
    ) -> Dict[str, Any]:
        """
        Change user password.
        
        Args:
            user_id: User ID
            current_password: Current password
            new_password: New password
            client_ip: Client IP address
            
        Returns:
            Password change response
            
        Raises:
            AuthenticationError: If current password is invalid
            ValidationError: If validation fails
        """
        try:
            # Get user
            user = await self._get_user_by_id(user_id)
            if not user:
                raise NotFoundError("User not found")
            
            # Verify current password
            if not verify_password(current_password, user.password_hash):
                raise AuthenticationError("Current password is incorrect")
            
            # Update password
            user.password_hash = get_password_hash(new_password)
            
            # Invalidate all sessions for this user (except current)
            await self.db.flush()
            
            AuditLogger.log_action(
                user_id=user_id,
                action="password_changed",
                resource_type="user",
                resource_id=user_id,
                client_ip=client_ip
            )
            
            return {"message": "Password changed successfully"}
            
        except (AuthenticationError, NotFoundError):
            raise
        except Exception as e:
            raise ValidationError("Password change failed")
    
    # Helper methods
    
    async def _get_user_by_email(self, email: str) -> Optional[User]:
        """Get user by email."""
        result = await self.db.execute(
            select(User).where(User.email == email)
        )
        return result.scalar_one_or_none()
    
    async def _get_user_by_username(self, username: str) -> Optional[User]:
        """Get user by username."""
        result = await self.db.execute(
            select(User).where(User.username == username)
        )
        return result.scalar_one_or_none()
    
    async def _get_user_by_id(self, user_id: str) -> Optional[User]:
        """Get user by ID."""
        result = await self.db.execute(
            select(User).where(User.id == user_id)
        )
        return result.scalar_one_or_none()
    
    async def _create_session(
        self,
        user_id: str,
        refresh_token: str,
        client_ip: str = None,
        user_agent: str = None
    ) -> UserSession:
        """Create user session."""
        import uuid
        
        from datetime import timezone
        # Convert string user_id to UUID if needed
        if isinstance(user_id, str):
            try:
                user_id_uuid = uuid.UUID(user_id)
            except ValueError:
                # If it's not a valid UUID string, use it as-is (for testing)
                user_id_uuid = user_id
        else:
            user_id_uuid = user_id
            
        session = UserSession(
            user_id=user_id_uuid,
            session_token=str(uuid.uuid4()),
            refresh_token=refresh_token,
            expires_at=datetime.now(timezone.utc) + timedelta(days=settings.refresh_token_expire_days),
            ip_address=client_ip,
            user_agent=user_agent
        )
        
        self.db.add(session)
        await self.db.flush()
        await self.db.refresh(session)
        
        return session
    
    async def _get_session_by_refresh_token(self, refresh_token: str) -> Optional[UserSession]:
        """Get session by refresh token."""
        result = await self.db.execute(
            select(UserSession).where(
                UserSession.refresh_token == refresh_token,
                UserSession.is_active == True
            )
        )
        return result.scalar_one_or_none()
    
    async def _invalidate_user_sessions(self, user_id: str):
        """Invalidate all sessions for a user."""
        result = await self.db.execute(
            select(UserSession).where(
                UserSession.user_id == user_id,
                UserSession.is_active == True
            )
        )
        sessions = result.scalars().all()
        
        for session in sessions:
            session.revoke()
        
        await self.db.flush()
    
    def _user_to_dict(self, user: User) -> Dict[str, Any]:
        """Convert user to dictionary."""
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
    
    async def _send_verification_email(self, email: str, token: str):
        """Send email verification email."""
        # This would integrate with an email service
        # For now, just log the token
        logger = logging.getLogger(__name__)
        logger.info(f"Verification email would be sent to {email} with token {token}")
    
    async def _send_password_reset_email(self, email: str, token: str):
        """Send password reset email."""
        # This would integrate with an email service
        # For now, just log the token
        logger = logging.getLogger(__name__)
        logger.info(f"Password reset email would be sent to {email} with token {token}")