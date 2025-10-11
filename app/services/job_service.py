"""
Background job service for managing long-running tasks.
"""

import json
import uuid
import asyncio
import time
from typing import Dict, Any, Optional, List, Callable
from datetime import datetime, timedelta, timezone
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, or_, func
from enum import Enum

from app.models.job import BackgroundJob, JobLog
from app.schemas.job import (
    BackgroundJobCreate,
    BackgroundJobUpdate,
    JobStatus,
    JobType,
    JobProgress,
    JobCancelRequest,
    JobRetryRequest
)
from app.core.exceptions import (
    ValidationError,
    NotFoundError,
    JobError
)
from app.core.logging import get_logger, AuditLogger
from app.core.sse import sse_manager

logger = get_logger(__name__)


class JobProcessor:
    """
    Base class for job processors.
    """
    
    def __init__(self, db: AsyncSession):
        self.db = db
        self._cancelled_jobs = set()  # Track cancelled jobs
    
    async def process(self, job_id: str, metadata: Dict[str, Any] = None) -> Dict[str, Any]:
        """
        Process a job.
        
        Args:
            job_id: Job ID
            metadata: Job metadata
            
        Returns:
            Job result
        """
        raise NotImplementedError("Subclasses must implement process method")
    
    async def update_progress(self, job_id: str, progress: int, step: str = None, message: str = None):
        """
        Update job progress and broadcast via SSE.
        
        Args:
            job_id: Job ID
            progress: Progress percentage (0-100)
            step: Current step description
            message: Progress message
            
        Raises:
            JobError: If job is cancelled or update fails
        """
        try:
            # Check if job is cancelled
            if job_id in self._cancelled_jobs:
                raise JobError("Job has been cancelled")
            
            # Get job
            job = await self._get_job_by_id(job_id)
            if not job:
                raise JobError(f"Job {job_id} not found")
            
            # Update progress within a transaction
            from app.database import DatabaseTransaction
            async with DatabaseTransaction(self.db):
                job.progress_percentage = max(0, min(100, progress))
                if step:
                    job.current_step = step
                if message:
                    job.job_data = job.job_data or {}
                    job.job_data["progress_message"] = message
            
            # Broadcast progress update via SSE
            await sse_manager.broadcast_job_progress(
                user_id=job.user_id,
                job_id=job_id,
                progress=progress,
                step=step,
                message=message
            )
            
        except JobError:
            # Re-raise JobError without logging as error
            raise
        except Exception as e:
            logger.error(f"Failed to update job progress: {str(e)}")
            raise JobError(f"Failed to update job progress: {str(e)}")
    
    async def log(self, job_id: str, level: str, message: str, details: Dict[str, Any] = None):
        """
        Log a message for a job and broadcast via SSE.
        
        Args:
            job_id: Job ID
            level: Log level
            message: Log message
            details: Additional details
        """
        try:
            # Get job for user_id
            job = await self._get_job_by_id(job_id)
            if not job:
                logger.error(f"Job {job_id} not found")
                return
            
            # Create log entry within a transaction
            from app.database import DatabaseTransaction
            async with DatabaseTransaction(self.db):
                log_entry = JobLog(
                    job_id=job_id,
                    timestamp=datetime.now(timezone.utc),
                    level=level,
                    message=message,
                    details=details
                )
                self.db.add(log_entry)
            
            # Broadcast log entry via SSE
            await sse_manager.broadcast_job_log(
                user_id=job.user_id,
                job_id=job_id,
                level=level,
                message=message
            )
            
        except Exception as e:
            logger.error(f"Failed to create job log: {str(e)}")
    
    async def cancel_job(self, job_id: str):
        """
        Mark a job as cancelled.
        
        Args:
            job_id: Job ID
        """
        try:
            # Add to cancelled set
            self._cancelled_jobs.add(job_id)
            
            # Get job for broadcasting
            job = await self._get_job_by_id(job_id)
            if job:
                await sse_manager.broadcast_job_status(
                    user_id=job.user_id,
                    job_id=job_id,
                    status="cancelled",
                    error_message="Job was cancelled by user"
                )
            
            logger.info(f"Job {job_id} marked as cancelled")
            
        except Exception as e:
            logger.error(f"Failed to cancel job {job_id}: {str(e)}")
    
    def is_job_cancelled(self, job_id: str) -> bool:
        """
        Check if a job is cancelled.
        
        Args:
            job_id: Job ID
            
        Returns:
            True if job is cancelled
        """
        return job_id in self._cancelled_jobs
    
    # Helper methods
    
    async def _get_job_by_id(self, job_id: str) -> Optional[BackgroundJob]:
        """Get job by ID."""
        import uuid
        try:
            # Convert string to UUID for comparison
            job_uuid = uuid.UUID(job_id) if isinstance(job_id, str) else job_id
            
            result = await self.db.execute(
                select(BackgroundJob).where(BackgroundJob.id == job_uuid)
            )
            return result.scalar_one_or_none()
        except (ValueError, AttributeError):
            # Invalid UUID format
            return None


class DockerParseJobProcessor(JobProcessor):
    """
    Job processor for Docker image parsing.
    """
    
    async def process(self, job_id: str, metadata: Dict[str, Any] = None) -> Dict[str, Any]:
        """
        Process a Docker image parsing job.
        
        Args:
            job_id: Job ID
            metadata: Job metadata
            
        Returns:
            Job result
        """
        try:
            # Get Docker image ID from metadata
            docker_image_id = metadata.get("docker_image_id")
            if not docker_image_id:
                raise JobError("Docker image ID not found in job metadata")
            
            # Import here to avoid circular imports
            from app.services.docker_service import DockerService
            from app.services.llm_service import LLMService
            
            # Get Docker image
            docker_service = DockerService(self.db)
            docker_image = await docker_service.get_docker_image_by_id(docker_image_id)
            if not docker_image:
                raise JobError(f"Docker image {docker_image_id} not found")
            
            # Update progress
            await self.update_progress(job_id, 10, "Initializing LLM service")
            
            # Get LLM service
            llm_service = LLMService()
            provider = metadata.get("llm_provider", "openrouter")
            
            # Update progress
            await self.update_progress(job_id, 30, "Fetching Docker registry page")
            
            # Parse Docker registry page
            await self.log(job_id, "INFO", f"Parsing Docker registry page: {docker_image.registry_url}")
            
            parsed_data = await llm_service.parse_docker_registry_page(
                url=docker_image.registry_url,
                provider=provider
            )
            
            # Update progress
            await self.update_progress(job_id, 70, "Updating Docker image")
            
            # Update Docker image with parsed data
            docker_service.update_docker_image_from_parse(docker_image_id, parsed_data)
            
            # Update progress
            await self.update_progress(job_id, 100, "Completed")
            
            await self.log(job_id, "INFO", "Docker image parsing completed successfully")
            
            return {
                "docker_image_id": docker_image_id,
                "parsed_data": parsed_data
            }
            
        except Exception as e:
            await self.log(job_id, "ERROR", f"Docker image parsing failed: {str(e)}")
            raise JobError(f"Docker image parsing failed: {str(e)}")


class AMIConversionJobProcessor(JobProcessor):
    """
    Job processor for AMI conversions.
    """
    
    async def process(self, job_id: str, metadata: Dict[str, Any] = None) -> Dict[str, Any]:
        """
        Process an AMI conversion job.
        
        Args:
            job_id: Job ID
            metadata: Job metadata
            
        Returns:
            Job result
        """
        try:
            # Get conversion ID from metadata
            conversion_id = metadata.get("conversion_id")
            if not conversion_id:
                raise JobError("Conversion ID not found in job metadata")
            
            # Import here to avoid circular imports
            from app.services.conversion_service import ConversionService
            
            # Get conversion service
            conversion_service = ConversionService(self.db)
            
            # Run conversion steps
            await self.log(job_id, "INFO", f"Starting AMI conversion: {conversion_id}")
            
            # Get conversion
            conversion = await conversion_service._get_conversion_by_id(conversion_id)
            if not conversion:
                raise JobError(f"Conversion {conversion_id} not found")
            
            # Get Docker image and AWS credential
            docker_image = await conversion_service._get_docker_image_by_id(
                conversion.user_id, conversion.docker_image_id
            )
            aws_credential = await conversion_service._get_aws_credential_by_id(
                conversion.user_id, conversion.aws_credential_id
            )
            
            # Run conversion steps
            await conversion_service._run_conversion_steps(conversion, docker_image, aws_credential)
            
            await self.log(job_id, "INFO", "AMI conversion completed successfully")
            
            return {
                "conversion_id": conversion_id,
                "ami_id": conversion.ami_id
            }
            
        except Exception as e:
            await self.log(job_id, "ERROR", f"AMI conversion failed: {str(e)}")
            raise JobError(f"AMI conversion failed: {str(e)}")


class MarketplaceCreateJobProcessor(JobProcessor):
    """
    Job processor for Marketplace product creation.
    """
    
    async def process(self, job_id: str, metadata: Dict[str, Any] = None) -> Dict[str, Any]:
        """
        Process a Marketplace product creation job.
        
        Args:
            job_id: Job ID
            metadata: Job metadata
            
        Returns:
            Job result
        """
        try:
            # Get product ID from metadata
            product_id = metadata.get("product_id")
            if not product_id:
                raise JobError("Product ID not found in job metadata")
            
            # Import here to avoid circular imports
            from app.services.marketplace_service import MarketplaceService
            
            # Get Marketplace service
            marketplace_service = MarketplaceService(self.db)
            
            # Get product
            product = await marketplace_service._get_product_by_id(product_id)
            if not product:
                raise JobError(f"Product {product_id} not found")
            
            # Get AMI conversion and AWS credential
            ami_conversion = await marketplace_service._get_ami_conversion_by_id(
                product.user_id, product.ami_conversion_id
            )
            aws_credential = await marketplace_service._get_aws_credential_by_id(
                product.user_id, ami_conversion.aws_credential_id
            )
            
            # Create Marketplace product
            await self.log(job_id, "INFO", f"Creating Marketplace product: {product_id}")
            
            marketplace_product_id = await marketplace_service._create_marketplace_product(
                product, ami_conversion, aws_credential
            )
            
            # Update product with Marketplace product ID
            product.product_id = marketplace_product_id
            # Let the middleware handle the transaction
            
            await self.log(job_id, "INFO", "Marketplace product creation completed successfully")
            
            return {
                "product_id": product_id,
                "marketplace_product_id": marketplace_product_id
            }
            
        except Exception as e:
            await self.log(job_id, "ERROR", f"Marketplace product creation failed: {str(e)}")
            raise JobError(f"Marketplace product creation failed: {str(e)}")


class MarketplaceSubmitJobProcessor(JobProcessor):
    """
    Job processor for Marketplace product submission.
    """
    
    async def process(self, job_id: str, metadata: Dict[str, Any] = None) -> Dict[str, Any]:
        """
        Process a Marketplace product submission job.
        
        Args:
            job_id: Job ID
            metadata: Job metadata
            
        Returns:
            Job result
        """
        try:
            # Get product ID from metadata
            product_id = metadata.get("product_id")
            if not product_id:
                raise JobError("Product ID not found in job metadata")
            
            # Import here to avoid circular imports
            from app.services.marketplace_service import MarketplaceService
            
            # Get Marketplace service
            marketplace_service = MarketplaceService(self.db)
            
            # Get product
            product = await marketplace_service._get_product_by_id(product_id)
            if not product:
                raise JobError(f"Product {product_id} not found")
            
            # Submit product
            await self.log(job_id, "INFO", f"Submitting Marketplace product: {product_id}")
            
            await marketplace_service._submit_marketplace_product(product)
            
            # Update status
            product.status = "submitted"
            # Let the middleware handle the transaction
            
            await self.log(job_id, "INFO", "Marketplace product submission completed successfully")
            
            return {
                "product_id": product_id,
                "status": "submitted"
            }
            
        except Exception as e:
            await self.log(job_id, "ERROR", f"Marketplace product submission failed: {str(e)}")
            raise JobError(f"Marketplace product submission failed: {str(e)}")


class JobService:
    """
    Service for managing background jobs.
    """
    
    def __init__(self, db: AsyncSession):
        self.db = db
        self._processors = {
            JobType.DOCKER_PARSE: DockerParseJobProcessor,
            JobType.AMI_CONVERSION: AMIConversionJobProcessor,
            JobType.MARKETPLACE_CREATE: MarketplaceCreateJobProcessor,
            JobType.MARKETPLACE_SUBMIT: MarketplaceSubmitJobProcessor
        }
        self._running_jobs = {}  # Track running jobs
    
    async def create_job(
        self,
        user_id: str,
        job_data: BackgroundJobCreate,
        client_ip: str = None
    ) -> Dict[str, Any]:
        """
        Create a new background job.
        
        Args:
            user_id: User ID
            job_data: Job data
            client_ip: Client IP address
            
        Returns:
            Created job data
            
        Raises:
            ValidationError: If validation fails
        """
        try:
            # Create job
            # Store resource_id in job_data
            job_data_dict = job_data.metadata or {}
            job_data_dict["resource_id"] = job_data.resource_id
            
            job = BackgroundJob(
                user_id=user_id,
                job_type=job_data.job_type,
                job_data=job_data_dict,
                status=JobStatus.PENDING,
                priority=job_data.priority,
                max_retries=job_data.max_retries,
                retry_count=0,
                timeout_seconds=job_data.timeout_seconds,
                progress_percentage=0
            )
            
            self.db.add(job)
            # Let the middleware handle the transaction
            await self.db.flush()
            await self.db.refresh(job)
            
            # Log the creation
            AuditLogger.log_action(
                user_id=user_id,
                action="background_job_created",
                resource_type="background_job",
                resource_id=str(job.id),
                details={
                    "job_type": job_data.job_type,
                    "resource_id": job_data.resource_id
                },
                client_ip=client_ip
            )
            
            # Start the job in the background
            asyncio.create_task(
                self._run_job_background(str(job.id))
            )
            
            return self._job_to_dict(job)
            
        except Exception as e:
            # Let the middleware handle the transaction
            logger.error(f"Failed to create background job: {str(e)}")
            raise ValidationError("Failed to create background job")
    
    async def get_jobs(
        self,
        user_id: str,
        job_type: Optional[JobType] = None,
        status: Optional[JobStatus] = None,
        page: int = 1,
        size: int = 20
    ) -> Dict[str, Any]:
        """
        Get all background jobs for a user.
        
        Args:
            user_id: User ID
            job_type: Filter by job type
            status: Filter by status
            page: Page number
            size: Page size
            
        Returns:
            List of jobs
        """
        try:
            # Calculate offset
            offset = (page - 1) * size
            
            # Convert user_id to UUID for comparison
            import uuid
            user_uuid = uuid.UUID(user_id) if isinstance(user_id, str) else user_id
            
            # Build query
            query = select(BackgroundJob).where(BackgroundJob.user_id == user_uuid)
            
            if job_type:
                query = query.where(BackgroundJob.job_type == job_type)
            
            if status:
                query = query.where(BackgroundJob.status == status)
            
            # Get jobs
            query = query.order_by(BackgroundJob.created_at.desc()).offset(offset).limit(size)
            result = await self.db.execute(query)
            jobs = result.scalars().all()
            
            # Get total count
            count_query = select(func.count(BackgroundJob.id)).where(BackgroundJob.user_id == user_uuid)
            
            if job_type:
                count_query = count_query.where(BackgroundJob.job_type == job_type)
            
            if status:
                count_query = count_query.where(BackgroundJob.status == status)
            
            count_result = await self.db.execute(count_query)
            total = count_result.scalar()
            
            return {
                "jobs": [self._job_to_dict(job) for job in jobs],
                "total": total,
                "page": page,
                "size": size
            }
            
        except Exception as e:
            logger.error(f"Failed to get background jobs: {str(e)}")
            raise ValidationError("Failed to retrieve background jobs")
    
    async def get_job(
        self,
        user_id: str,
        job_id: str
    ) -> Dict[str, Any]:
        """
        Get a specific background job.
        
        Args:
            user_id: User ID
            job_id: Job ID
            
        Returns:
            Job data
            
        Raises:
            NotFoundError: If job not found
        """
        try:
            job = await self._get_job_by_id(job_id)
            
            if not job:
                raise NotFoundError("Background job not found")
            
            # Convert user_id to UUID for comparison
            import uuid
            user_uuid = uuid.UUID(user_id) if isinstance(user_id, str) else user_id
            
            if job.user_id != user_uuid:
                raise NotFoundError("Background job not found")
            
            return self._job_to_dict(job)
            
        except NotFoundError:
            raise
        except Exception as e:
            logger.error(f"Failed to get background job: {str(e)}")
            raise ValidationError("Failed to retrieve background job")
    
    async def update_job(
        self,
        user_id: str,
        job_id: str,
        update_data: BackgroundJobUpdate,
        client_ip: str = None
    ) -> Dict[str, Any]:
        """
        Update a background job.
        
        Args:
            user_id: User ID
            job_id: Job ID
            update_data: Update data
            client_ip: Client IP address
            
        Returns:
            Updated job data
            
        Raises:
            NotFoundError: If job not found
            ValidationError: If job is running
        """
        try:
            job = await self._get_job_by_id(job_id)
            if not job:
                raise NotFoundError("Background job not found")
            
            # Convert user_id to UUID for comparison
            import uuid
            user_uuid = uuid.UUID(user_id) if isinstance(user_id, str) else user_id
            
            if job.user_id != user_uuid:
                raise NotFoundError("Background job not found")
            
            # Cannot update running jobs
            if job.status == JobStatus.RUNNING:
                raise ValidationError("Cannot update a running job")
            
            # Update fields
            update_dict = update_data.dict(exclude_unset=True)
            for field, value in update_dict.items():
                setattr(job, field, value)
            
            # Let the middleware handle the transaction
            await self.db.flush()
            await self.db.refresh(job)
            
            # Log the update
            AuditLogger.log_action(
                user_id=user_id,
                action="background_job_updated",
                resource_type="background_job",
                resource_id=job_id,
                details={"job_type": job.job_type},
                client_ip=client_ip
            )
            
            return self._job_to_dict(job)
            
        except (NotFoundError, ValidationError):
            raise
        except Exception as e:
            # Let the middleware handle the transaction
            logger.error(f"Failed to update background job: {str(e)}")
            raise ValidationError("Failed to update background job")
    
    async def cancel_job(
        self,
        user_id: str,
        job_id: str,
        cancel_data: JobCancelRequest,
        client_ip: str = None
    ) -> Dict[str, Any]:
        """
        Cancel a background job.
        
        Args:
            user_id: User ID
            job_id: Job ID
            cancel_data: Cancel data
            client_ip: Client IP address
            
        Returns:
            Cancellation response
            
        Raises:
            NotFoundError: If job not found
            ValidationError: If job cannot be cancelled
        """
        try:
            job = await self._get_job_by_id(job_id)
            if not job:
                raise NotFoundError("Background job not found")
            
            # Convert user_id to UUID for comparison
            import uuid
            user_uuid = uuid.UUID(user_id) if isinstance(user_id, str) else user_id
            
            if job.user_id != user_uuid:
                raise NotFoundError("Background job not found")
            
            # Check if job can be cancelled
            if job.status not in [JobStatus.PENDING, JobStatus.RUNNING]:
                raise ValidationError("Job cannot be cancelled")
            
            # Store original status to check if job was running
            was_running = job.status == JobStatus.RUNNING
            
            # Cancel the job
            job.status = JobStatus.CANCELLED
            job.completed_at = datetime.now(timezone.utc)
            
            # Add cancellation reason to job_data
            if cancel_data.reason:
                job.job_data = job.job_data or {}
                job.job_data["cancellation_reason"] = cancel_data.reason
            
            # Let the middleware handle the transaction
            
            # If job was running, signal cancellation to processor
            if was_running:
                # Get processor and cancel the job
                processor_class = self._processors.get(job.job_type)
                if processor_class:
                    processor = processor_class(self.db)
                    await processor.cancel_job(str(job.id))
            
            # Log the cancellation
            AuditLogger.log_action(
                user_id=user_id,
                action="background_job_cancelled",
                resource_type="background_job",
                resource_id=job_id,
                details={"job_type": job.job_type},
                client_ip=client_ip
            )
            
            return {
                "message": "Background job cancelled successfully",
                "job_id": job_id,
                "status": "cancelling"
            }
            
        except (NotFoundError, ValidationError):
            raise
        except Exception as e:
            # Let the middleware handle the transaction
            logger.error(f"Failed to cancel background job: {str(e)}")
            raise ValidationError("Failed to cancel background job")
    
    async def retry_job(
        self,
        user_id: str,
        job_id: str,
        retry_data: JobRetryRequest,
        client_ip: str = None
    ) -> Dict[str, Any]:
        """
        Retry a failed background job.
        
        Args:
            user_id: User ID
            job_id: Job ID
            retry_data: Retry data
            client_ip: Client IP address
            
        Returns:
            Retry response
            
        Raises:
            NotFoundError: If job not found
            ValidationError: If job cannot be retried
        """
        try:
            job = await self._get_job_by_id(job_id)
            if not job:
                raise NotFoundError("Background job not found")
            
            # Convert user_id to UUID for comparison
            import uuid
            user_uuid = uuid.UUID(user_id) if isinstance(user_id, str) else user_id
            
            if job.user_id != user_uuid:
                raise NotFoundError("Background job not found")
            
            # Check if job can be retried
            if job.status != JobStatus.FAILED:
                raise ValidationError("Only failed jobs can be retried")
            
            if job.retry_count >= job.max_retries:
                raise ValidationError("Job has reached maximum number of retries")
            
            # Reset job status
            job.status = JobStatus.PENDING
            job.retry_count += 1
            job.error_message = None
            
            if retry_data.reset_progress:
                job.progress_percentage = 0
                job.current_step = None
            
            # Let the middleware handle the transaction
            
            # Log the retry
            AuditLogger.log_action(
                user_id=user_id,
                action="background_job_retried",
                resource_type="background_job",
                resource_id=job_id,
                details={"job_type": job.job_type},
                client_ip=client_ip
            )
            
            # Start the job in the background
            asyncio.create_task(
                self._run_job_background(job_id)
            )
            
            return {"message": "Background job retry initiated successfully"}
            
        except (NotFoundError, ValidationError):
            raise
        except Exception as e:
            # Let the middleware handle the transaction
            logger.error(f"Failed to retry background job: {str(e)}")
            raise ValidationError("Failed to retry background job")
    
    async def get_job_logs(
        self,
        user_id: str,
        job_id: str,
        page: int = 1,
        size: int = 20
    ) -> Dict[str, Any]:
        """
        Get logs for a background job.
        
        Args:
            user_id: User ID
            job_id: Job ID
            page: Page number
            size: Page size
            
        Returns:
            List of job logs
            
        Raises:
            NotFoundError: If job not found
        """
        try:
            # Check if job exists and belongs to user
            job = await self._get_job_by_id(job_id)
            if not job:
                raise NotFoundError("Background job not found")
            
            # Convert user_id to UUID for comparison
            import uuid
            user_uuid = uuid.UUID(user_id) if isinstance(user_id, str) else user_id
            
            if job.user_id != user_uuid:
                raise NotFoundError("Background job not found")
            
            # Calculate offset
            offset = (page - 1) * size
            
            # Get logs
            result = await self.db.execute(
                select(JobLog)
                .where(JobLog.job_id == job_id)
                .order_by(JobLog.timestamp.desc())
                .offset(offset)
                .limit(size)
            )
            logs = result.scalars().all()
            
            # Get total count
            count_result = await self.db.execute(
                select(func.count(JobLog.id)).where(JobLog.job_id == job_id)
            )
            total = count_result.scalar()
            
            return {
                "logs": [self._log_to_dict(log) for log in logs],
                "total": total,
                "page": page,
                "size": size
            }
            
        except NotFoundError:
            raise
        except Exception as e:
            logger.error(f"Failed to get job logs: {str(e)}")
            raise ValidationError("Failed to retrieve job logs")
    
    async def get_queue_stats(
        self,
        user_id: str
    ) -> Dict[str, Any]:
        """
        Get job queue statistics for a user.
        
        Args:
            user_id: User ID
            
        Returns:
            Queue statistics
        """
        try:
            # Get counts by status
            # Convert user_id to UUID for comparison
            import uuid
            user_uuid = uuid.UUID(user_id) if isinstance(user_id, str) else user_id
            
            result = await self.db.execute(
                select(
                    BackgroundJob.status,
                    func.count(BackgroundJob.id).label("count")
                )
                .where(BackgroundJob.user_id == user_uuid)
                .group_by(BackgroundJob.status)
            )
            status_counts = {row.status: row.count for row in result}
            
            # Get counts by type
            result = await self.db.execute(
                select(
                    BackgroundJob.job_type,
                    func.count(BackgroundJob.id).label("count")
                )
                .where(BackgroundJob.user_id == user_uuid)
                .group_by(BackgroundJob.job_type)
            )
            type_counts = {row.job_type: row.count for row in result}
            
            # Calculate total
            total = sum(status_counts.values())
            
            # Build stats by type
            stats_by_type = []
            for job_type in JobType:
                type_count = type_counts.get(job_type, 0)
                
                # Get status counts for this type
                type_status_result = await self.db.execute(
                    select(
                        BackgroundJob.status,
                        func.count(BackgroundJob.id).label("count")
                    )
                    .where(and_(
                        BackgroundJob.user_id == user_uuid,
                        BackgroundJob.job_type == job_type
                    ))
                    .group_by(BackgroundJob.status)
                )
                type_status_counts = {row.status: row.count for row in type_status_result}
                
                stats_by_type.append({
                    "job_type": job_type,
                    "stats": {
                        "pending": type_status_counts.get(JobStatus.PENDING, 0),
                        "running": type_status_counts.get(JobStatus.RUNNING, 0),
                        "completed": type_status_counts.get(JobStatus.COMPLETED, 0),
                        "failed": type_status_counts.get(JobStatus.FAILED, 0),
                        "cancelled": type_status_counts.get(JobStatus.CANCELLED, 0),
                        "total": type_count
                    }
                })
            
            return {
                "pending": status_counts.get(JobStatus.PENDING, 0),
                "running": status_counts.get(JobStatus.RUNNING, 0),
                "completed": status_counts.get(JobStatus.COMPLETED, 0),
                "failed": status_counts.get(JobStatus.FAILED, 0),
                "cancelled": status_counts.get(JobStatus.CANCELLED, 0),
                "total": total,
                "by_type": stats_by_type
            }
            
        except Exception as e:
            logger.error(f"Failed to get queue stats: {str(e)}")
            raise ValidationError("Failed to retrieve queue stats")
    
    async def _run_job_background(self, job_id: str):
        """
        Run a job in the background within a transaction.
        
        Args:
            job_id: Job ID
        """
        # Create a new database session for background processing
        from app.database import AsyncSessionLocal, DatabaseTransaction
        
        async with AsyncSessionLocal() as db:
            try:
                # Check if job is already running
                if job_id in self._running_jobs:
                    logger.warning(f"Job {job_id} is already running")
                    return
                
                # Mark as running
                self._running_jobs[job_id] = True
                
                # Get job
                result = await db.execute(
                    select(BackgroundJob).where(BackgroundJob.id == job_id)
                )
                job = result.scalar_one_or_none()
                
                if not job:
                    logger.error(f"Job {job_id} not found")
                    return
                
                # Check if job can be run
                if job.status != JobStatus.PENDING:
                    logger.warning(f"Job {job_id} is not in pending status")
                    return
                
                # Start the job within a transaction
                async with DatabaseTransaction(db):
                    job.status = JobStatus.RUNNING
                    job.started_at = datetime.now(timezone.utc)
                
                # Broadcast status change
                await sse_manager.broadcast_job_status(
                    user_id=job.user_id,
                    job_id=job_id,
                    status="running"
                )
                
                # Get processor
                processor_class = self._processors.get(job.job_type)
                if not processor_class:
                    raise JobError(f"No processor found for job type: {job.job_type}")
                
                processor = processor_class(db)
                
                # Create initial log entry
                await processor.log(job_id, "INFO", f"Starting job: {job.job_type}")
                
                # Process the job
                try:
                    # Set timeout
                    timeout = job.timeout_seconds
                    
                    # Run the job with timeout
                    result = await asyncio.wait_for(
                        processor.process(job_id, job.job_data),
                        timeout=timeout
                    )
                    
                    # Mark as completed within a transaction
                    async with DatabaseTransaction(db):
                        job.status = JobStatus.COMPLETED
                        job.completed_at = datetime.now(timezone.utc)
                        job.progress_percentage = 100
                        job.current_step = "Completed"
                        job.result = result
                    
                    await processor.log(job_id, "INFO", "Job completed successfully")
                    
                    # Broadcast completion
                    await sse_manager.broadcast_job_completed(
                        user_id=job.user_id,
                        job_id=job_id,
                        result=result
                    )
                    
                except asyncio.TimeoutError:
                    # Mark as failed due to timeout within a transaction
                    async with DatabaseTransaction(db):
                        job.status = JobStatus.FAILED
                        job.completed_at = datetime.now(timezone.utc)
                        job.error_message = "Job timed out"
                    
                    await processor.log(job_id, "ERROR", "Job timed out")
                    
                    # Broadcast failure
                    await sse_manager.broadcast_job_status(
                        user_id=job.user_id,
                        job_id=job_id,
                        status="failed",
                        error_message="Job timed out"
                    )
                    
                except Exception as e:
                    # Mark as failed within a transaction
                    async with DatabaseTransaction(db):
                        job.status = JobStatus.FAILED
                        job.completed_at = datetime.now(timezone.utc)
                        job.error_message = str(e)
                    
                    await processor.log(job_id, "ERROR", f"Job failed: {str(e)}")
                    
                    # Broadcast failure
                    await sse_manager.broadcast_job_status(
                        user_id=job.user_id,
                        job_id=job_id,
                        status="failed",
                        error_message=str(e)
                    )
                    
                    # Check if job can be retried
                    if job.retry_count < job.max_retries:
                        async with DatabaseTransaction(db):
                            job.status = JobStatus.PENDING
                            job.error_message = f"Job failed, will retry: {str(e)}"
                        
                        await processor.log(job_id, "INFO", f"Job will be retried: {job.retry_count + 1}/{job.max_retries}")
                        
                        # Schedule retry
                        asyncio.create_task(
                            self._schedule_job_retry(job_id)
                        )
                
            except Exception as e:
                logger.error(f"Background job failed: {str(e)}")
                
                # Mark as failed within a transaction
                try:
                    result = await db.execute(
                        select(BackgroundJob).where(BackgroundJob.id == job_id)
                    )
                    job = result.scalar_one_or_none()
                    
                    if job:
                        async with DatabaseTransaction(db):
                            job.status = JobStatus.FAILED
                            job.completed_at = datetime.now(timezone.utc)
                            job.error_message = str(e)
                except Exception as db_error:
                    logger.error(f"Failed to update job status: {str(db_error)}")
            finally:
                # Clean up
                if job_id in self._running_jobs:
                    del self._running_jobs[job_id]
    
    async def _schedule_job_retry(self, job_id: str):
        """
        Schedule a job retry with exponential backoff.
        
        Args:
            job_id: Job ID
        """
        # Create a new database session for retry scheduling
        from app.database import AsyncSessionLocal
        
        async with AsyncSessionLocal() as db:
            try:
                # Get job
                result = await db.execute(
                    select(BackgroundJob).where(BackgroundJob.id == job_id)
                )
                job = result.scalar_one_or_none()
                
                if not job:
                    logger.error(f"Job {job_id} not found")
                    return
                
                # Calculate retry delay (exponential backoff)
                base_delay = 60  # 1 minute
                max_delay = 3600  # 1 hour
                delay = min(base_delay * (2 ** job.retry_count), max_delay)
                
                logger.info(f"Scheduling job retry for {job_id} in {delay} seconds")
                
                # Wait for delay
                await asyncio.sleep(delay)
                
                # Run the job
                await self._run_job_background(job_id)
                
            except Exception as e:
                logger.error(f"Failed to schedule job retry: {str(e)}")
    
    # Helper methods
    
    async def _get_job_by_id(self, job_id: str) -> Optional[BackgroundJob]:
        """Get job by ID."""
        import uuid
        try:
            # Convert string to UUID for comparison
            job_uuid = uuid.UUID(job_id) if isinstance(job_id, str) else job_id
            
            result = await self.db.execute(
                select(BackgroundJob).where(BackgroundJob.id == job_uuid)
            )
            return result.scalar_one_or_none()
        except (ValueError, AttributeError):
            # Invalid UUID format
            return None
    
    def _job_to_dict(self, job: BackgroundJob) -> Dict[str, Any]:
        """Convert job to dictionary."""
        return {
            "id": str(job.id),
            "job_type": job.job_type,
            "resource_id": job.job_data.get("resource_id") if job.job_data else None,
            "status": job.status,
            "priority": job.priority,
            "max_retries": job.max_retries,
            "current_retries": job.retry_count,
            "timeout_seconds": job.timeout_seconds,
            "progress_percentage": job.progress_percentage,
            "current_step": job.current_step,
            "result": job.result,
            "error_message": job.error_message,
            "metadata": job.job_data,
            "started_at": job.started_at.isoformat() if job.started_at else None,
            "completed_at": job.completed_at.isoformat() if job.completed_at else None,
            "created_at": job.created_at.isoformat(),
            "updated_at": job.updated_at.isoformat()
        }
    
    def _log_to_dict(self, log: JobLog) -> Dict[str, Any]:
        """Convert log to dictionary."""
        return {
            "job_id": str(log.job_id),
            "timestamp": log.timestamp.isoformat(),
            "level": log.level,
            "message": log.message,
            "details": log.details
        }


# Global job service instance
job_service = JobService