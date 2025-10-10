"""
AMI conversions API endpoints.
"""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_db_from_request
from app.services.conversion_service import ConversionService
from app.schemas.conversion import (
    AMIConversionCreate,
    AMIConversionUpdate,
    AMIConversionResponse,
    AMIConversionList,
    BaseAMIOptions,
    BaseAMIResponse,
    InstanceTypeList
)
from app.dependencies import (
    get_current_active_verified_user,
    get_pagination_params,
    get_client_info
)
from app.core.exceptions import (
    ValidationError,
    NotFoundError,
    ConversionError
)
from app.core.logging import get_logger

logger = get_logger(__name__)
router = APIRouter()


@router.post("/", response_model=AMIConversionResponse, status_code=status.HTTP_201_CREATED)
async def create_conversion(
    conversion_data: AMIConversionCreate,
    request: Request,
    db: AsyncSession = Depends(get_db_from_request),
    current_user: dict = Depends(get_current_active_verified_user)
):
    """
    Create a new AMI conversion.
    
    - **docker_image_id**: ID of the Docker image to convert
    - **aws_credential_id**: ID of the AWS credentials to use
    - **conversion_name**: Name for the conversion
    - **base_ami_id**: Base AMI ID to use (optional)
    - **instance_type**: EC2 instance type (default: t3.micro)
    - **region**: AWS region (default: us-east-1)
    - **availability_zone**: Availability zone (optional)
    - **subnet_id**: Subnet ID (optional)
    - **security_group_id**: Security group ID (optional)
    - **key_pair_name**: EC2 key pair name (optional)
    - **tags**: Tags for the AMI (optional)
    - **user_data**: User data script (optional)
    
    Returns the created conversion.
    """
    try:
        client_info = get_client_info(request)
        conversion_service = ConversionService(db)
        
        result = await conversion_service.create_conversion(
            user_id=current_user["id"],
            conversion_data=conversion_data,
            client_ip=client_info.get("ip")
        )
        
        logger.info(
            f"AMI conversion created successfully",
            extra={
                "user_id": current_user["id"],
                "conversion_id": result["id"],
                "conversion_name": result["conversion_name"],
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
    except NotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )
    except Exception as e:
        logger.error(
            f"Failed to create AMI conversion: {str(e)}",
            extra={
                "user_id": current_user["id"],
                "request_id": getattr(request.state, "request_id", None)
            }
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create AMI conversion"
        )


@router.get("/", response_model=AMIConversionList)
async def list_conversions(
    request: Request,
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db_from_request),
    current_user: dict = Depends(get_current_active_verified_user)
):
    """
    List all AMI conversions for the current user.
    
    - **page**: Page number (default: 1)
    - **size**: Page size (default: 20, max: 100)
    
    Returns a paginated list of conversions.
    """
    try:
        conversion_service = ConversionService(db)
        
        result = await conversion_service.get_conversions(
            user_id=current_user["id"],
            page=page,
            size=size
        )
        
        return result
        
    except Exception as e:
        logger.error(
            f"Failed to list AMI conversions: {str(e)}",
            extra={
                "user_id": current_user["id"],
                "request_id": getattr(request.state, "request_id", None)
            }
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve AMI conversions"
        )


@router.post("/base-ami-options", response_model=dict)
async def get_base_ami_options(
    options: BaseAMIOptions,
    request: Request,
    db: AsyncSession = Depends(get_db_from_request),
    current_user: dict = Depends(get_current_active_verified_user)
):
    """
    Get base AMI options for a given OS and region.
    
    - **os_type**: Operating system type (linux/windows)
    - **os_version**: Operating system version
    - **architecture**: Architecture (default: x86_64)
    - **region**: AWS region (default: us-east-1)
    
    Returns base AMI options.
    """
    try:
        conversion_service = ConversionService(db)
        
        result = await conversion_service.get_base_ami_options(options)
        
        return result
        
    except ValidationError as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(e)
        )
    except Exception as e:
        logger.error(
            f"Failed to get base AMI options: {str(e)}",
            extra={
                "user_id": current_user["id"],
                "request_id": getattr(request.state, "request_id", None)
            }
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve base AMI options"
        )


@router.get("/instance-types", response_model=InstanceTypeList)
async def get_instance_types(
    request: Request,
    region: str = Query("us-east-1"),
    db: AsyncSession = Depends(get_db_from_request),
    current_user: dict = Depends(get_current_active_verified_user)
):
    """
    Get available EC2 instance types.
    
    - **region**: AWS region (default: us-east-1)
    
    Returns available instance types.
    """
    try:
        conversion_service = ConversionService(db)
        
        result = await conversion_service.get_instance_types(region=region)
        
        return result
        
    except Exception as e:
        logger.error(
            f"Failed to get instance types: {str(e)}",
            extra={
                "user_id": current_user["id"],
                "request_id": getattr(request.state, "request_id", None)
            }
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve instance types"
        )


@router.get("/{conversion_id}", response_model=AMIConversionResponse)
async def get_conversion(
    conversion_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db_from_request),
    current_user: dict = Depends(get_current_active_verified_user)
):
    """
    Get a specific AMI conversion.
    
    - **conversion_id**: Conversion ID
    
    Returns the conversion details.
    """
    try:
        conversion_service = ConversionService(db)
        
        result = await conversion_service.get_conversion(
            user_id=current_user["id"],
            conversion_id=conversion_id
        )
        
        return result
        
    except NotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )
    except Exception as e:
        logger.error(
            f"Failed to get AMI conversion: {str(e)}",
            extra={
                "user_id": current_user["id"],
                "conversion_id": conversion_id,
                "request_id": getattr(request.state, "request_id", None)
            }
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve AMI conversion"
        )


@router.put("/{conversion_id}", response_model=AMIConversionResponse)
async def update_conversion(
    conversion_id: str,
    update_data: AMIConversionUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db_from_request),
    current_user: dict = Depends(get_current_active_verified_user)
):
    """
    Update an AMI conversion.
    
    - **conversion_id**: Conversion ID
    - **conversion_name**: Updated name (optional)
    - **description**: Updated description (optional)
    
    Returns the updated conversion.
    """
    try:
        client_info = get_client_info(request)
        conversion_service = ConversionService(db)
        
        result = await conversion_service.update_conversion(
            user_id=current_user["id"],
            conversion_id=conversion_id,
            update_data=update_data,
            client_ip=client_info.get("ip")
        )
        
        logger.info(
            f"AMI conversion updated successfully",
            extra={
                "user_id": current_user["id"],
                "conversion_id": conversion_id,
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
            f"Failed to update AMI conversion: {str(e)}",
            extra={
                "user_id": current_user["id"],
                "conversion_id": conversion_id,
                "request_id": getattr(request.state, "request_id", None)
            }
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update AMI conversion"
        )


@router.post("/{conversion_id}/cancel")
async def cancel_conversion(
    conversion_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db_from_request),
    current_user: dict = Depends(get_current_active_verified_user)
):
    """
    Cancel an AMI conversion.
    
    - **conversion_id**: Conversion ID
    
    Returns cancellation status.
    """
    try:
        client_info = get_client_info(request)
        conversion_service = ConversionService(db)
        
        result = await conversion_service.cancel_conversion(
            user_id=current_user["id"],
            conversion_id=conversion_id,
            client_ip=client_info.get("ip")
        )
        
        logger.info(
            f"AMI conversion cancelled successfully",
            extra={
                "user_id": current_user["id"],
                "conversion_id": conversion_id,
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
            f"Failed to cancel AMI conversion: {str(e)}",
            extra={
                "user_id": current_user["id"],
                "conversion_id": conversion_id,
                "request_id": getattr(request.state, "request_id", None)
            }
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to cancel AMI conversion"
        )