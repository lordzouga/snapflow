"""
Docker images API endpoints.
"""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_db_from_request
from app.services.docker_service import DockerService
from app.schemas.docker import (
    DockerImageParseRequest,
    DockerImageResponse,
    DockerImageUpdate,
    DockerImageList,
    SupportedRegistries
)
from app.dependencies import (
    get_current_active_verified_user,
    get_pagination_params,
    get_search_params,
    get_client_info
)
from app.core.exceptions import (
    ValidationError,
    NotFoundError,
    LLMError
)
from app.core.logging import get_logger

logger = get_logger(__name__)
router = APIRouter()


@router.post("/parse", response_model=DockerImageResponse, status_code=status.HTTP_201_CREATED)
async def parse_registry_page(
    parse_request: DockerImageParseRequest,
    request: Request,
    db: AsyncSession = Depends(get_db_from_request),
    current_user: dict = Depends(get_current_active_verified_user)
):
    """
    Parse a Docker registry page using LLM.
    
    - **registry_url**: URL of the Docker registry page
    - **llm_provider**: LLM provider to use for parsing (optional)
    
    Returns the parsed Docker image information.
    """
    try:
        client_info = get_client_info(request)
        docker_service = DockerService(db)
        
        result = await docker_service.parse_registry_page(
            user_id=current_user["id"],
            registry_url=parse_request.registry_url,
            llm_provider=parse_request.llm_provider,
            client_ip=client_info.get("ip")
        )
        
        logger.info(
            f"Docker registry page parsed successfully",
            extra={
                "user_id": current_user["id"],
                "image_id": result["id"],
                "image_name": result["image_name"],
                "image_tag": result["image_tag"],
                "registry_url": parse_request.registry_url,
                "llm_provider": result["llm_provider"],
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
    except LLMError as e:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(e)
        )
    except Exception as e:
        logger.error(
            f"Failed to parse Docker registry page: {str(e)}",
            extra={
                "user_id": current_user["id"],
                "registry_url": parse_request.registry_url,
                "request_id": getattr(request.state, "request_id", None)
            }
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to parse Docker registry page"
        )


@router.get("/", response_model=DockerImageList)
async def list_images(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    search: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db_from_request),
    current_user: dict = Depends(get_current_active_verified_user)
):
    """
    List all Docker images for the current user.
    
    - **page**: Page number (default: 1)
    - **size**: Page size (default: 20, max: 100)
    - **search**: Search query for image names or descriptions
    
    Returns a paginated list of Docker images.
    """
    try:
        docker_service = DockerService(db)
        
        result = await docker_service.get_images(
            user_id=current_user["id"],
            page=page,
            size=size,
            search=search
        )
        
        return result
        
    except Exception as e:
        logger.error(
            f"Failed to list Docker images: {str(e)}",
            extra={
                "user_id": current_user["id"],
                "request_id": getattr(request.state, "request_id", None)
            }
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve Docker images"
        )


@router.get("/llm-providers")
async def get_llm_providers(
    request: Request,
    current_user: dict = Depends(get_current_active_verified_user)
):
    """
    Get list of supported LLM providers.
    
    Returns supported LLM providers information.
    """
    try:
        from app.services.llm_service import llm_service
        
        providers = []
        for provider_name in llm_service.get_available_providers():
            providers.append({
                "name": provider_name,
                "display_name": provider_name.title(),
                "description": f"LLM provider: {provider_name.title()}"
            })
        
        return {"providers": providers}
        
    except Exception as e:
        logger.error(
            f"Failed to get LLM providers: {str(e)}",
            extra={
                "request_id": getattr(request.state, "request_id", None)
            }
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve LLM providers"
        )


@router.get("/registries/supported", response_model=SupportedRegistries)
async def get_supported_registries(
    request: Request,
    db: AsyncSession = Depends(get_db_from_request),
    current_user: dict = Depends(get_current_active_verified_user)
):
    """
    Get list of supported Docker registries.
    
    Returns supported registries information.
    """
    try:
        docker_service = DockerService(db)
        
        result = await docker_service.get_supported_registries()
        
        return result
        
    except Exception as e:
        logger.error(
            f"Failed to get supported registries: {str(e)}",
            extra={
                "request_id": getattr(request.state, "request_id", None)
            }
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve supported registries"
        )


@router.get("/{image_id}", response_model=DockerImageResponse)
async def get_image(
    image_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db_from_request),
    current_user: dict = Depends(get_current_active_verified_user)
):
    """
    Get a specific Docker image.
    
    - **image_id**: Docker image ID
    
    Returns the Docker image details.
    """
    try:
        docker_service = DockerService(db)
        
        result = await docker_service.get_image(
            user_id=current_user["id"],
            image_id=image_id
        )
        
        return result
        
    except NotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )
    except Exception as e:
        logger.error(
            f"Failed to get Docker image: {str(e)}",
            extra={
                "user_id": current_user["id"],
                "image_id": image_id,
                "request_id": getattr(request.state, "request_id", None)
            }
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve Docker image"
        )


@router.put("/{image_id}", response_model=DockerImageResponse)
async def update_image(
    image_id: str,
    update_data: DockerImageUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db_from_request),
    current_user: dict = Depends(get_current_active_verified_user)
):
    """
    Update a Docker image record.
    
    - **image_id**: Docker image ID
    - **name**: Updated name (optional)
    - **description**: Updated description (optional)
    
    Returns the updated Docker image.
    """
    try:
        client_info = get_client_info(request)
        docker_service = DockerService(db)
        
        result = await docker_service.update_image(
            user_id=current_user["id"],
            image_id=image_id,
            update_data=update_data,
            client_ip=client_info.get("ip")
        )
        
        logger.info(
            f"Docker image updated successfully",
            extra={
                "user_id": current_user["id"],
                "image_id": image_id,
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
            f"Failed to update Docker image: {str(e)}",
            extra={
                "user_id": current_user["id"],
                "image_id": image_id,
                "request_id": getattr(request.state, "request_id", None)
            }
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update Docker image"
        )


@router.delete("/{image_id}")
async def delete_image(
    image_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db_from_request),
    current_user: dict = Depends(get_current_active_verified_user)
):
    """
    Delete a Docker image.
    
    - **image_id**: Docker image ID
    
    Returns deletion status.
    """
    try:
        client_info = get_client_info(request)
        docker_service = DockerService(db)
        
        result = await docker_service.delete_image(
            user_id=current_user["id"],
            image_id=image_id,
            client_ip=client_info.get("ip")
        )
        
        logger.info(
            f"Docker image deleted successfully",
            extra={
                "user_id": current_user["id"],
                "image_id": image_id,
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
            f"Failed to delete Docker image: {str(e)}",
            extra={
                "user_id": current_user["id"],
                "image_id": image_id,
                "request_id": getattr(request.state, "request_id", None)
            }
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete Docker image"
        )


@router.post("/{image_id}/reparse", response_model=DockerImageResponse)
async def reparse_image(
    image_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db_from_request),
    current_user: dict = Depends(get_current_active_verified_user),
    llm_provider: Optional[str] = Query(None)
):
    """
    Re-parse a Docker image using LLM.
    
    - **image_id**: Docker image ID
    - **llm_provider**: LLM provider to use for re-parsing (optional)
    
    Returns the updated Docker image.
    """
    try:
        client_info = get_client_info(request)
        docker_service = DockerService(db)
        
        result = await docker_service.reparse_image(
            user_id=current_user["id"],
            image_id=image_id,
            llm_provider=llm_provider,
            client_ip=client_info.get("ip")
        )
        
        logger.info(
            f"Docker image re-parsed successfully",
            extra={
                "user_id": current_user["id"],
                "image_id": image_id,
                "llm_provider": result["llm_provider"],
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
    except LLMError as e:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(e)
        )
    except Exception as e:
        logger.error(
            f"Failed to re-parse Docker image: {str(e)}",
            extra={
                "user_id": current_user["id"],
                "image_id": image_id,
                "request_id": getattr(request.state, "request_id", None)
            }
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to re-parse Docker image"
        )


@router.get("/{image_id}/progress")
async def get_parse_progress(
    image_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db_from_request),
    current_user: dict = Depends(get_current_active_verified_user)
):
    """
    Get parse progress for a Docker image.
    
    - **image_id**: Docker image ID
    
    Returns the parse progress information.
    """
    try:
        import uuid
        try:
            user_uuid = uuid.UUID(current_user["id"])
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Invalid user ID format"
            )
        
        docker_service = DockerService(db)
        
        # Get the image first
        image = await docker_service._get_image_by_id(image_id)
        if not image or image.user_id != user_uuid:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Docker image not found"
            )
        
        # Return mock progress data since real progress tracking isn't implemented
        return {
            "image_id": image_id,
            "status": "completed",
            "progress_percentage": 100,
            "current_step": "parsing_complete",
            "started_at": image.created_at.isoformat(),
            "estimated_completion": image.updated_at.isoformat()
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            f"Failed to get parse progress: {str(e)}",
            extra={
                "user_id": current_user["id"],
                "image_id": image_id,
                "request_id": getattr(request.state, "request_id", None)
            }
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve parse progress"
        )