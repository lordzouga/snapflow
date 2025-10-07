"""
AMI conversion-related Pydantic schemas.
"""

from typing import Optional, Dict, Any, List
from pydantic import BaseModel, Field, field_validator
import re


class AMIConversionCreate(BaseModel):
    """Schema for creating an AMI conversion."""
    
    docker_image_id: str = Field(..., description="ID of the Docker image to convert")
    aws_credential_id: str = Field(..., description="ID of the AWS credentials to use")
    conversion_name: str = Field(..., min_length=1, max_length=255, description="Name for the conversion")
    base_ami_id: Optional[str] = Field(None, description="Base AMI ID to use (optional)")
    instance_type: str = Field(default="t3.micro", description="EC2 instance type")
    region: str = Field(default="us-east-1", description="AWS region")
    availability_zone: Optional[str] = Field(None, description="Availability zone")
    subnet_id: Optional[str] = Field(None, description="Subnet ID")
    security_group_id: Optional[str] = Field(None, description="Security group ID")
    key_pair_name: Optional[str] = Field(None, description="EC2 key pair name")
    tags: Optional[Dict[str, str]] = Field(None, description="Tags for the AMI")
    user_data: Optional[str] = Field(None, description="User data script")
    
    @field_validator('conversion_name')
    @classmethod
    def validate_conversion_name(cls, v):
        """Validate conversion name."""
        if not re.match(r'^[a-zA-Z0-9_-]+$', v):
            raise ValueError('Name can only contain letters, numbers, underscores, and hyphens')
        return v
    
    @field_validator('instance_type')
    @classmethod
    def validate_instance_type(cls, v):
        """Validate instance type."""
        # Basic instance type validation
        if not re.match(r'^[a-z][0-9a-z.]*$', v):
            raise ValueError('Invalid instance type format')
        return v
    
    @field_validator('region')
    @classmethod
    def validate_region(cls, v):
        """Validate AWS region format."""
        if not re.match(r'^[a-z]{2}-[a-z]+-\d+$', v):
            raise ValueError('Invalid AWS region format')
        return v
    
    @field_validator('base_ami_id')
    @classmethod
    def validate_base_ami_id(cls, v):
        """Validate AMI ID format."""
        if v and not re.match(r'^ami-[0-9a-f]{17}$', v):
            raise ValueError('Invalid AMI ID format')
        return v
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "docker_image_id": "123e4567-e89b-12d3-a456-426614174000",
                "aws_credential_id": "456e7890-e89b-12d3-a456-426614174001",
                "conversion_name": "ubuntu-20-04-to-ami",
                "base_ami_id": "ami-0c55b159cbfafe1f0",
                "instance_type": "t3.micro",
                "region": "us-east-1",
                "tags": {
                    "Name": "Ubuntu 20.04 AMI",
                    "Environment": "production"
                }
            }
        }
    }


class AMIConversionUpdate(BaseModel):
    """Schema for updating an AMI conversion."""
    
    conversion_name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = Field(None)
    
    @field_validator('conversion_name')
    @classmethod
    def validate_conversion_name(cls, v):
        """Validate conversion name."""
        if v and not re.match(r'^[a-zA-Z0-9_-]+$', v):
            raise ValueError('Name can only contain letters, numbers, underscores, and hyphens')
        return v
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "conversion_name": "updated-conversion-name",
                "description": "Updated description"
            }
        }
    }


class AMIConversionResponse(BaseModel):
    """Schema for AMI conversion response."""
    
    id: str
    docker_image_id: str
    aws_credential_id: str
    conversion_name: str
    base_ami_id: Optional[str] = None
    instance_type: str
    instance_id: Optional[str] = None
    ami_id: Optional[str] = None
    ami_name: Optional[str] = None
    ami_description: Optional[str] = None
    status: str
    error_message: Optional[str] = None
    progress_percentage: int
    current_step: Optional[str] = None
    total_steps: int
    region: str
    availability_zone: Optional[str] = None
    subnet_id: Optional[str] = None
    security_group_id: Optional[str] = None
    key_pair_name: Optional[str] = None
    tags: Optional[Dict[str, str]] = None
    user_data: Optional[str] = None
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    created_at: str
    updated_at: str
    
    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "id": "123e4567-e89b-12d3-a456-426614174000",
                "docker_image_id": "456e7890-e89b-12d3-a456-426614174001",
                "aws_credential_id": "789e0123-e89b-12d3-a456-426614174002",
                "conversion_name": "ubuntu-20-04-to-ami",
                "base_ami_id": "ami-0c55b159cbfafe1f0",
                "instance_type": "t3.micro",
                "instance_id": "i-1234567890abcdef0",
                "ami_id": "ami-0123456789abcdef0",
                "ami_name": "ubuntu-20-04-ami-20230101",
                "ami_description": "Ubuntu 20.04 AMI created from Docker image",
                "status": "completed",
                "progress_percentage": 100,
                "current_step": "Completed",
                "total_steps": 5,
                "region": "us-east-1",
                "tags": {
                    "Name": "Ubuntu 20.04 AMI",
                    "Environment": "production"
                },
                "started_at": "2023-01-01T12:00:00Z",
                "completed_at": "2023-01-01T12:30:00Z",
                "created_at": "2023-01-01T00:00:00Z",
                "updated_at": "2023-01-01T12:30:00Z"
            }
        }
    }


class AMIConversionLog(BaseModel):
    """Schema for AMI conversion log."""
    
    conversion_id: str
    timestamp: str
    level: str
    message: str
    details: Optional[Dict[str, Any]] = None
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "conversion_id": "123e4567-e89b-12d3-a456-426614174000",
                "timestamp": "2023-01-01T12:05:00Z",
                "level": "INFO",
                "message": "Launching EC2 instance",
                "details": {
                    "instance_id": "i-1234567890abcdef0",
                    "instance_type": "t3.micro"
                }
            }
        }
    }


class AMIConversionList(BaseModel):
    """Schema for AMI conversion list response."""
    
    conversions: List[AMIConversionResponse]
    total: int
    page: int
    size: int
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "conversions": [
                    {
                        "id": "123e4567-e89b-12d3-a456-426614174000",
                        "conversion_name": "ubuntu-20-04-to-ami",
                        "status": "completed",
                        "progress_percentage": 100,
                        "region": "us-east-1",
                        "created_at": "2023-01-01T00:00:00Z"
                    }
                ],
                "total": 1,
                "page": 1,
                "size": 20
            }
        }
    }


class ConversionProgress(BaseModel):
    """Schema for conversion progress updates."""
    
    conversion_id: str
    status: str
    progress_percentage: int = Field(..., ge=0, le=100)
    current_step: Optional[str] = None
    total_steps: int
    message: Optional[str] = None
    error_message: Optional[str] = None
    instance_id: Optional[str] = None
    ami_id: Optional[str] = None
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "conversion_id": "123e4567-e89b-12d3-a456-426614174000",
                "status": "running",
                "progress_percentage": 60,
                "current_step": "Creating AMI from instance",
                "total_steps": 5,
                "message": "Creating AMI from EC2 instance",
                "instance_id": "i-1234567890abcdef0"
            }
        }
    }


class BaseAMIOptions(BaseModel):
    """Schema for base AMI options."""
    
    os_type: str = Field(..., description="Operating system type")
    os_version: str = Field(..., description="Operating system version")
    architecture: str = Field(default="x86_64", description="Architecture")
    region: str = Field(default="us-east-1", description="AWS region")
    
    @field_validator('os_type')
    @classmethod
    def validate_os_type(cls, v):
        """Validate OS type."""
        if v.lower() not in ["linux", "windows"]:
            raise ValueError('OS type must be "linux" or "windows"')
        return v.lower()
    
    @field_validator('architecture')
    @classmethod
    def validate_architecture(cls, v):
        """Validate architecture."""
        if v.lower() not in ["x86_64", "arm64", "i386"]:
            raise ValueError('Architecture must be one of: x86_64, arm64, i386')
        return v.lower()
    
    @field_validator('region')
    @classmethod
    def validate_region(cls, v):
        """Validate AWS region format."""
        if not re.match(r'^[a-z]{2}-[a-z]+-\d+$', v):
            raise ValueError('Invalid AWS region format')
        return v
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "os_type": "linux",
                "os_version": "ubuntu-20.04",
                "architecture": "x86_64",
                "region": "us-east-1"
            }
        }
    }


class BaseAMIResponse(BaseModel):
    """Schema for base AMI response."""
    
    ami_id: str
    name: str
    description: str
    os_type: str
    os_version: str
    architecture: str
    region: str
    owner_id: str
    creation_date: str
    public: bool
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "ami_id": "ami-0c55b159cbfafe1f0",
                "name": "ubuntu/images/hvm-ssd/ubuntu-focal-20.04-amd64-server-*",
                "description": "Official Ubuntu 20.04 LTS",
                "os_type": "linux",
                "os_version": "ubuntu-20.04",
                "architecture": "x86_64",
                "region": "us-east-1",
                "owner_id": "099720109477",
                "creation_date": "2023-01-01T00:00:00Z",
                "public": True
            }
        }
    }


class InstanceType(BaseModel):
    """Schema for EC2 instance type."""
    
    name: str
    description: str
    vcpu: int
    memory_gb: float
    storage: Optional[str] = None
    network_performance: str
    price_per_hour: Optional[float] = None
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "name": "t3.micro",
                "description": "General purpose instance",
                "vcpu": 2,
                "memory_gb": 1.0,
                "storage": "EBS only",
                "network_performance": "Low to Moderate",
                "price_per_hour": 0.0104
            }
        }
    }


class InstanceTypeList(BaseModel):
    """Schema for instance type list response."""
    
    instance_types: List[InstanceType]
    region: str
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "instance_types": [
                    {
                        "name": "t3.micro",
                        "description": "General purpose instance",
                        "vcpu": 2,
                        "memory_gb": 1.0,
                        "storage": "EBS only",
                        "network_performance": "Low to Moderate",
                        "price_per_hour": 0.0104
                    }
                ],
                "region": "us-east-1"
            }
        }
    }