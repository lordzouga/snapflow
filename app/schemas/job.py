"""
Background job-related Pydantic schemas.
"""

from typing import Optional, Dict, Any, List
from pydantic import BaseModel, Field
import re
from enum import Enum


class JobStatus(str, Enum):
    """Job status enumeration."""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class JobType(str, Enum):
    """Job type enumeration."""
    DOCKER_PARSE = "docker_parse"
    AMI_CONVERSION = "ami_conversion"
    MARKETPLACE_CREATE = "marketplace_create"
    MARKETPLACE_SUBMIT = "marketplace_submit"


class BackgroundJobCreate(BaseModel):
    """Schema for creating a background job."""
    
    job_type: JobType = Field(..., description="Type of the job")
    resource_id: str = Field(..., description="ID of the resource associated with the job")
    priority: int = Field(default=0, description="Job priority (higher numbers = higher priority)")
    max_retries: int = Field(default=3, description="Maximum number of retries")
    timeout_seconds: int = Field(default=3600, description="Job timeout in seconds")
    metadata: Optional[Dict[str, Any]] = Field(None, description="Additional job metadata")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "job_type": "ami_conversion",
                "resource_id": "123e4567-e89b-12d3-a456-426614174000",
                "priority": 0,
                "max_retries": 3,
                "timeout_seconds": 3600,
                "metadata": {
                    "region": "us-east-1",
                    "instance_type": "t3.micro"
                }
            }
        }
    }


class BackgroundJobUpdate(BaseModel):
    """Schema for updating a background job."""
    
    priority: Optional[int] = Field(None, description="Job priority")
    max_retries: Optional[int] = Field(None, description="Maximum number of retries")
    timeout_seconds: Optional[int] = Field(None, description="Job timeout in seconds")
    metadata: Optional[Dict[str, Any]] = Field(None, description="Additional job metadata")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "priority": 1,
                "max_retries": 5
            }
        }
    }


class BackgroundJobResponse(BaseModel):
    """Schema for background job response."""
    
    id: str
    job_type: JobType
    resource_id: str
    status: JobStatus
    priority: int
    max_retries: int
    current_retries: int
    timeout_seconds: int
    progress_percentage: int
    current_step: Optional[str] = None
    result: Optional[Dict[str, Any]] = None
    error_message: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    created_at: str
    updated_at: str
    
    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "example": {
                "id": "123e4567-e89b-12d3-a456-426614174000",
                "job_type": "ami_conversion",
                "resource_id": "456e7890-e89b-12d3-a456-426614174001",
                "status": "running",
                "priority": 0,
                "max_retries": 3,
                "current_retries": 0,
                "timeout_seconds": 3600,
                "progress_percentage": 50,
                "current_step": "Creating AMI from instance",
                "result": None,
                "error_message": None,
                "metadata": {
                    "region": "us-east-1",
                    "instance_type": "t3.micro"
                },
                "started_at": "2023-01-01T12:00:00Z",
                "completed_at": None,
                "created_at": "2023-01-01T00:00:00Z",
                "updated_at": "2023-01-01T12:30:00Z"
            }
        }
    }


class BackgroundJobList(BaseModel):
    """Schema for background job list response."""
    
    jobs: List[BackgroundJobResponse]
    total: int
    page: int
    size: int
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "jobs": [
                    {
                        "id": "123e4567-e89b-12d3-a456-426614174000",
                        "job_type": "ami_conversion",
                        "resource_id": "456e7890-e89b-12d3-a456-426614174001",
                        "status": "running",
                        "progress_percentage": 50,
                        "created_at": "2023-01-01T00:00:00Z"
                    }
                ],
                "total": 1,
                "page": 1,
                "size": 20
            }
        }
    }


class JobProgress(BaseModel):
    """Schema for job progress updates."""
    
    job_id: str
    status: JobStatus
    progress_percentage: int = Field(..., ge=0, le=100)
    current_step: Optional[str] = None
    message: Optional[str] = None
    result: Optional[Dict[str, Any]] = None
    error_message: Optional[str] = None
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "job_id": "123e4567-e89b-12d3-a456-426614174000",
                "status": "running",
                "progress_percentage": 60,
                "current_step": "Creating AMI from instance",
                "message": "Creating AMI from EC2 instance"
            }
        }
    }


class JobCancelRequest(BaseModel):
    """Schema for cancelling a job."""
    
    reason: Optional[str] = Field(None, description="Reason for cancellation")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "reason": "User requested cancellation"
            }
        }
    }


class JobRetryRequest(BaseModel):
    """Schema for retrying a failed job."""
    
    reset_progress: bool = Field(default=True, description="Whether to reset progress")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "reset_progress": True
            }
        }
    }


class JobLogEntry(BaseModel):
    """Schema for job log entry."""
    
    job_id: str
    timestamp: str
    level: str
    message: str
    details: Optional[Dict[str, Any]] = None
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "job_id": "123e4567-e89b-12d3-a456-426614174000",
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


class JobLogList(BaseModel):
    """Schema for job log list response."""
    
    logs: List[JobLogEntry]
    total: int
    page: int
    size: int
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "logs": [
                    {
                        "job_id": "123e4567-e89b-12d3-a456-426614174000",
                        "timestamp": "2023-01-01T12:05:00Z",
                        "level": "INFO",
                        "message": "Launching EC2 instance"
                    }
                ],
                "total": 1,
                "page": 1,
                "size": 20
            }
        }
    }


class JobQueueStats(BaseModel):
    """Schema for job queue statistics."""
    
    pending: int = Field(..., description="Number of pending jobs")
    running: int = Field(..., description="Number of running jobs")
    completed: int = Field(..., description="Number of completed jobs")
    failed: int = Field(..., description="Number of failed jobs")
    cancelled: int = Field(..., description="Number of cancelled jobs")
    total: int = Field(..., description="Total number of jobs")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "pending": 5,
                "running": 3,
                "completed": 20,
                "failed": 2,
                "cancelled": 1,
                "total": 31
            }
        }
    }


class JobQueueStatsByType(BaseModel):
    """Schema for job queue statistics by type."""
    
    job_type: JobType
    stats: JobQueueStats
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "job_type": "ami_conversion",
                "stats": {
                    "pending": 2,
                    "running": 1,
                    "completed": 10,
                    "failed": 1,
                    "cancelled": 0,
                    "total": 14
                }
            }
        }
    }


class JobWorkerStatus(BaseModel):
    """Schema for job worker status."""
    
    worker_id: str
    status: str
    current_job_id: Optional[str] = None
    jobs_processed: int
    last_activity: str
    uptime_seconds: int
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "worker_id": "worker-1",
                "status": "idle",
                "current_job_id": None,
                "jobs_processed": 15,
                "last_activity": "2023-01-01T12:30:00Z",
                "uptime_seconds": 3600
            }
        }
    }


class JobWorkerList(BaseModel):
    """Schema for job worker list response."""
    
    workers: List[JobWorkerStatus]
    total: int
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "workers": [
                    {
                        "worker_id": "worker-1",
                        "status": "idle",
                        "jobs_processed": 15,
                        "uptime_seconds": 3600
                    }
                ],
                "total": 1
            }
        }
    }