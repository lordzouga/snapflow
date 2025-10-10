"""
Marketplace products API endpoints.
"""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_db_from_request
from app.services.marketplace_service import MarketplaceService
from app.schemas.marketplace import (
    MarketplaceProductCreate,
    MarketplaceProductUpdate,
    MarketplaceProductResponse,
    MarketplaceProductList,
    MarketplaceProductSubmit,
    MarketplaceProductStatus,
    PricingDimensionCreate,
    PricingDimensionUpdate,
    PricingDimensionResponse,
    PricingDimensionList,
    MarketplaceCategoryList
)
from app.dependencies import (
    get_current_active_verified_user,
    get_pagination_params,
    get_client_info
)
from app.core.exceptions import (
    ValidationError,
    NotFoundError,
    MarketplaceError
)
from app.core.logging import get_logger

logger = get_logger(__name__)
router = APIRouter()


@router.post("/products", response_model=MarketplaceProductResponse, status_code=status.HTTP_201_CREATED)
async def create_product(
    product_data: MarketplaceProductCreate,
    request: Request,
    db: AsyncSession = Depends(get_db_from_request),
    current_user: dict = Depends(get_current_active_verified_user)
):
    """
    Create a new Marketplace product.
    
    - **ami_conversion_id**: ID of the AMI conversion to use
    - **product_title**: Product title
    - **short_description**: Short description
    - **long_description**: Long description
    - **product_highlights**: Product highlights
    - **logo_s3_url**: URL to product logo in S3
    - **support_description**: Support description
    - **categories**: Product categories
    - **search_keywords**: Search keywords
    - **additional_resources**: Additional resources
    - **pricing_model**: Pricing model (BYOL/FL)
    - **region_availability**: Available regions
    - **version_title**: Version title
    
    Returns the created product.
    """
    try:
        client_info = get_client_info(request)
        marketplace_service = MarketplaceService(db)
        
        result = await marketplace_service.create_product(
            user_id=current_user["id"],
            product_data=product_data,
            client_ip=client_info.get("ip")
        )
        
        logger.info(
            f"Marketplace product created successfully",
            extra={
                "user_id": current_user["id"],
                "product_id": result["id"],
                "product_title": result["product_title"],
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
            f"Failed to create Marketplace product: {str(e)}",
            extra={
                "user_id": current_user["id"],
                "request_id": getattr(request.state, "request_id", None)
            }
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create Marketplace product"
        )


@router.get("/products", response_model=MarketplaceProductList)
async def list_products(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db_from_request),
    current_user: dict = Depends(get_current_active_verified_user)
):
    """
    List all Marketplace products for the current user.
    
    - **page**: Page number (default: 1)
    - **size**: Page size (default: 20, max: 100)
    
    Returns a paginated list of products.
    """
    try:
        marketplace_service = MarketplaceService(db)
        
        result = await marketplace_service.get_products(
            user_id=current_user["id"],
            page=page,
            size=size
        )
        
        return result
        
    except Exception as e:
        logger.error(
            f"Failed to list Marketplace products: {str(e)}",
            extra={
                "user_id": current_user["id"],
                "request_id": getattr(request.state, "request_id", None)
            }
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve Marketplace products"
        )


@router.get("/products/{product_id}", response_model=MarketplaceProductResponse)
async def get_product(
    product_id: str,
    db: AsyncSession = Depends(get_db_from_request),
    current_user: dict = Depends(get_current_active_verified_user)
):
    """
    Get a specific Marketplace product.
    
    - **product_id**: Product ID
    
    Returns the product details.
    """
    try:
        marketplace_service = MarketplaceService(db)
        
        result = await marketplace_service.get_product(
            user_id=current_user["id"],
            product_id=product_id
        )
        
        return result
        
    except NotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )
    except Exception as e:
        logger.error(
            f"Failed to get Marketplace product: {str(e)}",
            extra={
                "user_id": current_user["id"],
                "product_id": product_id,
                "request_id": getattr(request.state, "request_id", None)
            }
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve Marketplace product"
        )


@router.put("/products/{product_id}", response_model=MarketplaceProductResponse)
async def update_product(
    product_id: str,
    update_data: MarketplaceProductUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db_from_request),
    current_user: dict = Depends(get_current_active_verified_user)
):
    """
    Update a Marketplace product.
    
    - **product_id**: Product ID
    - **product_title**: Updated title (optional)
    - **short_description**: Updated short description (optional)
    - **long_description**: Updated long description (optional)
    - **product_highlights**: Updated highlights (optional)
    - **logo_s3_url**: Updated logo URL (optional)
    - **support_description**: Updated support description (optional)
    - **categories**: Updated categories (optional)
    - **search_keywords**: Updated keywords (optional)
    - **additional_resources**: Updated resources (optional)
    - **pricing_model**: Updated pricing model (optional)
    - **region_availability**: Updated regions (optional)
    
    Returns the updated product.
    """
    try:
        client_info = get_client_info(request)
        marketplace_service = MarketplaceService(db)
        
        result = await marketplace_service.update_product(
            user_id=current_user["id"],
            product_id=product_id,
            update_data=update_data,
            client_ip=client_info.get("ip")
        )
        
        logger.info(
            f"Marketplace product updated successfully",
            extra={
                "user_id": current_user["id"],
                "product_id": product_id,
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
            f"Failed to update Marketplace product: {str(e)}",
            extra={
                "user_id": current_user["id"],
                "product_id": product_id,
                "request_id": getattr(request.state, "request_id", None)
            }
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update Marketplace product"
        )


@router.post("/products/{product_id}/submit")
async def submit_product(
    product_id: str,
    submit_data: MarketplaceProductSubmit,
    request: Request,
    db: AsyncSession = Depends(get_db_from_request),
    current_user: dict = Depends(get_current_active_verified_user)
):
    """
    Submit a Marketplace product to AWS Marketplace.
    
    - **product_id**: Product ID
    - **product_id**: Product ID to submit
    
    Returns submission status.
    """
    try:
        client_info = get_client_info(request)
        marketplace_service = MarketplaceService(db)
        
        result = await marketplace_service.submit_product(
            user_id=current_user["id"],
            product_id=product_id,
            submit_data=submit_data,
            client_ip=client_info.get("ip")
        )
        
        logger.info(
            f"Marketplace product submitted successfully",
            extra={
                "user_id": current_user["id"],
                "product_id": product_id,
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
            f"Failed to submit Marketplace product: {str(e)}",
            extra={
                "user_id": current_user["id"],
                "product_id": product_id,
                "request_id": getattr(request.state, "request_id", None)
            }
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to submit Marketplace product"
        )


@router.get("/products/{product_id}/status", response_model=MarketplaceProductStatus)
async def get_product_status(
    product_id: str,
    db: AsyncSession = Depends(get_db_from_request),
    current_user: dict = Depends(get_current_active_verified_user)
):
    """
    Get the status of a Marketplace product.
    
    - **product_id**: Product ID
    
    Returns the product status.
    """
    try:
        marketplace_service = MarketplaceService(db)
        
        result = await marketplace_service.get_product_status(
            user_id=current_user["id"],
            product_id=product_id
        )
        
        return result
        
    except NotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )
    except Exception as e:
        logger.error(
            f"Failed to get Marketplace product status: {str(e)}",
            extra={
                "user_id": current_user["id"],
                "product_id": product_id,
                "request_id": getattr(request.state, "request_id", None)
            }
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve Marketplace product status"
        )


@router.post("/pricing-dimensions", response_model=PricingDimensionResponse, status_code=status.HTTP_201_CREATED)
async def create_pricing_dimension(
    pricing_data: PricingDimensionCreate,
    request: Request,
    db: AsyncSession = Depends(get_db_from_request),
    current_user: dict = Depends(get_current_active_verified_user)
):
    """
    Create a new pricing dimension.
    
    - **product_id**: Product ID
    - **name**: Dimension name
    - **description**: Dimension description
    - **rate_code**: Rate code
    - **unit**: Unit (e.g., Hrs, GB-Mo)
    - **price_per_unit**: Price per unit
    
    Returns the created pricing dimension.
    """
    try:
        client_info = get_client_info(request)
        marketplace_service = MarketplaceService(db)
        
        result = await marketplace_service.create_pricing_dimension(
            user_id=current_user["id"],
            pricing_data=pricing_data,
            client_ip=client_info.get("ip")
        )
        
        logger.info(
            f"Pricing dimension created successfully",
            extra={
                "user_id": current_user["id"],
                "pricing_dimension_id": result["id"],
                "product_id": pricing_data.product_id,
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
            f"Failed to create pricing dimension: {str(e)}",
            extra={
                "user_id": current_user["id"],
                "request_id": getattr(request.state, "request_id", None)
            }
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create pricing dimension"
        )


@router.get("/products/{product_id}/pricing-dimensions", response_model=PricingDimensionList)
async def list_pricing_dimensions(
    product_id: str,
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db_from_request),
    current_user: dict = Depends(get_current_active_verified_user)
):
    """
    List all pricing dimensions for a product.
    
    - **product_id**: Product ID
    - **page**: Page number (default: 1)
    - **size**: Page size (default: 20, max: 100)
    
    Returns a paginated list of pricing dimensions.
    """
    try:
        marketplace_service = MarketplaceService(db)
        
        result = await marketplace_service.get_pricing_dimensions(
            user_id=current_user["id"],
            product_id=product_id,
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
            f"Failed to list pricing dimensions: {str(e)}",
            extra={
                "user_id": current_user["id"],
                "product_id": product_id,
                "request_id": getattr(request.state, "request_id", None)
            }
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve pricing dimensions"
        )


@router.get("/categories", response_model=MarketplaceCategoryList)
async def get_categories(
    db: AsyncSession = Depends(get_db_from_request),
    current_user: dict = Depends(get_current_active_verified_user)
):
    """
    Get available Marketplace categories.
    
    Returns a list of categories.
    """
    try:
        marketplace_service = MarketplaceService(db)
        
        result = await marketplace_service.get_categories()
        
        return result
        
    except Exception as e:
        logger.error(
            f"Failed to get Marketplace categories: {str(e)}",
            extra={
                "user_id": current_user["id"],
                "request_id": getattr(request.state, "request_id", None)
            }
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve Marketplace categories"
        )