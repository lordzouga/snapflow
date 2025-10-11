"""
AMI conversion-related database models.
"""

from sqlalchemy import Column, String, Text, Integer, ForeignKey, DateTime, Index
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from datetime import datetime, timezone

from .base import BaseModel


class AMIConversion(BaseModel):
    """
    AMI conversion model for tracking Docker image to AMI conversion process.
    """
    __tablename__ = "ami_conversions"
    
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
    
    docker_image_id = Column(
        UUID(as_uuid=True),
        ForeignKey("docker_images.id", ondelete="SET NULL"),
        nullable=True,
        index=True
    )
    
    conversion_name = Column(
        String(255),
        nullable=False
    )
    
    base_ami_id = Column(
        String(50),
        nullable=True
    )
    
    instance_type = Column(
        String(50),
        nullable=False,
        default="t3.micro"
    )
    
    instance_id = Column(
        String(50),
        nullable=True
    )
    
    ami_id = Column(
        String(50),
        nullable=True
    )
    
    ami_name = Column(
        String(255),
        nullable=True
    )
    
    ami_description = Column(
        Text,
        nullable=True
    )
    
    status = Column(
        String(50),
        nullable=False,
        default="pending"  # pending, running, completed, failed, cancelled
    )
    
    error_message = Column(
        Text,
        nullable=True
    )
    
    progress_percentage = Column(
        Integer,
        nullable=False,
        default=0
    )
    
    current_step = Column(
        String(100),
        nullable=True
    )
    
    total_steps = Column(
        Integer,
        nullable=False,
        default=9  # Default number of steps in conversion
    )
    
    region = Column(
        String(50),
        nullable=False,
        default="us-east-1"
    )
    
    availability_zone = Column(
        String(50),
        nullable=True
    )
    
    subnet_id = Column(
        String(50),
        nullable=True
    )
    
    security_group_id = Column(
        String(50),
        nullable=True
    )
    
    key_pair_name = Column(
        String(100),
        nullable=True
    )
    
    tags = Column(
        Text,  # JSON string
        nullable=True
    )
    
    user_data = Column(
        Text,  # Cloud-init user data script
        nullable=True
    )
    
    started_at = Column(
        DateTime(timezone=True),
        nullable=True
    )
    
    completed_at = Column(
        DateTime(timezone=True),
        nullable=True
    )
    
    # Relationships
    user = relationship(
        "User",
        back_populates="ami_conversions"
    )
    
    aws_credential = relationship(
        "AWSCredential",
        back_populates="ami_conversions"
    )
    
    docker_image = relationship(
        "DockerImage",
        back_populates="ami_conversions"
    )
    
    marketplace_products = relationship(
        "MarketplaceProduct",
        back_populates="ami_conversion"
    )
    
    def __repr__(self):
        return f"<AMIConversion(id={self.id}, user_id={self.user_id}, status={self.status})>"
    
    def is_running(self) -> bool:
        """
        Check if conversion is currently running.
        
        Returns:
            True if conversion is running
        """
        return self.status == "running"
    
    def is_completed(self) -> bool:
        """
        Check if conversion is completed.
        
        Returns:
            True if conversion is completed
        """
        return self.status == "completed"
    
    def is_failed(self) -> bool:
        """
        Check if conversion has failed.
        
        Returns:
            True if conversion has failed
        """
        return self.status == "failed"
    
    def is_cancelled(self) -> bool:
        """
        Check if conversion is cancelled.
        
        Returns:
            True if conversion is cancelled
        """
        return self.status == "cancelled"
    
    def can_be_cancelled(self) -> bool:
        """
        Check if conversion can be cancelled.
        
        Returns:
            True if conversion can be cancelled
        """
        return self.status in ["pending", "running"]
    
    def start_conversion(self):
        """Mark conversion as started."""
        self.status = "running"
        self.started_at = datetime.now(timezone.utc)
        self.progress_percentage = 10
        self.current_step = "Launching EC2 instance"
    
    def update_progress(self, percentage: int, step: str):
        """
        Update conversion progress.
        
        Args:
            percentage: Progress percentage (0-100)
            step: Current step description
        """
        self.progress_percentage = max(0, min(100, percentage))
        self.current_step = step
    
    def complete_conversion(self, ami_id: str):
        """
        Mark conversion as completed.
        
        Args:
            ami_id: The created AMI ID
        """
        self.status = "completed"
        self.ami_id = ami_id
        self.completed_at = datetime.now(timezone.utc)
        self.progress_percentage = 100
        self.current_step = "Completed"
    
    def fail_conversion(self, error_message: str):
        """
        Mark conversion as failed.
        
        Args:
            error_message: Error message
        """
        self.status = "failed"
        self.error_message = error_message
        self.completed_at = datetime.now(timezone.utc)
        self.current_step = "Failed"
    
    def cancel_conversion(self):
        """Mark conversion as cancelled."""
        self.status = "cancelled"
        self.completed_at = datetime.now(timezone.utc)
        self.current_step = "Cancelled"
    
    def get_duration(self) -> float:
        """
        Get conversion duration in seconds.
        
        Returns:
            Duration in seconds, or None if not started/completed
        """
        if not self.started_at:
            return None
        
        end_time = self.completed_at or datetime.now(timezone.utc)
        return (end_time - self.started_at).total_seconds()
    
    def get_tags_dict(self) -> dict:
        """
        Get tags as a dictionary.
        
        Returns:
            Tags dictionary
        """
        if not self.tags:
            return {}
        
        try:
            import json
            return json.loads(self.tags)
        except (json.JSONDecodeError, TypeError):
            return {}
    
    def set_tags_dict(self, tags_dict: dict):
        """
        Set tags from a dictionary.
        
        Args:
            tags_dict: Tags dictionary
        """
        import json
        self.tags = json.dumps(tags_dict)
    
    def get_user_data_dict(self) -> dict:
        """
        Get user data as a dictionary.
        
        Returns:
            User data dictionary
        """
        if not self.user_data:
            return {}
        
        try:
            import json
            return json.loads(self.user_data)
        except (json.JSONDecodeError, TypeError):
            return {}
    
    def set_user_data_dict(self, user_data_dict: dict):
        """
        Set user data from a dictionary.
        
        Args:
            user_data_dict: User data dictionary
        """
        import json
        self.user_data = json.dumps(user_data_dict)


# Indexes for better performance
Index('idx_ami_conversions_user', AMIConversion.user_id)
Index('idx_ami_conversions_status', AMIConversion.status)
Index('idx_ami_conversions_aws_credential', AMIConversion.aws_credential_id)
Index('idx_ami_conversions_docker_image', AMIConversion.docker_image_id)
Index('idx_ami_conversions_created_at', AMIConversion.created_at)