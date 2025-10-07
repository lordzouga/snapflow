"""
Docker image-related database models.
"""

from sqlalchemy import Column, String, Text, ForeignKey, Index
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship

from .base import BaseModel


class DockerImage(BaseModel):
    """
    Docker image model for storing parsed registry information.
    """
    __tablename__ = "docker_images"
    
    user_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    
    registry_url = Column(
        String(500),
        nullable=False
    )
    
    image_name = Column(
        String(255),
        nullable=False
    )
    
    image_tag = Column(
        String(100),
        nullable=False
    )
    
    parsed_data = Column(
        JSONB,
        nullable=False
    )
    
    llm_provider = Column(
        String(50),
        nullable=False
    )
    
    registry_type = Column(
        String(50),
        nullable=False,
        default="dockerhub"  # dockerhub, ecr, private, etc.
    )
    
    image_digest = Column(
        String(255),
        nullable=True
    )
    
    image_size = Column(
        String(50),
        nullable=True
    )
    
    architecture = Column(
        String(50),
        nullable=True
    )
    
    os_type = Column(
        String(50),
        nullable=True
    )
    
    description = Column(
        Text,
        nullable=True
    )
    
    # Relationships
    user = relationship(
        "User",
        back_populates="docker_images"
    )
    
    ami_conversions = relationship(
        "AMIConversion",
        back_populates="docker_image"
    )
    
    def __repr__(self):
        return f"<DockerImage(id={self.id}, user_id={self.user_id}, name={self.image_name}, tag={self.image_tag})>"
    
    def get_full_image_name(self) -> str:
        """
        Get the full image name including tag.
        
        Returns:
            Full image name (e.g., "ubuntu:20.04")
        """
        return f"{self.image_name}:{self.image_tag}"
    
    def get_registry_host(self) -> str:
        """
        Get the registry host from the URL.
        
        Returns:
            Registry host (e.g., "registry.hub.docker.com")
        """
        from urllib.parse import urlparse
        parsed = urlparse(self.registry_url)
        return parsed.netloc
    
    def is_official_image(self) -> bool:
        """
        Check if this is an official Docker image.
        
        Returns:
            True if official image
        """
        parsed_data = self.parsed_data or {}
        return parsed_data.get("is_official", False)
    
    def get_pull_command(self) -> str:
        """
        Get the Docker pull command for this image.
        
        Returns:
            Docker pull command
        """
        return f"docker pull {self.get_full_image_name()}"
    
    def get_parsed_field(self, field_path: str, default=None):
        """
        Get a field from the parsed data using dot notation.
        
        Args:
            field_path: Path to the field (e.g., "labels.version")
            default: Default value if field not found
            
        Returns:
            Field value or default
        """
        if not self.parsed_data:
            return default
        
        keys = field_path.split(".")
        current = self.parsed_data
        
        try:
            for key in keys:
                current = current[key]
            return current
        except (KeyError, TypeError):
            return default
    
    def has_supported_architecture(self) -> bool:
        """
        Check if the image has a supported architecture.
        
        Returns:
            True if architecture is supported
        """
        supported_archs = ["amd64", "x86_64", "arm64"]
        return self.architecture in supported_archs
    
    def is_linux_image(self) -> bool:
        """
        Check if this is a Linux image.
        
        Returns:
            True if Linux image
        """
        return self.os_type and self.os_type.lower() in ["linux"]


# Indexes for better performance
Index('idx_docker_images_user', DockerImage.user_id)
Index('idx_docker_images_name_tag', DockerImage.image_name, DockerImage.image_tag)
Index('idx_docker_images_registry', DockerImage.registry_url)
Index('idx_docker_images_user_unique', DockerImage.user_id, DockerImage.registry_url, DockerImage.image_name, DockerImage.image_tag, unique=True)
Index('idx_docker_images_parsed_data', DockerImage.parsed_data, postgresql_using='gin')