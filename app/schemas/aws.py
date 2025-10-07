"""
AWS credential-related Pydantic schemas.
"""

from typing import Optional, Dict, Any
from pydantic import BaseModel, field_validator, Field
import re


class AWSCredentialCreate(BaseModel):
    """Schema for creating AWS credentials."""
    
    name: str = Field(..., min_length=1, max_length=100)
    aws_access_key_id: str = Field(..., min_length=16, max_length=128)
    aws_secret_access_key: str = Field(..., min_length=16, max_length=128)
    aws_region: str = Field(default="us-east-1", max_length=50)
    aws_session_token: Optional[str] = Field(None, max_length=1024)
    description: Optional[str] = Field(None, max_length=500)
    is_default: bool = False
    
    @field_validator('name')
    @classmethod
    def validate_name(cls, v):
        """Validate credential name."""
        if not re.match(r'^[a-zA-Z0-9_-]+$', v):
            raise ValueError('Name can only contain letters, numbers, underscores, and hyphens')
        return v
    
    @field_validator('aws_access_key_id')
    @classmethod
    def validate_access_key_id(cls, v):
        """Validate AWS access key ID format."""
        if not re.match(r'^[A-Z0-9]{16,20}$', v):
            raise ValueError('Invalid AWS access key ID format')
        return v
    
    @field_validator('aws_secret_access_key')
    @classmethod
    def validate_secret_access_key(cls, v):
        """Validate AWS secret access key format."""
        if not re.match(r'^[a-zA-Z0-9/+=]{40}$', v):
            raise ValueError('Invalid AWS secret access key format')
        return v
    
    @field_validator('aws_region')
    @classmethod
    def validate_region(cls, v):
        """Validate AWS region format."""
        # Basic region validation (e.g., us-east-1, eu-west-2)
        if not re.match(r'^[a-z]{2}-[a-z]+-\d+$', v):
            raise ValueError('Invalid AWS region format')
        return v
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "name": "my-production-aws",
                "aws_access_key_id": "AKIAIOSFODNN7EXAMPLE",
                "aws_secret_access_key": "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY",
                "aws_region": "us-east-1",
                "description": "Production AWS account",
                "is_default": False
            }
        }
    }


class AWSCredentialUpdate(BaseModel):
    """Schema for updating AWS credentials."""
    
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    aws_access_key_id: Optional[str] = Field(None, min_length=16, max_length=128)
    aws_secret_access_key: Optional[str] = Field(None, min_length=16, max_length=128)
    aws_region: Optional[str] = Field(None, max_length=50)
    aws_session_token: Optional[str] = Field(None, max_length=1024)
    description: Optional[str] = Field(None, max_length=500)
    is_default: Optional[bool] = None
    
    @field_validator('name')
    @classmethod
    def validate_name(cls, v):
        """Validate credential name."""
        if v and not re.match(r'^[a-zA-Z0-9_-]+$', v):
            raise ValueError('Name can only contain letters, numbers, underscores, and hyphens')
        return v
    
    @field_validator('aws_access_key_id')
    @classmethod
    def validate_access_key_id(cls, v):
        """Validate AWS access key ID format."""
        if v and not re.match(r'^[A-Z0-9]{16,20}$', v):
            raise ValueError('Invalid AWS access key ID format')
        return v
    
    @field_validator('aws_secret_access_key')
    @classmethod
    def validate_secret_access_key(cls, v):
        """Validate AWS secret access key format."""
        if v and not re.match(r'^[a-zA-Z0-9/+=]{40}$', v):
            raise ValueError('Invalid AWS secret access key format')
        return v
    
    @field_validator('aws_region')
    @classmethod
    def validate_region(cls, v):
        """Validate AWS region format."""
        if v and not re.match(r'^[a-z]{2}-[a-z]+-\d+$', v):
            raise ValueError('Invalid AWS region format')
        return v
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "name": "updated-aws-cred",
                "description": "Updated description",
                "is_default": True
            }
        }
    }


class AWSCredentialResponse(BaseModel):
    """Schema for AWS credential response."""
    
    id: str
    name: str
    aws_region: str
    is_default: bool
    description: Optional[str] = None
    verification_status: str
    last_verified: Optional[str] = None
    created_at: str
    updated_at: str
    
    # Note: Never include actual credentials in responses
    
    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "id": "123e4567-e89b-12d3-a456-426614174000",
                "name": "my-production-aws",
                "aws_region": "us-east-1",
                "is_default": False,
                "description": "Production AWS account",
                "verification_status": "verified",
                "last_verified": "2023-01-01T12:00:00Z",
                "created_at": "2023-01-01T00:00:00Z",
                "updated_at": "2023-01-01T00:00:00Z"
            }
        }
    }


class AWSCredentialTest(BaseModel):
    """Schema for testing AWS credentials."""
    
    credential_id: str
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "credential_id": "123e4567-e89b-12d3-a456-426614174000"
            }
        }
    }


class AWSCredentialTestResponse(BaseModel):
    """Schema for AWS credential test response."""
    
    success: bool
    message: str
    verified_at: Optional[str] = None
    account_id: Optional[str] = None
    user_arn: Optional[str] = None
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "success": True,
                "message": "Credentials verified successfully",
                "verified_at": "2023-01-01T12:00:00Z",
                "account_id": "123456789012",
                "user_arn": "arn:aws:iam::123456789012:user/testuser"
            }
        }
    }


class AWSCredentialList(BaseModel):
    """Schema for AWS credential list response."""
    
    credentials: list[AWSCredentialResponse]
    total: int
    page: int
    size: int
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "credentials": [
                    {
                        "id": "123e4567-e89b-12d3-a456-426614174000",
                        "name": "my-production-aws",
                        "aws_region": "us-east-1",
                        "is_default": False,
                        "description": "Production AWS account",
                        "verification_status": "verified",
                        "last_verified": "2023-01-01T12:00:00Z",
                        "created_at": "2023-01-01T00:00:00Z",
                        "updated_at": "2023-01-01T00:00:00Z"
                    }
                ],
                "total": 1,
                "page": 1,
                "size": 20
            }
        }
    }


class AWSCredentialPublic(BaseModel):
    """Schema for public AWS credential information (safe to share)."""
    
    id: str
    name: str
    aws_region: str
    is_default: bool
    description: Optional[str] = None
    verification_status: str
    created_at: str
    
    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "id": "123e4567-e89b-12d3-a456-426614174000",
                "name": "my-production-aws",
                "aws_region": "us-east-1",
                "is_default": False,
                "description": "Production AWS account",
                "verification_status": "verified",
                "created_at": "2023-01-01T00:00:00Z"
            }
        }
    }