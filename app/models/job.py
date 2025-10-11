"""
Background job-related database models.
"""

from sqlalchemy import Column, String, Text, Integer, ForeignKey, DateTime, Index
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship
from datetime import datetime, timezone

from .base import BaseModel


class BackgroundJob(BaseModel):
    """
    Background job model for tracking long-running tasks.
    """
    __tablename__ = "background_jobs"
    
    user_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    
    job_type = Column(
        String(100),
        nullable=False,
        index=True
    )
    
    job_data = Column(
        JSONB,
        nullable=False
    )
    
    status = Column(
        String(50),
        nullable=False,
        default="pending",  # pending, running, completed, failed, cancelled
        index=True
    )
    
    progress_percentage = Column(
        Integer,
        nullable=False,
        default=0
    )
    
    current_step = Column(
        String(200),
        nullable=True
    )
    
    total_steps = Column(
        Integer,
        nullable=False,
        default=1
    )
    
    result = Column(
        JSONB,
        nullable=True
    )
    
    error_message = Column(
        Text,
        nullable=True
    )
    
    error_details = Column(
        JSONB,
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
    
    retry_count = Column(
        Integer,
        nullable=False,
        default=0
    )
    
    max_retries = Column(
        Integer,
        nullable=False,
        default=3
    )
    
    next_retry_at = Column(
        DateTime(timezone=True),
        nullable=True
    )
    
    priority = Column(
        Integer,
        nullable=False,
        default=5  # 1-10, where 1 is highest priority
    )
    
    timeout_seconds = Column(
        Integer,
        nullable=True
    )
    
    # Relationships
    user = relationship(
        "User",
        back_populates="background_jobs"
    )
    
    logs = relationship(
        "JobLog",
        back_populates="job",
        cascade="all, delete-orphan"
    )
    
    def __repr__(self):
        return f"<BackgroundJob(id={self.id}, user_id={self.user_id}, type={self.job_type}, status={self.status})>"
    
    def is_pending(self) -> bool:
        """
        Check if job is pending.
        
        Returns:
            True if job is pending
        """
        return self.status == "pending"
    
    def is_running(self) -> bool:
        """
        Check if job is running.
        
        Returns:
            True if job is running
        """
        return self.status == "running"
    
    def is_completed(self) -> bool:
        """
        Check if job is completed.
        
        Returns:
            True if job is completed
        """
        return self.status == "completed"
    
    def is_failed(self) -> bool:
        """
        Check if job has failed.
        
        Returns:
            True if job has failed
        """
        return self.status == "failed"
    
    def is_cancelled(self) -> bool:
        """
        Check if job is cancelled.
        
        Returns:
            True if job is cancelled
        """
        return self.status == "cancelled"
    
    def can_be_retried(self) -> bool:
        """
        Check if job can be retried.
        
        Returns:
            True if job can be retried
        """
        return (
            self.is_failed() and 
            self.retry_count < self.max_retries and
            (self.next_retry_at is None or self.next_retry_at <= datetime.now(timezone.utc))
        )
    
    def can_be_cancelled(self) -> bool:
        """
        Check if job can be cancelled.
        
        Returns:
            True if job can be cancelled
        """
        return self.status in ["pending", "running"]
    
    def start_job(self):
        """Mark job as started."""
        self.status = "running"
        self.started_at = datetime.now(timezone.utc)
        self.progress_percentage = 0
        self.current_step = "Starting job"
    
    def update_progress(self, percentage: int, step: str = None):
        """
        Update job progress.
        
        Args:
            percentage: Progress percentage (0-100)
            step: Current step description
        """
        self.progress_percentage = max(0, min(100, percentage))
        if step:
            self.current_step = step
    
    def complete_job(self, result_data: dict = None):
        """
        Mark job as completed.
        
        Args:
            result_data: Job result data
        """
        self.status = "completed"
        self.completed_at = datetime.now(timezone.utc)
        self.progress_percentage = 100
        self.current_step = "Completed"
        if result_data:
            self.result = result_data
    
    def fail_job(self, error_message: str, error_details: dict = None):
        """
        Mark job as failed.
        
        Args:
            error_message: Error message
            error_details: Detailed error information
        """
        self.status = "failed"
        self.completed_at = datetime.now(timezone.utc)
        self.error_message = error_message
        if error_details:
            self.error_details = error_details
        
        # Schedule retry if possible
        if self.can_be_retried():
            self.schedule_retry()
    
    def cancel_job(self):
        """Mark job as cancelled."""
        self.status = "cancelled"
        self.completed_at = datetime.now(timezone.utc)
        self.current_step = "Cancelled"
    
    def schedule_retry(self):
        """Schedule a retry for the job."""
        import math
        from datetime import timedelta
        
        self.retry_count += 1
        
        # Exponential backoff with jitter
        base_delay = 60  # 1 minute base delay
        exponential_delay = base_delay * (2 ** (self.retry_count - 1))
        jitter = exponential_delay * 0.1 * (0.5 - hash(str(self.id)) % 100 / 100)
        
        retry_delay = timedelta(seconds=exponential_delay + jitter)
        self.next_retry_at = datetime.now(timezone.utc) + retry_delay
        self.status = "pending"
        self.error_message = f"Retry {self.retry_count}/{self.max_retries} scheduled"
    
    def get_duration(self) -> float:
        """
        Get job duration in seconds.
        
        Returns:
            Duration in seconds, or None if not started/completed
        """
        if not self.started_at:
            return None
        
        end_time = self.completed_at or datetime.now(timezone.utc)
        return (end_time - self.started_at).total_seconds()
    
    def get_time_until_retry(self) -> float:
        """
        Get time until next retry in seconds.
        
        Returns:
            Seconds until retry, or None if no retry scheduled
        """
        if not self.next_retry_at:
            return None
        
        return (self.next_retry_at - datetime.now(timezone.utc)).total_seconds()
    
    def is_timeout_reached(self) -> bool:
        """
        Check if job timeout has been reached.
        
        Returns:
            True if timeout reached
        """
        if not self.timeout_seconds or not self.started_at:
            return False
        
        elapsed = (datetime.now(timezone.utc) - self.started_at).total_seconds()
        return elapsed > self.timeout_seconds
    
    def get_job_data_field(self, field_path: str, default=None):
        """
        Get a field from job data using dot notation.
        
        Args:
            field_path: Path to the field (e.g., "conversion_id")
            default: Default value if field not found
            
        Returns:
            Field value or default
        """
        if not self.job_data:
            return default
        
        keys = field_path.split(".")
        current = self.job_data
        
        try:
            for key in keys:
                current = current[key]
            return current
        except (KeyError, TypeError):
            return default
    
    def set_job_data_field(self, field_path: str, value):
        """
        Set a field in job data using dot notation.
        
        Args:
            field_path: Path to the field (e.g., "conversion_id")
            value: Value to set
        """
        if not self.job_data:
            self.job_data = {}
        
        keys = field_path.split(".")
        current = self.job_data
        
        # Navigate to the parent of the target field
        for key in keys[:-1]:
            if key not in current:
                current[key] = {}
            current = current[key]
        
        # Set the target field
        current[keys[-1]] = value
    
    def get_result_field(self, field_path: str, default=None):
        """
        Get a field from result using dot notation.
        
        Args:
            field_path: Path to the field (e.g., "ami_id")
            default: Default value if field not found
            
        Returns:
            Field value or default
        """
        if not self.result:
            return default
        
        keys = field_path.split(".")
        current = self.result
        
        try:
            for key in keys:
                current = current[key]
            return current
        except (KeyError, TypeError):
            return default


class JobLog(BaseModel):
    """
    Job log model for tracking job execution logs.
    """
    __tablename__ = "job_logs"
    
    job_id = Column(
        UUID(as_uuid=True),
        ForeignKey("background_jobs.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    
    timestamp = Column(
        DateTime(timezone=True),
        nullable=False,
        default=datetime.utcnow
    )
    
    level = Column(
        String(20),
        nullable=False,
        index=True
    )
    
    message = Column(
        Text,
        nullable=False
    )
    
    details = Column(
        JSONB,
        nullable=True
    )
    
    # Relationships
    job = relationship(
        "BackgroundJob",
        back_populates="logs"
    )
    
    def __repr__(self):
        return f"<JobLog(id={self.id}, job_id={self.job_id}, level={self.level}, timestamp={self.timestamp})>"


# Indexes for better performance
Index('idx_background_jobs_user', BackgroundJob.user_id)
Index('idx_background_jobs_type_status', BackgroundJob.job_type, BackgroundJob.status)
Index('idx_background_jobs_priority', BackgroundJob.priority)
Index('idx_background_jobs_next_retry', BackgroundJob.next_retry_at)
Index('idx_background_jobs_created_at', BackgroundJob.created_at)
Index('idx_background_jobs_job_data', BackgroundJob.job_data, postgresql_using='gin')
Index('idx_job_logs_job', JobLog.job_id)
Index('idx_job_logs_timestamp', JobLog.timestamp)
Index('idx_job_logs_level', JobLog.level)