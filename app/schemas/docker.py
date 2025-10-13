"""
Docker image-related Pydantic schemas.
"""

from typing import Optional, Dict, Any, List
from pydantic import BaseModel, Field, field_validator
import re


class DockerImageParseRequest(BaseModel):
    """Schema for parsing Docker registry page."""
    
    registry_url: str = Field(..., description="URL of the Docker registry page")
    llm_provider: Optional[str] = Field("openai", description="LLM provider to use for parsing")
    
    @field_validator('registry_url')
    @classmethod
    def validate_registry_url(cls, v):
        """Validate registry URL format."""
        if not v or not v.strip():
            raise ValueError("Registry URL is required")
        
        # Basic URL validation
        url_pattern = re.compile(
            r'^https?://'  # http:// or https://
            r'(?:(?:[A-Z0-9](?:[A-Z0-9-]{0,61}[A-Z0-9])?\.)+[A-Z]{2,6}\.?|'  # domain...
            r'localhost|'  # localhost...
            r'\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})'  # ...or ip
            r'(?::\d+)?'  # optional port
            r'(?:/?|[/?]\S+)$', re.IGNORECASE)
        
        if not url_pattern.match(v):
            raise ValueError("Invalid registry URL format")
        
        return v.strip()
    
    @field_validator('llm_provider')
    @classmethod
    def validate_llm_provider(cls, v):
        """Validate LLM provider."""
        if v and v not in ["openai", "deepseek", "openrouter"]:
            raise ValueError("LLM provider must be: openai, deepseek, or openrouter")
        return v
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "registry_url": "https://hub.docker.com/r/ubuntu/tags",
                "llm_provider": "openrouter"
            }
        }
    }


class DockerImageResponse(BaseModel):
    """Schema for Docker image response."""
    
    id: str
    registry_url: str
    image_name: str
    image_tag: str
    registry_type: str
    image_digest: Optional[str] = None
    image_size: Optional[str] = None
    architecture: Optional[str] = None
    os_type: Optional[str] = None
    description: Optional[str] = None
    parsed_data: Dict[str, Any]
    llm_provider: str
    created_at: str
    
    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "id": "123e4567-e89b-12d3-a456-426614174000",
                "registry_url": "https://hub.docker.com/r/ubuntu/tags",
                "image_name": "ubuntu",
                "image_tag": "20.04",
                "registry_type": "dockerhub",
                "image_digest": "sha256:1234567890abcdef...",
                "image_size": "72.8MB",
                "architecture": "amd64",
                "os_type": "linux",
                "description": "Ubuntu is a Debian-based Linux operating system",
                "parsed_data": {
                    "name": "ubuntu",
                    "tag": "20.04",
                    "description": "Ubuntu 20.04 LTS",
                    "size": "72.8MB",
                    "architecture": "amd64",
                    "os": "linux",
                    "pulls": "10000+",
                    "stars": "15000+"
                },
                "llm_provider": "openai",
                "created_at": "2023-01-01T00:00:00Z"
            }
        }
    }


class DockerImageCreate(BaseModel):
    """Schema for creating a Docker image record."""
    
    docker_image_id: str = Field(..., description="ID of the parsed Docker image")
    name: Optional[str] = Field(None, description="Custom name for the image")
    description: Optional[str] = Field(None, description="Custom description")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "docker_image_id": "123e4567-e89b-12d3-a456-426614174000",
                "name": "my-ubuntu-image",
                "description": "Custom Ubuntu image for my application"
            }
        }
    }


class DockerImageUpdate(BaseModel):
    """Schema for updating a Docker image record."""
    
    name: Optional[str] = Field(None, description="Updated name for the image")
    description: Optional[str] = Field(None, description="Updated description")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "name": "updated-image-name",
                "description": "Updated description"
            }
        }
    }


class DockerImageList(BaseModel):
    """Schema for Docker image list response."""
    
    images: List[DockerImageResponse]
    total: int
    page: int
    size: int
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "images": [
                    {
                        "id": "123e4567-e89b-12d3-a456-426614174000",
                        "registry_url": "https://hub.docker.com/r/ubuntu/tags",
                        "image_name": "ubuntu",
                        "image_tag": "20.04",
                        "registry_type": "dockerhub",
                        "parsed_data": {
                            "name": "ubuntu",
                            "tag": "20.04"
                        },
                        "llm_provider": "openai",
                        "created_at": "2023-01-01T00:00:00Z"
                    }
                ],
                "total": 1,
                "page": 1,
                "size": 20
            }
        }
    }


class LLMProviderConfig(BaseModel):
    """Schema for LLM provider configuration."""
    
    provider: str = Field(..., description="LLM provider name")
    api_key: Optional[str] = Field(None, description="API key for the provider")
    model: Optional[str] = Field(None, description="Model name to use")
    temperature: Optional[float] = Field(0.1, description="Temperature for generation")
    max_tokens: Optional[int] = Field(1000, description="Maximum tokens to generate")
    
    @field_validator('provider')
    @classmethod
    def validate_provider(cls, v):
        """Validate provider."""
        if v not in ["openai", "deepseek", "openrouter"]:
            raise ValueError("Provider must be: openai, deepseek, or openrouter")
        return v
    
    @field_validator('temperature')
    @classmethod
    def validate_temperature(cls, v):
        """Validate temperature."""
        if v is not None and (v < 0 or v > 2):
            raise ValueError("Temperature must be between 0 and 2")
        return v
    
    @field_validator('max_tokens')
    @classmethod
    def validate_max_tokens(cls, v):
        """Validate max tokens."""
        if v is not None and (v < 1 or v > 8000):
            raise ValueError("Max tokens must be between 1 and 8000")
        return v
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "provider": "openrouter",
                "model": "openai/gpt-3.5-turbo",
                "temperature": 0.1,
                "max_tokens": 1000
            }
        }
    }


class ParseProgress(BaseModel):
    """Schema for parsing progress updates."""
    
    task_id: str
    status: str = Field(..., description="Current status of the parsing task")
    progress: int = Field(..., ge=0, le=100, description="Progress percentage")
    message: Optional[str] = Field(None, description="Status message")
    result: Optional[Dict[str, Any]] = Field(None, description="Parsing result if completed")
    error: Optional[str] = Field(None, description="Error message if failed")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "task_id": "123e4567-e89b-12d3-a456-426614174000",
                "status": "completed",
                "progress": 100,
                "message": "Parsing completed successfully",
                "result": {
                    "image_name": "ubuntu",
                    "image_tag": "20.04"
                }
            }
        }
    }


class RegistryType(BaseModel):
    """Schema for Docker registry type."""
    
    name: str = Field(..., description="Registry type name")
    display_name: str = Field(..., description="Display name for the registry")
    url_pattern: str = Field(..., description="URL pattern for this registry type")
    description: Optional[str] = Field(None, description="Description of the registry type")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "name": "dockerhub",
                "display_name": "Docker Hub",
                "url_pattern": "https://hub.docker.com/r/{image}/tags",
                "description": "Official Docker Hub registry"
            }
        }
    }


class SupportedRegistries(BaseModel):
    """Schema for supported Docker registries."""
    
    registries: List[RegistryType]
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "registries": [
                    {
                        "name": "dockerhub",
                        "display_name": "Docker Hub",
                        "url_pattern": "https://hub.docker.com/r/{image}/tags",
                        "description": "Official Docker Hub registry"
                    },
                    {
                        "name": "ecr",
                        "display_name": "Amazon ECR",
                        "url_pattern": "https://{account_id}.dkr.ecr.{region}.amazonaws.com/{repository}",
                        "description": "Amazon Elastic Container Registry"
                    }
                ]
            }
        }
    }