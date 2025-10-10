"""
AWS credentials API endpoints.
"""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_db_from_request
from app.services.aws_service import AWSService
from app.schemas.aws import (
    AWSCredentialCreate,
    AWSCredentialUpdate,
    AWSCredentialResponse,
    AWSCredentialTest,
    AWSCredentialTestResponse,
    AWSCredentialList
)
from app.dependencies import (
    get_current_active_verified_user,
    get_pagination_params,
    get_client_info
)
from app.core.exceptions import (
    ValidationError,
    NotFoundError,
    ConflictError,
    AWSError
)
from app.core.logging import get_logger

logger = get_logger(__name__)
router = APIRouter()


@router.post("/", response_model=AWSCredentialResponse, status_code=status.HTTP_201_CREATED)
async def create_credential(
    credential_data: AWSCredentialCreate,
    request: Request,
    db: AsyncSession = Depends(get_db_from_request),
    current_user: dict = Depends(get_current_active_verified_user)
):
    """
    Create a new AWS credential.
    
    - **name**: Unique name for the credential
    - **aws_access_key_id**: AWS access key ID
    - **aws_secret_access_key**: AWS secret access key
    - **aws_region**: AWS region (default: us-east-1)
    - **aws_session_token**: Optional AWS session token
    - **description**: Optional description
    - **is_default**: Whether this is the default credential
    
    Returns the created credential.
    """
    try:
        client_info = get_client_info(request)
        aws_service = AWSService(db)
        
        result = await aws_service.create_credential(
            user_id=current_user["id"],
            credential_data=credential_data,
            client_ip=client_info.get("ip")
        )
        
        logger.info(
            f"AWS credential created successfully",
            extra={
                "user_id": current_user["id"],
                "credential_id": result["id"],
                "credential_name": result["name"],
                "client_ip": client_info.get("ip"),
                "request_id": client_info.get("request_id")
            }
        )
        
        return result
        
    except ConflictError as e:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(e)
        )
    except ValidationError as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(e)
        )
    except Exception as e:
        logger.error(
            f"Failed to create AWS credential: {str(e)}",
            extra={
                "user_id": current_user["id"],
                "request_id": getattr(request.state, "request_id", None)
            }
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create AWS credential"
        )


@router.get("/", response_model=AWSCredentialList)
async def list_credentials(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db_from_request),
    current_user: dict = Depends(get_current_active_verified_user)
):
    """
    List all AWS credentials for the current user.
    
    - **page**: Page number (default: 1)
    - **size**: Page size (default: 20, max: 100)
    
    Returns a paginated list of credentials.
    """
    try:
        aws_service = AWSService(db)
        
        result = await aws_service.get_credentials(
            user_id=current_user["id"],
            page=page,
            size=size
        )
        
        return result
        
    except Exception as e:
        logger.error(
            f"Failed to list AWS credentials: {str(e)}",
            extra={
                "user_id": current_user["id"],
                "request_id": getattr(request.state, "request_id", None)
            }
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve AWS credentials"
        )


@router.get("/{credential_id}", response_model=AWSCredentialResponse)
async def get_credential(
    credential_id: str,
    db: AsyncSession = Depends(get_db_from_request),
    current_user: dict = Depends(get_current_active_verified_user)
):
    """
    Get a specific AWS credential.
    
    - **credential_id**: Credential ID
    
    Returns the credential details.
    """
    try:
        aws_service = AWSService(db)
        
        result = await aws_service.get_credential(
            user_id=current_user["id"],
            credential_id=credential_id
        )
        
        return result
        
    except NotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )
    except Exception as e:
        logger.error(
            f"Failed to get AWS credential: {str(e)}",
            extra={
                "user_id": current_user["id"],
                "credential_id": credential_id,
                "request_id": getattr(request.state, "request_id", None)
            }
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve AWS credential"
        )


@router.put("/{credential_id}", response_model=AWSCredentialResponse)
async def update_credential(
    credential_id: str,
    update_data: AWSCredentialUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db_from_request),
    current_user: dict = Depends(get_current_active_verified_user)
):
    """
    Update an AWS credential.
    
    - **credential_id**: Credential ID
    - **name**: Updated name (optional)
    - **aws_access_key_id**: Updated access key ID (optional)
    - **aws_secret_access_key**: Updated secret access key (optional)
    - **aws_region**: Updated region (optional)
    - **aws_session_token**: Updated session token (optional)
    - **description**: Updated description (optional)
    - **is_default**: Updated default status (optional)
    
    Returns the updated credential.
    """
    try:
        client_info = get_client_info(request)
        aws_service = AWSService(db)
        
        result = await aws_service.update_credential(
            user_id=current_user["id"],
            credential_id=credential_id,
            update_data=update_data,
            client_ip=client_info.get("ip")
        )
        
        logger.info(
            f"AWS credential updated successfully",
            extra={
                "user_id": current_user["id"],
                "credential_id": credential_id,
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
    except ConflictError as e:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(e)
        )
    except ValidationError as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(e)
        )
    except Exception as e:
        logger.error(
            f"Failed to update AWS credential: {str(e)}",
            extra={
                "user_id": current_user["id"],
                "credential_id": credential_id,
                "request_id": getattr(request.state, "request_id", None)
            }
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update AWS credential"
        )


@router.delete("/{credential_id}")
async def delete_credential(
    credential_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db_from_request),
    current_user: dict = Depends(get_current_active_verified_user)
):
    """
    Delete an AWS credential.
    
    - **credential_id**: Credential ID
    
    Returns deletion status.
    """
    try:
        client_info = get_client_info(request)
        aws_service = AWSService(db)
        
        result = await aws_service.delete_credential(
            user_id=current_user["id"],
            credential_id=credential_id,
            client_ip=client_info.get("ip")
        )
        
        logger.info(
            f"AWS credential deleted successfully",
            extra={
                "user_id": current_user["id"],
                "credential_id": credential_id,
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
    except Exception as e:
        logger.error(
            f"Failed to delete AWS credential: {str(e)}",
            extra={
                "user_id": current_user["id"],
                "credential_id": credential_id,
                "request_id": getattr(request.state, "request_id", None)
            }
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete AWS credential"
        )


@router.post("/{credential_id}/test", response_model=AWSCredentialTestResponse)
async def test_credential(
    credential_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db_from_request),
    current_user: dict = Depends(get_current_active_verified_user)
):
    """
    Test an AWS credential by verifying it with AWS STS.
    
    - **credential_id**: Credential ID
    
    Returns test results.
    """
    try:
        client_info = get_client_info(request)
        aws_service = AWSService(db)
        
        result = await aws_service.test_credential(
            user_id=current_user["id"],
            credential_id=credential_id,
            client_ip=client_info.get("ip")
        )
        
        logger.info(
            f"AWS credential test completed",
            extra={
                "user_id": current_user["id"],
                "credential_id": credential_id,
                "success": result["success"],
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
    except Exception as e:
        logger.error(
            f"Failed to test AWS credential: {str(e)}",
            extra={
                "user_id": current_user["id"],
                "credential_id": credential_id,
                "request_id": getattr(request.state, "request_id", None)
            }
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to test AWS credential"
        )


@router.get("/default/credential", response_model=Optional[AWSCredentialResponse])
async def get_default_credential(
    db: AsyncSession = Depends(get_db_from_request),
    current_user: dict = Depends(get_current_active_verified_user)
):
    """
    Get the default AWS credential for the current user.
    
    Returns the default credential or None if no default is set.
    """
    try:
        aws_service = AWSService(db)
        
        result = await aws_service.get_default_credential(
            user_id=current_user["id"]
        )
        
        return result
        
    except Exception as e:
        logger.error(
            f"Failed to get default AWS credential: {str(e)}",
            extra={
                "user_id": current_user["id"],
                "request_id": getattr(request.state, "request_id", None)
            }
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve default AWS credential"
        )