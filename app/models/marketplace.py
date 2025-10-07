"""
AWS Marketplace-related database models.
"""

from sqlalchemy import Column, String, Text, ForeignKey, Numeric, Index
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship

from .base import BaseModel


class MarketplaceProduct(BaseModel):
    """
    AWS Marketplace product model.
    """
    __tablename__ = "marketplace_products"
    
    user_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    
    aws_credential_id = Column(
        UUID(as_uuid=True),
        ForeignKey("aws_credentials.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    
    ami_conversion_id = Column(
        UUID(as_uuid=True),
        ForeignKey("ami_conversions.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    
    product_id = Column(
        String(100),
        nullable=True
    )
    
    product_type = Column(
        String(50),
        nullable=False,
        default="AmiProduct@1.0"
    )
    
    product_title = Column(
        String(255),
        nullable=False
    )
    
    short_description = Column(
        Text,
        nullable=True
    )
    
    long_description = Column(
        Text,
        nullable=True
    )
    
    logo_url = Column(
        String(500),
        nullable=True
    )
    
    support_description = Column(
        Text,
        nullable=True
    )
    
    categories = Column(
        JSONB,
        nullable=True
    )
    
    search_keywords = Column(
        JSONB,
        nullable=True
    )
    
    highlights = Column(
        JSONB,
        nullable=True
    )
    
    additional_resources = Column(
        JSONB,
        nullable=True
    )
    
    status = Column(
        String(50),
        nullable=False,
        default="draft"  # draft, submitted, published, failed, limited
    )
    
    marketplace_product_id = Column(
        String(100),
        nullable=True
    )
    
    error_message = Column(
        Text,
        nullable=True
    )
    
    change_set_id = Column(
        String(100),
        nullable=True
    )
    
    # Relationships
    user = relationship(
        "User",
        back_populates="marketplace_products"
    )
    
    aws_credential = relationship(
        "AWSCredential",
        back_populates="marketplace_products"
    )
    
    ami_conversion = relationship(
        "AMIConversion",
        back_populates="marketplace_products"
    )
    
    versions = relationship(
        "MarketplaceProductVersion",
        back_populates="product",
        cascade="all, delete-orphan"
    )
    
    pricing_dimensions = relationship(
        "PricingDimension",
        back_populates="product",
        cascade="all, delete-orphan"
    )
    
    def __repr__(self):
        return f"<MarketplaceProduct(id={self.id}, user_id={self.user_id}, title={self.product_title})>"
    
    def is_draft(self) -> bool:
        """
        Check if product is in draft status.
        
        Returns:
            True if product is draft
        """
        return self.status == "draft"
    
    def is_submitted(self) -> bool:
        """
        Check if product is submitted.
        
        Returns:
            True if product is submitted
        """
        return self.status == "submitted"
    
    def is_published(self) -> bool:
        """
        Check if product is published.
        
        Returns:
            True if product is published
        """
        return self.status == "published"
    
    def is_failed(self) -> bool:
        """
        Check if product has failed.
        
        Returns:
            True if product has failed
        """
        return self.status == "failed"
    
    def is_limited(self) -> bool:
        """
        Check if product is in limited status.
        
        Returns:
            True if product is limited
        """
        return self.status == "limited"
    
    def can_be_edited(self) -> bool:
        """
        Check if product can be edited.
        
        Returns:
            True if product can be edited
        """
        return self.status in ["draft", "failed"]
    
    def can_be_submitted(self) -> bool:
        """
        Check if product can be submitted.
        
        Returns:
            True if product can be submitted
        """
        return self.status == "draft" and self.has_required_fields()
    
    def can_be_published(self) -> bool:
        """
        Check if product can be published.
        
        Returns:
            True if product can be published
        """
        return self.status in ["submitted", "limited"]
    
    def has_required_fields(self) -> bool:
        """
        Check if product has all required fields.
        
        Returns:
            True if all required fields are present
        """
        required_fields = [
            self.product_title,
            self.short_description,
            self.long_description,
            self.support_description
        ]
        
        return all(field for field in required_fields)
    
    def get_categories_list(self) -> list:
        """
        Get categories as a list.
        
        Returns:
            Categories list
        """
        return self.categories or []
    
    def set_categories_list(self, categories_list: list):
        """
        Set categories from a list.
        
        Args:
            categories_list: Categories list
        """
        self.categories = categories_list
    
    def get_search_keywords_list(self) -> list:
        """
        Get search keywords as a list.
        
        Returns:
            Search keywords list
        """
        return self.search_keywords or []
    
    def set_search_keywords_list(self, keywords_list: list):
        """
        Set search keywords from a list.
        
        Args:
            keywords_list: Search keywords list
        """
        self.search_keywords = keywords_list
    
    def get_highlights_list(self) -> list:
        """
        Get highlights as a list.
        
        Returns:
            Highlights list
        """
        return self.highlights or []
    
    def set_highlights_list(self, highlights_list: list):
        """
        Set highlights from a list.
        
        Args:
            highlights_list: Highlights list
        """
        self.highlights = highlights_list
    
    def get_additional_resources_list(self) -> list:
        """
        Get additional resources as a list.
        
        Returns:
            Additional resources list
        """
        return self.additional_resources or []
    
    def set_additional_resources_list(self, resources_list: list):
        """
        Set additional resources from a list.
        
        Args:
            resources_list: Additional resources list
        """
        self.additional_resources = resources_list


class MarketplaceProductVersion(BaseModel):
    """
    Marketplace product version model.
    """
    __tablename__ = "marketplace_product_versions"
    
    marketplace_product_id = Column(
        UUID(as_uuid=True),
        ForeignKey("marketplace_products.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    
    version_title = Column(
        String(100),
        nullable=False
    )
    
    ami_id = Column(
        String(50),
        nullable=False
    )
    
    role_arn = Column(
        String(255),
        nullable=False
    )
    
    user_name = Column(
        String(100),
        nullable=False
    )
    
    operating_system_name = Column(
        String(100),
        nullable=False
    )
    
    operating_system_version = Column(
        String(50),
        nullable=False
    )
    
    status = Column(
        String(50),
        nullable=False,
        default="pending"  # pending, verified, failed
    )
    
    error_message = Column(
        Text,
        nullable=True
    )
    
    change_set_id = Column(
        String(100),
        nullable=True
    )
    
    # Relationships
    product = relationship(
        "MarketplaceProduct",
        back_populates="versions"
    )
    
    def __repr__(self):
        return f"<MarketplaceProductVersion(id={self.id}, product_id={self.marketplace_product_id}, version={self.version_title})>"
    
    def is_pending(self) -> bool:
        """
        Check if version is pending verification.
        
        Returns:
            True if version is pending
        """
        return self.status == "pending"
    
    def is_verified(self) -> bool:
        """
        Check if version is verified.
        
        Returns:
            True if version is verified
        """
        return self.status == "verified"
    
    def is_failed(self) -> bool:
        """
        Check if version has failed verification.
        
        Returns:
            True if version has failed
        """
        return self.status == "failed"


class PricingDimension(BaseModel):
    """
    Pricing dimension model for marketplace products.
    """
    __tablename__ = "pricing_dimensions"
    
    marketplace_product_id = Column(
        UUID(as_uuid=True),
        ForeignKey("marketplace_products.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    
    description = Column(
        Text,
        nullable=False
    )
    
    dimension_key = Column(
        String(100),
        nullable=False
    )
    
    unit = Column(
        String(50),
        nullable=False
    )
    
    name = Column(
        String(255),
        nullable=False
    )
    
    types = Column(
        JSONB,
        nullable=False
    )
    
    rate = Column(
        Numeric(10, 6),
        nullable=True
    )
    
    # Relationships
    product = relationship(
        "MarketplaceProduct",
        back_populates="pricing_dimensions"
    )
    
    def __repr__(self):
        return f"<PricingDimension(id={self.id}, product_id={self.marketplace_product_id}, key={self.dimension_key})>"
    
    def get_types_list(self) -> list:
        """
        Get pricing types as a list.
        
        Returns:
            Pricing types list
        """
        return self.types or []
    
    def set_types_list(self, types_list: list):
        """
        Set pricing types from a list.
        
        Args:
            types_list: Pricing types list
        """
        self.types = types_list
    
    def is_metered(self) -> bool:
        """
        Check if this is a metered pricing dimension.
        
        Returns:
            True if metered
        """
        return "Metered" in self.get_types_list()


# Indexes for better performance
Index('idx_marketplace_products_user', MarketplaceProduct.user_id)
Index('idx_marketplace_products_status', MarketplaceProduct.status)
Index('idx_marketplace_products_aws_credential', MarketplaceProduct.aws_credential_id)
Index('idx_marketplace_products_ami_conversion', MarketplaceProduct.ami_conversion_id)
Index('idx_marketplace_products_categories', MarketplaceProduct.categories, postgresql_using='gin')
Index('idx_marketplace_product_versions_product', MarketplaceProductVersion.marketplace_product_id)
Index('idx_pricing_dimensions_product', PricingDimension.marketplace_product_id)