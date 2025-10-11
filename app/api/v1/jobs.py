"""
Background jobs API endpoints.
"""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
import asyncio
from sse_starlette.sse import EventSourceResponse

from app.dependencies import get_db_from_request
from app.services.job_service import JobService
from app.schemas.job import (
    BackgroundJobCreate,
    BackgroundJobUpdate,
    BackgroundJobResponse,
    BackgroundJobList,
    JobCancelRequest,
    JobRetryRequest,
    JobLogList,
    JobQueueStats,
    JobStatus,
    JobType
)
from app.dependencies import (
    get_current_active_verified_user,
    get_pagination_params,
    get_client_info
)
from app.core.exceptions import (
    ValidationError,
    NotFoundError,
    JobError
)
from app.core.logging import get_logger
from app.core.sse import sse_manager, generate_sse_events

logger = get_logger(__name__)
router = APIRouter()


@router.post("/", response_model=BackgroundJobResponse, status_code=status.HTTP_201_CREATED)
async def create_job(
    job_data: BackgroundJobCreate,
    request: Request,
    db: AsyncSession = Depends(get_db_from_request),
    current_user: dict = Depends(get_current_active_verified_user)
):
    """
    Create a new background job.
    
    - **job_type**: Type of the job (docker_parse, ami_conversion, marketplace_create, marketplace_submit)
    - **resource_id**: ID of the resource associated with the job
    - **priority**: Job priority (higher numbers = higher priority)
    - **max_retries**: Maximum number of retries
    - **timeout_seconds**: Job timeout in seconds
    - **metadata**: Additional job metadata
    
    Returns the created job.
    """
    try:
        client_info = get_client_info(request)
        job_service = JobService(db)
        
        result = await job_service.create_job(
            user_id=current_user["id"],
            job_data=job_data,
            client_ip=client_info.get("ip")
        )
        
        logger.info(
            f"Background job created successfully",
            extra={
                "user_id": current_user["id"],
                "job_id": result["id"],
                "job_type": result["job_type"],
                "client_ip": client_info.get("ip"),
                "request_id": client_info.get("request_id")
            }
        )
        
        return result
        
    except ValidationError as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(e)
        )
    except Exception as e:
        logger.error(
            f"Failed to create background job: {str(e)}",
            extra={
                "user_id": current_user["id"],
                "request_id": getattr(request.state, "request_id", None)
            }
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create background job"
        )


@router.get("/", response_model=BackgroundJobList)
async def list_jobs(
    job_type: Optional[JobType] = Query(None, description="Filter by job type"),
    status: Optional[JobStatus] = Query(None, description="Filter by status"),
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db_from_request),
    current_user: dict = Depends(get_current_active_verified_user)
):
    """
    List all background jobs for the current user.
    
    - **job_type**: Filter by job type
    - **status**: Filter by status
    - **page**: Page number (default: 1)
    - **size**: Page size (default: 20, max: 100)
    
    Returns a paginated list of jobs.
    """
    try:
        job_service = JobService(db)
        
        result = await job_service.get_jobs(
            user_id=current_user["id"],
            job_type=job_type,
            status=status,
            page=page,
            size=size
        )
        
        return result
        
    except Exception as e:
        logger.error(
            f"Failed to list background jobs: {str(e)}",
            extra={
                "user_id": current_user["id"],
                "request_id": getattr(request.state, "request_id", None)
            }
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve background jobs"
        )


@router.get("/stream")
async def stream_job_updates(
    request: Request,
    current_user: dict = Depends(get_current_active_verified_user)
):
    """
    Stream real-time job updates using Server-Sent Events.
    
    This endpoint provides a persistent connection to receive real-time updates for:
    - Job progress changes
    - Job status updates
    - Job completion
    - Job log entries
    
    Connect to this endpoint and listen for events to get live updates without polling.
    
    Returns:
        Server-Sent Events stream
    """
    try:
        user_id = current_user["id"]
        
        # Create a queue for this connection
        queue = asyncio.Queue()
        
        # Connect to SSE manager
        connection_id = await sse_manager.connect(user_id, queue, request)
        
        logger.info(
            f"SSE stream started for user {user_id}",
            extra={
                "user_id": user_id,
                "connection_id": connection_id,
                "client_ip": request.client.host
            }
        )
        
        # Return SSE response
        return EventSourceResponse(
            generate_sse_events(user_id, queue),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "Access-Control-Allow-Origin": "*",
                "Access-Control-Allow-Headers": "Cache-Control",
            }
        )
        
    except Exception as e:
        logger.error(
            f"Failed to create SSE stream: {str(e)}",
            extra={
                "user_id": current_user.get("id"),
                "request_id": getattr(request.state, "request_id", None)
            }
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create real-time stream"
        )


@router.get("/{job_id}", response_model=BackgroundJobResponse)
async def get_job(
    job_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db_from_request),
    current_user: dict = Depends(get_current_active_verified_user)
):
    """
    Get a specific background job.
    
    - **job_id**: Job ID
    
    Returns the job details.
    """
    try:
        job_service = JobService(db)
        
        result = await job_service.get_job(
            user_id=current_user["id"],
            job_id=job_id
        )
        
        return result
        
    except NotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )
    except Exception as e:
        logger.error(
            f"Failed to get background job: {str(e)}",
            extra={
                "user_id": current_user["id"],
                "job_id": job_id,
                "request_id": getattr(request.state, "request_id", None)
            }
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve background job"
        )


@router.put("/{job_id}", response_model=BackgroundJobResponse)
async def update_job(
    job_id: str,
    update_data: BackgroundJobUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db_from_request),
    current_user: dict = Depends(get_current_active_verified_user)
):
    """
    Update a background job.
    
    - **job_id**: Job ID
    - **priority**: Updated priority (optional)
    - **max_retries**: Updated max retries (optional)
    - **timeout_seconds**: Updated timeout (optional)
    - **metadata**: Updated metadata (optional)
    
    Returns the updated job.
    """
    try:
        client_info = get_client_info(request)
        job_service = JobService(db)
        
        result = await job_service.update_job(
            user_id=current_user["id"],
            job_id=job_id,
            update_data=update_data,
            client_ip=client_info.get("ip")
        )
        
        logger.info(
            f"Background job updated successfully",
            extra={
                "user_id": current_user["id"],
                "job_id": job_id,
                "client_ip": client_info.get("ip"),
                "request_id": client_info.get("request_id")
            }
        )
        
        return result
        
    except NotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )
    except ValidationError as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(e)
        )
    except Exception as e:
        logger.error(
            f"Failed to update background job: {str(e)}",
            extra={
                "user_id": current_user["id"],
                "job_id": job_id,
                "request_id": getattr(request.state, "request_id", None)
            }
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update background job"
        )


@router.post("/{job_id}/cancel")
async def cancel_job(
    job_id: str,
    cancel_data: JobCancelRequest,
    request: Request,
    db: AsyncSession = Depends(get_db_from_request),
    current_user: dict = Depends(get_current_active_verified_user)
):
    """
    Cancel a background job.
    
    - **job_id**: Job ID
    - **reason**: Reason for cancellation (optional)
    
    Returns cancellation status.
    """
    try:
        client_info = get_client_info(request)
        job_service = JobService(db)
        
        result = await job_service.cancel_job(
            user_id=current_user["id"],
            job_id=job_id,
            cancel_data=cancel_data,
            client_ip=client_info.get("ip")
        )
        
        logger.info(
            f"Background job cancelled successfully",
            extra={
                "user_id": current_user["id"],
                "job_id": job_id,
                "client_ip": client_info.get("ip"),
                "request_id": client_info.get("request_id")
            }
        )
        
        return result
        
    except NotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )
    except ValidationError as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(e)
        )
    except Exception as e:
        logger.error(
            f"Failed to cancel background job: {str(e)}",
            extra={
                "user_id": current_user["id"],
                "job_id": job_id,
                "request_id": getattr(request.state, "request_id", None)
            }
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to cancel background job"
        )


@router.post("/{job_id}/retry")
async def retry_job(
    job_id: str,
    retry_data: JobRetryRequest,
    request: Request,
    db: AsyncSession = Depends(get_db_from_request),
    current_user: dict = Depends(get_current_active_verified_user)
):
    """
    Retry a failed background job.
    
    - **job_id**: Job ID
    - **reset_progress**: Whether to reset progress (default: true)
    
    Returns retry status.
    """
    try:
        client_info = get_client_info(request)
        job_service = JobService(db)
        
        result = await job_service.retry_job(
            user_id=current_user["id"],
            job_id=job_id,
            retry_data=retry_data,
            client_ip=client_info.get("ip")
        )
        
        logger.info(
            f"Background job retry initiated successfully",
            extra={
                "user_id": current_user["id"],
                "job_id": job_id,
                "client_ip": client_info.get("ip"),
                "request_id": client_info.get("request_id")
            }
        )
        
        return result
        
    except NotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )
    except ValidationError as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(e)
        )
    except Exception as e:
        logger.error(
            f"Failed to retry background job: {str(e)}",
            extra={
                "user_id": current_user["id"],
                "job_id": job_id,
                "request_id": getattr(request.state, "request_id", None)
            }
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retry background job"
        )


@router.get("/{job_id}/logs", response_model=JobLogList)
async def get_job_logs(
    job_id: str,
    request: Request,
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db_from_request),
    current_user: dict = Depends(get_current_active_verified_user)
):
    """
    Get logs for a background job.
    
    - **job_id**: Job ID
    - **page**: Page number (default: 1)
    - **size**: Page size (default: 20, max: 100)
    
    Returns a paginated list of job logs.
    """
    try:
        job_service = JobService(db)
        
        result = await job_service.get_job_logs(
            user_id=current_user["id"],
            job_id=job_id,
            page=page,
            size=size
        )
        
        return result
        
    except NotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )
    except Exception as e:
        logger.error(
            f"Failed to get job logs: {str(e)}",
            extra={
                "user_id": current_user["id"],
                "job_id": job_id,
                "request_id": getattr(request.state, "request_id", None)
            }
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve job logs"
        )


@router.get("/queue/stats", response_model=JobQueueStats)
async def get_queue_stats(
    request: Request,
    db: AsyncSession = Depends(get_db_from_request),
    current_user: dict = Depends(get_current_active_verified_user)
):
    """
    Get job queue statistics for the current user.
    
    Returns queue statistics.
    """
    try:
        job_service = JobService(db)
        
        result = await job_service.get_queue_stats(
            user_id=current_user["id"]
        )
        
        return result
        
    except Exception as e:
        logger.error(
            f"Failed to get queue stats: {str(e)}",
            extra={
                "user_id": current_user["id"],
                "request_id": getattr(request.state, "request_id", None)
            }
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve queue stats"
        )