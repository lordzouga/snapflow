"""
AWS credential-related database models.
"""

from sqlalchemy import Column, String, Boolean, Text, ForeignKey, Index
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from .base import BaseModel


class AWSCredential(BaseModel):
    """
    AWS credentials model for storing encrypted user credentials.
    """
    __tablename__ = "aws_credentials"
    
    user_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    
    name = Column(
        String(100),
        nullable=False
    )
    
    aws_access_key_id_encrypted = Column(
        Text,
        nullable=False
    )
    
    aws_secret_access_key_encrypted = Column(
        Text,
        nullable=False
    )
    
    aws_region = Column(
        String(50),
        nullable=False,
        default="us-east-1"
    )
    
    aws_session_token_encrypted = Column(
        Text,
        nullable=True
    )
    
    is_default = Column(
        Boolean,
        nullable=False,
        default=False
    )
    
    description = Column(
        Text,
        nullable=True
    )
    
    last_verified = Column(
        String(50),
        nullable=True
    )
    
    verification_status = Column(
        String(50),
        nullable=False,
        default="pending"  # pending, verified, failed
    )
    
    # Relationships
    user = relationship(
        "User",
        back_populates="aws_credentials"
    )
    
    ami_conversions = relationship(
        "AMIConversion",
        back_populates="aws_credential"
    )
    
    marketplace_products = relationship(
        "MarketplaceProduct",
        back_populates="aws_credential"
    )
    
    def __repr__(self):
        return f"<AWSCredential(id={self.id}, user_id={self.user_id}, name={self.name})>"
    
    def is_verified(self) -> bool:
        """
        Check if credentials are verified.
        
        Returns:
            True if credentials are verified
        """
        return self.verification_status == "verified"
    
    def mark_verified(self, last_verified: str = None):
        """
        Mark credentials as verified.
        
        Args:
            last_verified: The last verification identifier
        """
        self.verification_status = "verified"
        if last_verified:
            self.last_verified = last_verified
    
    def mark_failed(self):
        """Mark credentials as failed verification."""
        self.verification_status = "failed"
        self.last_verified = None
    
    def mark_pending(self):
        """Mark credentials as pending verification."""
        self.verification_status = "pending"
        self.last_verified = None


# Indexes for better performance
Index('idx_aws_credentials_user_name', AWSCredential.user_id, AWSCredential.name)
Index('idx_aws_credentials_user_default', AWSCredential.user_id, AWSCredential.is_default)
Index('idx_aws_credentials_status', AWSCredential.verification_status)