"""
AWS Marketplace product-related Pydantic schemas.
"""

from typing import Optional, Dict, Any, List
from pydantic import BaseModel, Field, field_validator
import re


class MarketplaceProductCreate(BaseModel):
    """Schema for creating a Marketplace product."""
    
    ami_conversion_id: str = Field(..., description="ID of the AMI conversion to use")
    product_title: str = Field(..., min_length=1, max_length=255, description="Product title")
    short_description: str = Field(..., min_length=1, max_length=255, description="Short description")
    long_description: str = Field(..., min_length=1, description="Long description")
    product_highlights: List[str] = Field(..., description="Product highlights")
    logo_s3_url: str = Field(..., description="URL to product logo in S3")
    support_description: str = Field(..., description="Support description")
    categories: List[str] = Field(..., description="Product categories")
    search_keywords: List[str] = Field(..., description="Search keywords")
    additional_resources: List[Dict[str, str]] = Field(..., description="Additional resources")
    pricing_model: str = Field(default="BYOL", description="Pricing model (BYOL/FL)")
    region_availability: List[str] = Field(default=["us-east-1"], description="Available regions")
    version_title: str = Field(..., description="Version title")
    
    @field_validator('product_title')
    @classmethod
    def validate_product_title(cls, v):
        """Validate product title."""
        if not v or not v.strip():
            raise ValueError("Product title is required")
        return v.strip()
    
    @field_validator('pricing_model')
    @classmethod
    def validate_pricing_model(cls, v):
        """Validate pricing model."""
        if v not in ["BYOL", "FL"]:
            raise ValueError("Pricing model must be BYOL or FL")
        return v
    
    @field_validator('logo_s3_url')
    @classmethod
    def validate_logo_s3_url(cls, v):
        """Validate S3 URL format."""
        if not v or not v.strip():
            raise ValueError("Logo S3 URL is required")
        
        # Basic S3 URL validation
        s3_pattern = re.compile(r'^https?://s3\.[\w-]+\.amazonaws\.com/.+')
        if not s3_pattern.match(v):
            raise ValueError("Invalid S3 URL format")
        
        return v.strip()
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "ami_conversion_id": "123e4567-e89b-12d3-a456-426614174000",
                "product_title": "Ubuntu 20.04 LTS with Custom Software",
                "short_description": "Ubuntu 20.04 LTS with pre-installed software",
                "long_description": "This AMI includes Ubuntu 20.04 LTS with pre-installed software for production use.",
                "product_highlights": [
                    "Ubuntu 20.04 LTS",
                    "Pre-installed software",
                    "Production ready"
                ],
                "logo_s3_url": "https://s3.amazonaws.com/bucket/path/logo.png",
                "support_description": "Support available 24/7 via email and phone",
                "categories": ["Operating Systems", "Linux"],
                "search_keywords": ["ubuntu", "linux", "20.04"],
                "additional_resources": [
                    {"Text": "Documentation", "Url": "https://example.com/docs"}
                ],
                "pricing_model": "BYOL",
                "region_availability": ["us-east-1", "us-west-2"],
                "version_title": "1.0.0"
            }
        }
    }


class MarketplaceProductUpdate(BaseModel):
    """Schema for updating a Marketplace product."""
    
    product_title: Optional[str] = Field(None, min_length=1, max_length=255)
    short_description: Optional[str] = Field(None, min_length=1, max_length=255)
    long_description: Optional[str] = Field(None, min_length=1)
    product_highlights: Optional[List[str]] = Field(None)
    logo_s3_url: Optional[str] = Field(None)
    support_description: Optional[str] = Field(None)
    categories: Optional[List[str]] = Field(None)
    search_keywords: Optional[List[str]] = Field(None)
    additional_resources: Optional[List[Dict[str, str]]] = Field(None)
    pricing_model: Optional[str] = Field(None)
    region_availability: Optional[List[str]] = Field(None)
    
    @field_validator('pricing_model')
    @classmethod
    def validate_pricing_model(cls, v):
        """Validate pricing model."""
        if v and v not in ["BYOL", "FL"]:
            raise ValueError("Pricing model must be BYOL or FL")
        return v
    
    @field_validator('logo_s3_url')
    @classmethod
    def validate_logo_s3_url(cls, v):
        """Validate S3 URL format."""
        if v:
            # Basic S3 URL validation
            s3_pattern = re.compile(r'^https?://s3\.[\w-]+\.amazonaws\.com/.+')
            if not s3_pattern.match(v):
                raise ValueError("Invalid S3 URL format")
        return v
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "product_title": "Updated Product Title",
                "short_description": "Updated short description"
            }
        }
    }


class MarketplaceProductResponse(BaseModel):
    """Schema for Marketplace product response."""
    
    id: str
    ami_conversion_id: str
    product_id: Optional[str] = None
    product_title: str
    short_description: str
    long_description: str
    product_highlights: List[str]
    logo_s3_url: str
    support_description: str
    categories: List[str]
    search_keywords: List[str]
    additional_resources: List[Dict[str, str]]
    pricing_model: str
    region_availability: List[str]
    version_title: str
    ami_id: Optional[str] = None
    ami_name: Optional[str] = None
    status: str
    error_message: Optional[str] = None
    change_set_id: Optional[str] = None
    created_at: str
    updated_at: str
    
    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "id": "123e4567-e89b-12d3-a456-426614174000",
                "ami_conversion_id": "456e7890-e89b-12d3-a456-426614174001",
                "product_id": "prod-1234567890abcdef",
                "product_title": "Ubuntu 20.04 LTS with Custom Software",
                "short_description": "Ubuntu 20.04 LTS with pre-installed software",
                "long_description": "This AMI includes Ubuntu 20.04 LTS with pre-installed software for production use.",
                "product_highlights": [
                    "Ubuntu 20.04 LTS",
                    "Pre-installed software",
                    "Production ready"
                ],
                "logo_s3_url": "https://s3.amazonaws.com/bucket/path/logo.png",
                "support_description": "Support available 24/7 via email and phone",
                "categories": ["Operating Systems", "Linux"],
                "search_keywords": ["ubuntu", "linux", "20.04"],
                "additional_resources": [
                    {"Text": "Documentation", "Url": "https://example.com/docs"}
                ],
                "pricing_model": "BYOL",
                "region_availability": ["us-east-1", "us-west-2"],
                "version_title": "1.0.0",
                "ami_id": "ami-0123456789abcdef0",
                "ami_name": "ubuntu-20-04-custom-1.0.0",
                "status": "draft",
                "created_at": "2023-01-01T00:00:00Z",
                "updated_at": "2023-01-01T00:00:00Z"
            }
        }
    }


class MarketplaceProductList(BaseModel):
    """Schema for Marketplace product list response."""
    
    products: List[MarketplaceProductResponse]
    total: int
    page: int
    size: int
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "products": [
                    {
                        "id": "123e4567-e89b-12d3-a456-426614174000",
                        "product_title": "Ubuntu 20.04 LTS with Custom Software",
                        "status": "draft",
                        "created_at": "2023-01-01T00:00:00Z"
                    }
                ],
                "total": 1,
                "page": 1,
                "size": 20
            }
        }
    }


class MarketplaceProductSubmit(BaseModel):
    """Schema for submitting a Marketplace product."""
    
    product_id: str = Field(..., description="Product ID to submit")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "product_id": "prod-1234567890abcdef"
            }
        }
    }


class MarketplaceProductStatus(BaseModel):
    """Schema for Marketplace product status."""
    
    product_id: str
    status: str
    change_set_id: Optional[str] = None
    error_message: Optional[str] = None
    last_updated: str
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "product_id": "prod-1234567890abcdef",
                "status": "draft",
                "change_set_id": "cs-1234567890abcdef",
                "last_updated": "2023-01-01T00:00:00Z"
            }
        }
    }


class PricingDimensionCreate(BaseModel):
    """Schema for creating a pricing dimension."""
    
    product_id: str = Field(..., description="Product ID")
    name: str = Field(..., description="Dimension name")
    description: str = Field(..., description="Dimension description")
    rate_code: str = Field(..., description="Rate code")
    unit: str = Field(..., description="Unit (e.g., Hrs, GB-Mo)")
    price_per_unit: float = Field(..., description="Price per unit")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "product_id": "prod-1234567890abcdef",
                "name": "Compute",
                "description": "Compute resources",
                "rate_code": "JRTCKXETXF",
                "unit": "Hrs",
                "price_per_unit": 0.05
            }
        }
    }


class PricingDimensionUpdate(BaseModel):
    """Schema for updating a pricing dimension."""
    
    name: Optional[str] = Field(None, description="Dimension name")
    description: Optional[str] = Field(None, description="Dimension description")
    rate_code: Optional[str] = Field(None, description="Rate code")
    unit: Optional[str] = Field(None, description="Unit (e.g., Hrs, GB-Mo)")
    price_per_unit: Optional[float] = Field(None, description="Price per unit")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "price_per_unit": 0.06
            }
        }
    }


class PricingDimensionResponse(BaseModel):
    """Schema for pricing dimension response."""
    
    id: str
    product_id: str
    name: str
    description: str
    rate_code: str
    unit: str
    price_per_unit: float
    created_at: str
    updated_at: str
    
    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "id": "123e4567-e89b-12d3-a456-426614174000",
                "product_id": "prod-1234567890abcdef",
                "name": "Compute",
                "description": "Compute resources",
                "rate_code": "JRTCKXETXF",
                "unit": "Hrs",
                "price_per_unit": 0.05,
                "created_at": "2023-01-01T00:00:00Z",
                "updated_at": "2023-01-01T00:00:00Z"
            }
        }
    }


class PricingDimensionList(BaseModel):
    """Schema for pricing dimension list response."""
    
    pricing_dimensions: List[PricingDimensionResponse]
    total: int
    page: int
    size: int
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "pricing_dimensions": [
                    {
                        "id": "123e4567-e89b-12d3-a456-426614174000",
                        "name": "Compute",
                        "unit": "Hrs",
                        "price_per_unit": 0.05
                    }
                ],
                "total": 1,
                "page": 1,
                "size": 20
            }
        }
    }


class MarketplaceCategory(BaseModel):
    """Schema for Marketplace category."""
    
    name: str
    display_name: str
    description: str
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "name": "operating-systems",
                "display_name": "Operating Systems",
                "description": "Operating system images"
            }
        }
    }


class MarketplaceCategoryList(BaseModel):
    """Schema for Marketplace category list response."""
    
    categories: List[MarketplaceCategory]
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "categories": [
                    {
                        "name": "operating-systems",
                        "display_name": "Operating Systems",
                        "description": "Operating system images"
                    }
                ]
            }
        }
    }