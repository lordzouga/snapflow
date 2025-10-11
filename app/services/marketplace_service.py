"""
Marketplace service for managing AWS Marketplace products.
"""

import json
import uuid
import asyncio
from typing import Dict, Any, Optional, List
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models.marketplace import MarketplaceProduct, PricingDimension
from app.models.conversion import AMIConversion
from app.models.aws import AWSCredential
from app.schemas.marketplace import (
    MarketplaceProductCreate,
    MarketplaceProductUpdate,
    MarketplaceProductSubmit,
    PricingDimensionCreate,
    PricingDimensionUpdate
)
from app.services.aws_service import AWSService
from app.core.exceptions import (
    ValidationError,
    NotFoundError,
    AWSError,
    MarketplaceError
)
from app.core.logging import get_logger, AuditLogger

logger = get_logger(__name__)


class MarketplaceService:
    """
    Service for managing AWS Marketplace products.
    """
    
    def __init__(self, db: AsyncSession):
        self.db = db
        self.aws_service = AWSService(db)
    
    async def create_product(
        self,
        user_id: str,
        product_data: MarketplaceProductCreate,
        client_ip: str = None
    ) -> Dict[str, Any]:
        """
        Create a new Marketplace product.
        
        Args:
            user_id: User ID
            product_data: Product data
            client_ip: Client IP address
            
        Returns:
            Created product data
            
        Raises:
            ValidationError: If validation fails
            NotFoundError: If resources not found
        """
        try:
            # Validate AMI conversion exists and belongs to user
            ami_conversion = await self._get_ami_conversion_by_id(
                user_id, product_data.ami_conversion_id
            )
            if not ami_conversion:
                raise NotFoundError("AMI conversion not found")
            
            # Validate AMI conversion is completed
            if not ami_conversion.is_completed():
                raise ValidationError("AMI conversion must be completed before creating a Marketplace product")
            
            # Validate AWS credential exists and belongs to user
            aws_credential = await self._get_aws_credential_by_id(
                user_id, ami_conversion.aws_credential_id
            )
            if not aws_credential:
                raise NotFoundError("AWS credential not found")
            
            # Create product
            product = MarketplaceProduct(
                user_id=user_id,
                ami_conversion_id=product_data.ami_conversion_id,
                product_title=product_data.product_title,
                short_description=product_data.short_description,
                long_description=product_data.long_description,
                product_highlights=product_data.product_highlights,
                logo_s3_url=product_data.logo_s3_url,
                support_description=product_data.support_description,
                categories=product_data.categories,
                search_keywords=product_data.search_keywords,
                additional_resources=product_data.additional_resources,
                pricing_model=product_data.pricing_model,
                region_availability=product_data.region_availability,
                version_title=product_data.version_title,
                ami_id=ami_conversion.ami_id,
                ami_name=ami_conversion.ami_name,
                status="draft"
            )
            
            self.db.add(product)
            await self.db.commit()
            await self.db.refresh(product)
            
            # Log the creation
            AuditLogger.log_action(
                user_id=user_id,
                action="marketplace_product_created",
                resource_type="marketplace_product",
                resource_id=str(product.id),
                details={
                    "product_title": product_data.product_title,
                    "ami_conversion_id": product_data.ami_conversion_id
                },
                client_ip=client_ip
            )
            
            # Start the Marketplace product creation in the background
            asyncio.create_task(
                self._create_marketplace_product_background(str(product.id))
            )
            
            return self._product_to_dict(product)
            
        except (ValidationError, NotFoundError):
            raise
        except Exception as e:
            await self.db.rollback()
            logger.error(f"Failed to create Marketplace product: {str(e)}")
            raise ValidationError("Failed to create Marketplace product")
    
    async def get_products(
        self,
        user_id: str,
        page: int = 1,
        size: int = 20
    ) -> Dict[str, Any]:
        """
        Get all Marketplace products for a user.
        
        Args:
            user_id: User ID
            page: Page number
            size: Page size
            
        Returns:
            List of products
        """
        try:
            # Calculate offset
            offset = (page - 1) * size
            
            # Get products
            result = await self.db.execute(
                select(MarketplaceProduct)
                .where(MarketplaceProduct.user_id == user_id)
                .order_by(MarketplaceProduct.created_at.desc())
                .offset(offset)
                .limit(size)
            )
            products = result.scalars().all()
            
            # Get total count
            count_result = await self.db.execute(
                select(MarketplaceProduct).where(MarketplaceProduct.user_id == user_id)
            )
            total = len(count_result.scalars().all())
            
            return {
                "products": [self._product_to_dict(product) for product in products],
                "total": total,
                "page": page,
                "size": size
            }
            
        except Exception as e:
            logger.error(f"Failed to get Marketplace products: {str(e)}")
            raise ValidationError("Failed to retrieve Marketplace products")
    
    async def get_product(
        self,
        user_id: str,
        product_id: str
    ) -> Dict[str, Any]:
        """
        Get a specific Marketplace product.
        
        Args:
            user_id: User ID
            product_id: Product ID
            
        Returns:
            Product data
            
        Raises:
            NotFoundError: If product not found
        """
        try:
            product = await self._get_product_by_id(product_id)
            if not product or product.user_id != user_id:
                raise NotFoundError("Marketplace product not found")
            
            return self._product_to_dict(product)
            
        except NotFoundError:
            raise
        except Exception as e:
            logger.error(f"Failed to get Marketplace product: {str(e)}")
            raise ValidationError("Failed to retrieve Marketplace product")
    
    async def update_product(
        self,
        user_id: str,
        product_id: str,
        update_data: MarketplaceProductUpdate,
        client_ip: str = None
    ) -> Dict[str, Any]:
        """
        Update a Marketplace product.
        
        Args:
            user_id: User ID
            product_id: Product ID
            update_data: Update data
            client_ip: Client IP address
            
        Returns:
            Updated product data
            
        Raises:
            NotFoundError: If product not found
            ValidationError: If product is submitted
        """
        try:
            product = await self._get_product_by_id(product_id)
            if not product or product.user_id != user_id:
                raise NotFoundError("Marketplace product not found")
            
            # Cannot update submitted products
            if product.status in ["submitted", "published"]:
                raise ValidationError("Cannot update a submitted or published product")
            
            # Update fields
            update_dict = update_data.dict(exclude_unset=True)
            for field, value in update_dict.items():
                setattr(product, field, value)
            
            await self.db.commit()
            await self.db.refresh(product)
            
            # Log the update
            AuditLogger.log_action(
                user_id=user_id,
                action="marketplace_product_updated",
                resource_type="marketplace_product",
                resource_id=product_id,
                details={"product_title": product.product_title},
                client_ip=client_ip
            )
            
            return self._product_to_dict(product)
            
        except (NotFoundError, ValidationError):
            raise
        except Exception as e:
            await self.db.rollback()
            logger.error(f"Failed to update Marketplace product: {str(e)}")
            raise ValidationError("Failed to update Marketplace product")
    
    async def submit_product(
        self,
        user_id: str,
        product_id: str,
        submit_data: MarketplaceProductSubmit,
        client_ip: str = None
    ) -> Dict[str, Any]:
        """
        Submit a Marketplace product to AWS Marketplace.
        
        Args:
            user_id: User ID
            product_id: Product ID
            submit_data: Submit data
            client_ip: Client IP address
            
        Returns:
            Submission response
            
        Raises:
            NotFoundError: If product not found
            ValidationError: If product cannot be submitted
        """
        try:
            product = await self._get_product_by_id(product_id)
            if not product or product.user_id != user_id:
                raise NotFoundError("Marketplace product not found")
            
            # Cannot submit products that are already submitted
            if product.status in ["submitted", "published"]:
                raise ValidationError("Product is already submitted or published")
            
            # Cannot submit products without a product ID
            if not product.product_id:
                raise ValidationError("Product must be created in AWS Marketplace before submitting")
            
            # Submit the product
            await self._submit_marketplace_product(product)
            
            # Update status
            product.status = "submitted"
            await self.db.commit()
            
            # Log the submission
            AuditLogger.log_action(
                user_id=user_id,
                action="marketplace_product_submitted",
                resource_type="marketplace_product",
                resource_id=product_id,
                details={"product_title": product.product_title},
                client_ip=client_ip
            )
            
            return {"message": "Marketplace product submitted successfully"}
            
        except (NotFoundError, ValidationError):
            raise
        except Exception as e:
            await self.db.rollback()
            logger.error(f"Failed to submit Marketplace product: {str(e)}")
            raise ValidationError("Failed to submit Marketplace product")
    
    async def get_product_status(
        self,
        user_id: str,
        product_id: str
    ) -> Dict[str, Any]:
        """
        Get the status of a Marketplace product.
        
        Args:
            user_id: User ID
            product_id: Product ID
            
        Returns:
            Product status
            
        Raises:
            NotFoundError: If product not found
        """
        try:
            product = await self._get_product_by_id(product_id)
            if not product or product.user_id != user_id:
                raise NotFoundError("Marketplace product not found")
            
            # Get status from AWS Marketplace if product has a product ID
            if product.product_id:
                try:
                    aws_status = await self._get_marketplace_product_status(product)
                    return aws_status
                except Exception as e:
                    logger.warning(f"Failed to get status from AWS Marketplace: {str(e)}")
            
            # Return local status
            return {
                "product_id": product.product_id,
                "status": product.status,
                "change_set_id": product.change_set_id,
                "error_message": product.error_message,
                "last_updated": product.updated_at.isoformat()
            }
            
        except NotFoundError:
            raise
        except Exception as e:
            logger.error(f"Failed to get Marketplace product status: {str(e)}")
            raise ValidationError("Failed to retrieve Marketplace product status")
    
    async def create_pricing_dimension(
        self,
        user_id: str,
        pricing_data: PricingDimensionCreate,
        client_ip: str = None
    ) -> Dict[str, Any]:
        """
        Create a new pricing dimension.
        
        Args:
            user_id: User ID
            pricing_data: Pricing dimension data
            client_ip: Client IP address
            
        Returns:
            Created pricing dimension data
            
        Raises:
            ValidationError: If validation fails
            NotFoundError: If product not found
        """
        try:
            # Validate product exists and belongs to user
            product = await self._get_product_by_id(pricing_data.product_id)
            if not product or product.user_id != user_id:
                raise NotFoundError("Marketplace product not found")
            
            # Create pricing dimension
            pricing_dimension = PricingDimension(
                user_id=user_id,
                product_id=pricing_data.product_id,
                name=pricing_data.name,
                description=pricing_data.description,
                rate_code=pricing_data.rate_code,
                unit=pricing_data.unit,
                price_per_unit=pricing_data.price_per_unit
            )
            
            self.db.add(pricing_dimension)
            await self.db.commit()
            await self.db.refresh(pricing_dimension)
            
            # Log the creation
            AuditLogger.log_action(
                user_id=user_id,
                action="pricing_dimension_created",
                resource_type="pricing_dimension",
                resource_id=str(pricing_dimension.id),
                details={
                    "name": pricing_data.name,
                    "product_id": pricing_data.product_id
                },
                client_ip=client_ip
            )
            
            return self._pricing_dimension_to_dict(pricing_dimension)
            
        except (ValidationError, NotFoundError):
            raise
        except Exception as e:
            await self.db.rollback()
            logger.error(f"Failed to create pricing dimension: {str(e)}")
            raise ValidationError("Failed to create pricing dimension")
    
    async def get_pricing_dimensions(
        self,
        user_id: str,
        product_id: str,
        page: int = 1,
        size: int = 20
    ) -> Dict[str, Any]:
        """
        Get all pricing dimensions for a product.
        
        Args:
            user_id: User ID
            product_id: Product ID
            page: Page number
            size: Page size
            
        Returns:
            List of pricing dimensions
        """
        try:
            # Validate product exists and belongs to user
            product = await self._get_product_by_id(product_id)
            if not product or product.user_id != user_id:
                raise NotFoundError("Marketplace product not found")
            
            # Calculate offset
            offset = (page - 1) * size
            
            # Get pricing dimensions
            result = await self.db.execute(
                select(PricingDimension)
                .where(PricingDimension.user_id == user_id)
                .where(PricingDimension.product_id == product_id)
                .order_by(PricingDimension.created_at.desc())
                .offset(offset)
                .limit(size)
            )
            pricing_dimensions = result.scalars().all()
            
            # Get total count
            count_result = await self.db.execute(
                select(PricingDimension)
                .where(PricingDimension.user_id == user_id)
                .where(PricingDimension.product_id == product_id)
            )
            total = len(count_result.scalars().all())
            
            return {
                "pricing_dimensions": [
                    self._pricing_dimension_to_dict(pd) for pd in pricing_dimensions
                ],
                "total": total,
                "page": page,
                "size": size
            }
            
        except NotFoundError:
            raise
        except Exception as e:
            logger.error(f"Failed to get pricing dimensions: {str(e)}")
            raise ValidationError("Failed to retrieve pricing dimensions")
    
    async def get_categories(self) -> Dict[str, Any]:
        """
        Get available Marketplace categories.
        
        Returns:
            List of categories
        """
        try:
            # This would typically query AWS Marketplace for available categories
            # For now, return some common options
            categories = [
                {
                    "name": "operating-systems",
                    "display_name": "Operating Systems",
                    "description": "Operating system images"
                },
                {
                    "name": "development-tools",
                    "display_name": "Development Tools",
                    "description": "Software development tools and IDEs"
                },
                {
                    "name": "database",
                    "display_name": "Database",
                    "description": "Database software and tools"
                },
                {
                    "name": "security",
                    "display_name": "Security",
                    "description": "Security and compliance software"
                },
                {
                    "name": "analytics",
                    "display_name": "Analytics",
                    "description": "Data analytics and business intelligence"
                }
            ]
            
            return {"categories": categories}
            
        except Exception as e:
            logger.error(f"Failed to get Marketplace categories: {str(e)}")
            raise ValidationError("Failed to retrieve Marketplace categories")
    
    async def _create_marketplace_product_background(self, product_id: str):
        """
        Create a Marketplace product in the background.
        
        Args:
            product_id: Product ID
        """
        try:
            # Get product
            product = await self._get_product_by_id(product_id)
            if not product:
                logger.error(f"Product {product_id} not found")
                return
            
            # Get AMI conversion and AWS credential
            ami_conversion = await self._get_ami_conversion_by_id(
                product.user_id, product.ami_conversion_id
            )
            aws_credential = await self._get_aws_credential_by_id(
                product.user_id, ami_conversion.aws_credential_id
            )
            
            # Create Marketplace product
            marketplace_product_id = await self._create_marketplace_product(
                product, ami_conversion, aws_credential
            )
            
            # Update product with Marketplace product ID
            product.product_id = marketplace_product_id
            await self.db.commit()
            
        except Exception as e:
            logger.error(f"Background Marketplace product creation failed: {str(e)}")
            
            # Mark as failed
            try:
                product.status = "failed"
                product.error_message = str(e)
                await self.db.commit()
            except Exception as db_error:
                logger.error(f"Failed to update product status: {str(db_error)}")
    
    async def _create_marketplace_product(
        self,
        product: MarketplaceProduct,
        ami_conversion: AMIConversion,
        aws_credential: AWSCredential
    ) -> str:
        """
        Create a Marketplace product in AWS Marketplace.
        
        Args:
            product: Product object
            ami_conversion: AMI conversion object
            aws_credential: AWS credential object
            
        Returns:
            Marketplace product ID
        """
        try:
            # Get Marketplace client
            marketplace_client = await self.aws_service.get_boto3_client(
                user_id=product.user_id,
                service="marketplace-catalog",
                credential_id=str(aws_credential.id),
                region="us-east-1"  # Marketplace API is only available in us-east-1
            )
            
            # Step 1: Create draft product
            product_type = "AmiProduct@1.0"
            create_product_payload = {
                "Catalog": "AWSMarketplace",
                "ChangeSet": [
                    {
                        "ChangeType": "CreateProduct",
                        "Entity": {"Type": product_type},
                        "DetailsDocument": {"ProductTitle": product.product_title},
                    }
                ],
            }
            
            response = marketplace_client.start_change_set(**create_product_payload)
            change_set_id = response['ChangeSetId']
            
            # Wait for change set to complete
            await self._wait_for_change_set(marketplace_client, change_set_id)
            
            # Get the new product ID
            change_set_result = marketplace_client.describe_change_set(
                Catalog="AWSMarketplace", ChangeSetId=change_set_id
            )
            marketplace_product_id = change_set_result['ChangeSet'][0]['Entity']['Identifier']
            
            # Step 2: Update product information
            update_info_details = {
                "ProductTitle": product.product_title,
                "ShortDescription": product.short_description,
                "LongDescription": product.long_description,
                "LogoUrl": product.logo_s3_url,
                "Highlights": product.product_highlights,
                "SupportDescription": product.support_description,
                "Categories": product.categories,
                "SearchKeywords": product.search_keywords,
                "AdditionalResources": product.additional_resources
            }
            
            update_information_payload = {
                "Catalog": "AWSMarketplace",
                "ChangeSet": [
                    {
                        "ChangeType": "UpdateInformation",
                        "Entity": {
                            "Type": product_type,
                            "Identifier": marketplace_product_id
                        },
                        "DetailsDocument": update_info_details,
                    }
                ],
            }
            
            response = marketplace_client.start_change_set(**update_information_payload)
            change_set_id = response['ChangeSetId']
            
            # Wait for change set to complete
            await self._wait_for_change_set(marketplace_client, change_set_id)
            
            # Step 3: Add AMI delivery option
            # First, create the AMI Marketplace role if it doesn't exist
            iam_client = await self.aws_service.get_boto3_client(
                user_id=product.user_id,
                service="iam",
                credential_id=str(aws_credential.id),
                region=ami_conversion.region
            )
            
            await self._ensure_marketplace_ami_role(iam_client)
            
            # Then add the AMI delivery option
            add_delivery_option_payload = {
                "Catalog": "AWSMarketplace",
                "ChangeSet": [
                    {
                        "ChangeType": "AddDeliveryOptions",
                        "Entity": {
                            "Type": product_type,
                            "Identifier": marketplace_product_id
                        },
                        "DetailsDocument": {
                            "Version": {
                                "VersionTitle": product.version_title
                            },
                            "DeliveryOptions": [
                                {
                                    "Details": {
                                        "AmiDeliveryOptionDetails": {
                                            "AmiSource": {
                                                "AmiId": ami_conversion.ami_id,
                                                "AccessRoleArn": f"arn:aws:iam::{aws_credential.account_id}:role/AMIMarketplaceRole",
                                                "UserName": "ec2-user",
                                                "OperatingSystemName": "Linux",
                                                "OperatingSystemVersion": "20.04"
                                            }
                                        }
                                    }
                                }
                            ]
                        }
                    }
                ]
            }
            
            response = marketplace_client.start_change_set(**add_delivery_option_payload)
            change_set_id = response['ChangeSetId']
            
            # Wait for change set to complete
            await self._wait_for_change_set(marketplace_client, change_set_id)
            
            # Update product with change set ID
            product.change_set_id = change_set_id
            await self.db.commit()
            
            return marketplace_product_id
            
        except Exception as e:
            logger.error(f"Failed to create Marketplace product: {str(e)}")
            raise MarketplaceError(f"Failed to create Marketplace product: {str(e)}")
    
    async def _submit_marketplace_product(self, product: MarketplaceProduct):
        """
        Submit a Marketplace product to AWS Marketplace.
        
        Args:
            product: Product object
        """
        try:
            # Get AWS credential
            ami_conversion = await self._get_ami_conversion_by_id(
                product.user_id, product.ami_conversion_id
            )
            aws_credential = await self._get_aws_credential_by_id(
                product.user_id, ami_conversion.aws_credential_id
            )
            
            # Get Marketplace client
            marketplace_client = await self.aws_service.get_boto3_client(
                user_id=product.user_id,
                service="marketplace-catalog",
                credential_id=str(aws_credential.id),
                region="us-east-1"  # Marketplace API is only available in us-east-1
            )
            
            # Release the product
            product_type = "AmiProduct@1.0"
            release_product_payload = {
                "Catalog": "AWSMarketplace",
                "ChangeSet": [
                    {
                        "ChangeType": "ReleaseProduct",
                        "Entity": {
                            "Type": product_type,
                            "Identifier": product.product_id
                        },
                        "DetailsDocument": {}  # This change type takes no details
                    }
                ]
            }
            
            response = marketplace_client.start_change_set(**release_product_payload)
            change_set_id = response['ChangeSetId']
            
            # Wait for change set to complete
            await self._wait_for_change_set(marketplace_client, change_set_id)
            
            # Update product with change set ID
            product.change_set_id = change_set_id
            await self.db.commit()
            
        except Exception as e:
            logger.error(f"Failed to submit Marketplace product: {str(e)}")
            raise MarketplaceError(f"Failed to submit Marketplace product: {str(e)}")
    
    async def _get_marketplace_product_status(self, product: MarketplaceProduct) -> Dict[str, Any]:
        """
        Get the status of a Marketplace product from AWS Marketplace.
        
        Args:
            product: Product object
            
        Returns:
            Product status
        """
        try:
            # Get AWS credential
            ami_conversion = await self._get_ami_conversion_by_id(
                product.user_id, product.ami_conversion_id
            )
            aws_credential = await self._get_aws_credential_by_id(
                product.user_id, ami_conversion.aws_credential_id
            )
            
            # Get Marketplace client
            marketplace_client = await self.aws_service.get_boto3_client(
                user_id=product.user_id,
                service="marketplace-catalog",
                credential_id=str(aws_credential.id),
                region="us-east-1"  # Marketplace API is only available in us-east-1
            )
            
            # Get product details
            response = marketplace_client.describe_entity(
                Catalog="AWSMarketplace",
                EntityId=product.product_id
            )
            
            # Extract status from response
            status = response.get("Entity", {}).get("Details", {}).get("Status", "unknown")
            
            return {
                "product_id": product.product_id,
                "status": status,
                "change_set_id": product.change_set_id,
                "error_message": None,
                "last_updated": response.get("Entity", {}).get("LastModifiedDate", datetime.now(timezone.utc).isoformat())
            }
            
        except Exception as e:
            logger.error(f"Failed to get Marketplace product status: {str(e)}")
            raise MarketplaceError(f"Failed to get Marketplace product status: {str(e)}")
    
    async def _wait_for_change_set(
        self,
        marketplace_client,
        change_set_id: str,
        timeout: int = 300
    ):
        """
        Wait for a change set to complete.
        
        Args:
            marketplace_client: Marketplace client
            change_set_id: Change set ID
            timeout: Timeout in seconds
        """
        import time
        
        start_time = time.time()
        
        while True:
            # Check timeout
            if time.time() - start_time > timeout:
                raise MarketplaceError(f"Change set {change_set_id} timed out")
            
            # Get change set status
            response = marketplace_client.describe_change_set(
                Catalog="AWSMarketplace", ChangeSetId=change_set_id
            )
            status = response['Status']
            
            if status == 'SUCCEEDED':
                return
            elif status == 'FAILED':
                failure_desc = response.get('FailureDescription', 'No failure description provided.')
                error_list = response['ChangeSet'][0].get('ErrorDetailList', [])
                raise MarketplaceError(
                    f"Change set {change_set_id} failed. Reason: {failure_desc} | Errors: {error_list}"
                )
            
            # Wait before polling again
            await asyncio.sleep(10)
    
    async def _ensure_marketplace_ami_role(self, iam_client):
        """
        Ensure the AMI Marketplace role exists.
        
        Args:
            iam_client: IAM client
        """
        try:
            role_name = "AMIMarketplaceRole"
            
            # Check if the role already exists
            try:
                iam_client.get_role(RoleName=role_name)
                logger.info(f"IAM role '{role_name}' already exists.")
                return
            except iam_client.exceptions.NoSuchEntity:
                pass  # Role doesn't exist, create it
            
            # Create the role
            assume_role_policy_document = json.dumps({
                "Version": "2012-10-17",
                "Statement": [
                    {
                        "Effect": "Allow",
                        "Principal": {
                            "Service": "assets.marketplace.amazonaws.com"
                        },
                        "Action": "sts:AssumeRole"
                    }
                ]
            })
            
            iam_client.create_role(
                RoleName=role_name,
                AssumeRolePolicyDocument=assume_role_policy_document,
                Description="Gives AWS Marketplace permission to access and validate your AMIs"
            )
            
            # Attach the AWSMarketplaceAMIIngestion policy
            policy_arn = "arn:aws:iam::aws:policy/AWSMarketplaceAMIIngestion"
            iam_client.attach_role_policy(
                RoleName=role_name,
                PolicyArn=policy_arn
            )
            
            logger.info(f"Successfully created IAM role: {role_name}")
            
        except Exception as e:
            logger.error(f"Failed to ensure AMI Marketplace role: {str(e)}")
            raise MarketplaceError(f"Failed to ensure AMI Marketplace role: {str(e)}")
    
    # Helper methods
    
    async def _get_product_by_id(self, product_id: str) -> Optional[MarketplaceProduct]:
        """Get product by ID."""
        result = await self.db.execute(
            select(MarketplaceProduct).where(MarketplaceProduct.id == product_id)
        )
        return result.scalar_one_or_none()
    
    async def _get_ami_conversion_by_id(
        self,
        user_id: str,
        ami_conversion_id: str
    ) -> Optional[AMIConversion]:
        """Get AMI conversion by user ID and conversion ID."""
        result = await self.db.execute(
            select(AMIConversion)
            .where(AMIConversion.user_id == user_id)
            .where(AMIConversion.id == ami_conversion_id)
        )
        return result.scalar_one_or_none()
    
    async def _get_aws_credential_by_id(
        self,
        user_id: str,
        aws_credential_id: str
    ) -> Optional[AWSCredential]:
        """Get AWS credential by user ID and credential ID."""
        result = await self.db.execute(
            select(AWSCredential)
            .where(AWSCredential.user_id == user_id)
            .where(AWSCredential.id == aws_credential_id)
            .where(AWSCredential.is_active == True)
        )
        return result.scalar_one_or_none()
    
    def _product_to_dict(self, product: MarketplaceProduct) -> Dict[str, Any]:
        """Convert product to dictionary."""
        return {
            "id": str(product.id),
            "ami_conversion_id": str(product.ami_conversion_id),
            "product_id": product.product_id,
            "product_title": product.product_title,
            "short_description": product.short_description,
            "long_description": product.long_description,
            "product_highlights": product.product_highlights,
            "logo_s3_url": product.logo_s3_url,
            "support_description": product.support_description,
            "categories": product.categories,
            "search_keywords": product.search_keywords,
            "additional_resources": product.additional_resources,
            "pricing_model": product.pricing_model,
            "region_availability": product.region_availability,
            "version_title": product.version_title,
            "ami_id": product.ami_id,
            "ami_name": product.ami_name,
            "status": product.status,
            "error_message": product.error_message,
            "change_set_id": product.change_set_id,
            "created_at": product.created_at.isoformat(),
            "updated_at": product.updated_at.isoformat()
        }
    
    def _pricing_dimension_to_dict(self, pricing_dimension: PricingDimension) -> Dict[str, Any]:
        """Convert pricing dimension to dictionary."""
        return {
            "id": str(pricing_dimension.id),
            "product_id": str(pricing_dimension.product_id),
            "name": pricing_dimension.name,
            "description": pricing_dimension.description,
            "rate_code": pricing_dimension.rate_code,
            "unit": pricing_dimension.unit,
            "price_per_unit": pricing_dimension.price_per_unit,
            "created_at": pricing_dimension.created_at.isoformat(),
            "updated_at": pricing_dimension.updated_at.isoformat()
        }


# Global Marketplace service instance
marketplace_service = MarketplaceService