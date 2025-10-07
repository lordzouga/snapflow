"""
User-related database models.
"""

from sqlalchemy import Column, String, Boolean, DateTime, ForeignKey, Index
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from datetime import datetime

from .base import BaseModel


class User(BaseModel):
    """
    User account model.
    """
    __tablename__ = "users"
    
    email = Column(
        String(255),
        unique=True,
        nullable=False,
        index=True
    )
    
    username = Column(
        String(100),
        unique=True,
        nullable=False,
        index=True
    )
    
    password_hash = Column(
        String(255),
        nullable=False
    )
    
    full_name = Column(
        String(255),
        nullable=True
    )
    
    is_verified = Column(
        Boolean,
        nullable=False,
        default=False
    )
    
    email_verification_token = Column(
        String(500),
        nullable=True
    )
    
    email_verification_expires = Column(
        DateTime(timezone=True),
        nullable=True
    )
    
    password_reset_token = Column(
        String(500),
        nullable=True
    )
    
    password_reset_expires = Column(
        DateTime(timezone=True),
        nullable=True
    )
    
    last_login = Column(
        DateTime(timezone=True),
        nullable=True
    )
    
    # Relationships
    aws_credentials = relationship(
        "AWSCredential",
        back_populates="user",
        cascade="all, delete-orphan"
    )
    
    docker_images = relationship(
        "DockerImage",
        back_populates="user",
        cascade="all, delete-orphan"
    )
    
    ami_conversions = relationship(
        "AMIConversion",
        back_populates="user",
        cascade="all, delete-orphan"
    )
    
    marketplace_products = relationship(
        "MarketplaceProduct",
        back_populates="user",
        cascade="all, delete-orphan"
    )
    
    background_jobs = relationship(
        "BackgroundJob",
        back_populates="user",
        cascade="all, delete-orphan"
    )
    
    sessions = relationship(
        "UserSession",
        back_populates="user",
        cascade="all, delete-orphan"
    )
    
    def __repr__(self):
        return f"<User(id={self.id}, email={self.email}, username={self.username})>"
    
    def is_email_verification_valid(self) -> bool:
        """
        Check if email verification token is valid.
        
        Returns:
            True if token is valid and not expired
        """
        if not self.email_verification_token or not self.email_verification_expires:
            return False
        
        from datetime import timezone
        return datetime.now(timezone.utc) < self.email_verification_expires
    
    def is_password_reset_valid(self) -> bool:
        """
        Check if password reset token is valid.
        
        Returns:
            True if token is valid and not expired
        """
        if not self.password_reset_token or not self.password_reset_expires:
            return False
        
        from datetime import timezone
        return datetime.now(timezone.utc) < self.password_reset_expires
    
    def clear_email_verification(self):
        """Clear email verification token and expiration."""
        self.email_verification_token = None
        self.email_verification_expires = None
        self.is_verified = True
    
    def clear_password_reset(self):
        """Clear password reset token and expiration."""
        self.password_reset_token = None
        self.password_reset_expires = None
    
    def update_last_login(self):
        """Update the last login timestamp."""
        from datetime import timezone
        self.last_login = datetime.now(timezone.utc)


class UserSession(BaseModel):
    """
    User session model for authentication.
    """
    __tablename__ = "user_sessions"
    
    user_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    
    session_token = Column(
        String(255),
        unique=True,
        nullable=False,
        index=True
    )
    
    refresh_token = Column(
        String(500),
        nullable=True
    )
    
    expires_at = Column(
        DateTime(timezone=True),
        nullable=False
    )
    
    ip_address = Column(
        String(45),
        nullable=True
    )
    
    user_agent = Column(
        String(500),
        nullable=True
    )
    
    is_active = Column(
        Boolean,
        nullable=False,
        default=True
    )
    
    # Relationships
    user = relationship(
        "User",
        back_populates="sessions"
    )
    
    def __repr__(self):
        return f"<UserSession(id={self.id}, user_id={self.user_id})>"
    
    def is_expired(self) -> bool:
        """
        Check if session is expired.
        
        Returns:
            True if session is expired
        """
        from datetime import timezone
        return datetime.now(timezone.utc) > self.expires_at
    
    def is_valid(self) -> bool:
        """
        Check if session is valid (active and not expired).
        
        Returns:
            True if session is valid
        """
        return self.is_active and not self.is_expired()
    
    def revoke(self):
        """Revoke the session."""
        self.is_active = False


# Indexes for better performance
Index('idx_users_email_active', User.email, User.is_active)
Index('idx_users_username_active', User.username, User.is_active)
Index('idx_user_sessions_token_active', UserSession.session_token, UserSession.is_active)
Index('idx_user_sessions_expires', UserSession.expires_at)