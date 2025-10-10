"""
Docker service for managing Docker images and registry parsing.
"""

from typing import Optional, Dict, Any, List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models.docker import DockerImage
from app.schemas.docker import DockerImageCreate, DockerImageUpdate
from app.services.llm_service import llm_service
from app.core.exceptions import (
    ValidationError,
    NotFoundError,
    ConflictError,
    LLMError
)
from app.core.logging import get_logger, AuditLogger

logger = get_logger(__name__)


class DockerService:
    """
    Service for managing Docker images and registry parsing.
    """
    
    def __init__(self, db: AsyncSession):
        self.db = db
    
    async def parse_registry_page(
        self,
        user_id: str,
        registry_url: str,
        llm_provider: str = None,
        client_ip: str = None
    ) -> Dict[str, Any]:
        """
        Parse Docker registry page using LLM.
        
        Args:
            user_id: User ID
            registry_url: Registry page URL
            llm_provider: LLM provider to use
            client_ip: Client IP address
            
        Returns:
            Parsed Docker image data
            
        Raises:
            ValidationError: If parameters are invalid
            LLMError: If parsing fails
        """
        try:
            # Convert user_id to UUID for proper comparison
            import uuid
            try:
                user_uuid = uuid.UUID(user_id)
            except ValueError:
                raise ValidationError("Invalid user ID format")
            
            # Parse the registry page
            parsed_data = await llm_service.parse_docker_registry_page(
                url=registry_url,
                provider=llm_provider
            )
            
            # Extract image information
            image_name = parsed_data.get("image_name")
            image_tag = parsed_data.get("image_tag")
            
            if not image_name:
                # Try to extract from URL
                image_name = llm_service.extract_image_name_from_url(registry_url)
            
            if not image_name:
                raise ValidationError("Could not determine image name from registry page")
            
            if not image_tag:
                image_tag = "latest"  # Default tag
            
            # Check if image already exists for this user
            existing = await self._get_image_by_name_tag(
                user_id, image_name, image_tag, registry_url
            )
            if existing:
                # Update existing image with new parsed data
                existing.parsed_data = parsed_data
                existing.llm_provider = parsed_data.get("llm_provider", llm_provider)
                
                docker_image = existing
            else:
                # Create new image record
                docker_image = DockerImage(
                    user_id=user_uuid,
                    registry_url=registry_url,
                    image_name=image_name,
                    image_tag=image_tag,
                    parsed_data=parsed_data,
                    llm_provider=parsed_data.get("llm_provider", llm_provider),
                    registry_type=llm_service.get_registry_type_from_url(registry_url),
                    image_digest=parsed_data.get("image_digest"),
                    image_size=str(parsed_data.get("size", "")),
                    architecture=parsed_data.get("architecture"),
                    os_type=parsed_data.get("os"),
                    description=parsed_data.get("description")
                )
                
                self.db.add(docker_image)
                await self.db.flush()  # Flush to get the ID and set datetime fields
            
            # Log the parsing
            AuditLogger.log_action(
                user_id=user_id,
                action="docker_image_parsed",
                resource_type="docker_image",
                resource_id=str(docker_image.id),
                details={
                    "registry_url": registry_url,
                    "image_name": image_name,
                    "image_tag": image_tag,
                    "llm_provider": docker_image.llm_provider
                },
                client_ip=client_ip
            )
            
            return self._image_to_dict(docker_image)
            
        except (ValidationError, LLMError):
            raise
        except Exception as e:
            logger.error(f"Failed to parse Docker registry page: {str(e)}")
            raise LLMError(f"Failed to parse Docker registry page: {str(e)}")
    
    async def get_images(
        self,
        user_id: str,
        page: int = 1,
        size: int = 20,
        search: str = None
    ) -> Dict[str, Any]:
        """
        Get all Docker images for a user.
        
        Args:
            user_id: User ID
            page: Page number
            size: Page size
            search: Search query
            
        Returns:
            List of Docker images
        """
        try:
            # Calculate offset
            offset = (page - 1) * size
            
            # Convert user_id to UUID for proper comparison
            import uuid
            try:
                user_uuid = uuid.UUID(user_id)
            except ValueError:
                raise ValidationError("Invalid user ID format")
            
            # Build query
            query = select(DockerImage).where(DockerImage.user_id == user_uuid)
            
            if search:
                query = query.where(
                    DockerImage.image_name.ilike(f"%{search}%") |
                    DockerImage.description.ilike(f"%{search}%")
                )
            
            # Get total count
            count_query = select(DockerImage).where(DockerImage.user_id == user_uuid)
            if search:
                count_query = count_query.where(
                    DockerImage.image_name.ilike(f"%{search}%") |
                    DockerImage.description.ilike(f"%{search}%")
                )
            
            count_result = await self.db.execute(count_query)
            total = len(count_result.scalars().all())
            
            # Get images with pagination
            query = query.order_by(DockerImage.created_at.desc()).offset(offset).limit(size)
            result = await self.db.execute(query)
            images = result.scalars().all()
            
            return {
                "images": [self._image_to_dict(img) for img in images],
                "total": total,
                "page": page,
                "size": size
            }
            
        except Exception as e:
            logger.error(f"Failed to get Docker images: {str(e)}")
            raise ValidationError("Failed to retrieve Docker images")
    
    async def get_image(
        self,
        user_id: str,
        image_id: str
    ) -> Dict[str, Any]:
        """
        Get a specific Docker image.
        
        Args:
            user_id: User ID
            image_id: Image ID
            
        Returns:
            Docker image data
            
        Raises:
            NotFoundError: If image not found
        """
        try:
            import uuid
            try:
                user_uuid = uuid.UUID(user_id)
            except ValueError:
                raise ValidationError("Invalid user ID format")
            
            image = await self._get_image_by_id(image_id)
            if not image or image.user_id != user_uuid:
                raise NotFoundError("Docker image not found")
            
            return self._image_to_dict(image)
            
        except NotFoundError:
            raise
        except Exception as e:
            logger.error(f"Failed to get Docker image: {str(e)}")
            raise ValidationError("Failed to retrieve Docker image")
    
    async def update_image(
        self,
        user_id: str,
        image_id: str,
        update_data: DockerImageUpdate,
        client_ip: str = None
    ) -> Dict[str, Any]:
        """
        Update a Docker image record.
        
        Args:
            user_id: User ID
            image_id: Image ID
            update_data: Update data
            client_ip: Client IP address
            
        Returns:
            Updated Docker image data
            
        Raises:
            NotFoundError: If image not found
        """
        try:
            import uuid
            try:
                user_uuid = uuid.UUID(user_id)
            except ValueError:
                raise ValidationError("Invalid user ID format")
            
            image = await self._get_image_by_id(image_id)
            if not image or image.user_id != user_uuid:
                raise NotFoundError("Docker image not found")
            
            # Update fields
            update_dict = update_data.model_dump(exclude_unset=True)
            for field, value in update_dict.items():
                setattr(image, field, value)
            
            # Log the update
            AuditLogger.log_action(
                user_id=user_id,
                action="docker_image_updated",
                resource_type="docker_image",
                resource_id=image_id,
                details={"image_name": image.image_name, "image_tag": image.image_tag},
                client_ip=client_ip
            )
            
            return self._image_to_dict(image)
            
        except NotFoundError:
            raise
        except Exception as e:
            logger.error(f"Failed to update Docker image: {str(e)}")
            raise ValidationError("Failed to update Docker image")
    
    async def delete_image(
        self,
        user_id: str,
        image_id: str,
        client_ip: str = None
    ) -> Dict[str, Any]:
        """
        Delete a Docker image.
        
        Args:
            user_id: User ID
            image_id: Image ID
            client_ip: Client IP address
            
        Returns:
            Deletion response
            
        Raises:
            NotFoundError: If image not found
        """
        try:
            import uuid
            try:
                user_uuid = uuid.UUID(user_id)
            except ValueError:
                raise ValidationError("Invalid user ID format")
            
            image = await self._get_image_by_id(image_id)
            if not image or image.user_id != user_uuid:
                raise NotFoundError("Docker image not found")
            
            # Check if image is used in any conversions
            from app.models.conversion import AMIConversion
            conversion_result = await self.db.execute(
                select(AMIConversion).where(
                    AMIConversion.docker_image_id == image_id
                )
            )
            conversions = conversion_result.scalars().all()
            
            if conversions:
                raise ValidationError(
                    f"Cannot delete image that is used in {len(conversions)} conversion(s)"
                )
            
            # Soft delete
            image.is_active = False
            
            # Log the deletion
            AuditLogger.log_action(
                user_id=user_id,
                action="docker_image_deleted",
                resource_type="docker_image",
                resource_id=image_id,
                details={"image_name": image.image_name, "image_tag": image.image_tag},
                client_ip=client_ip
            )
            
            return {"message": "Docker image deleted successfully"}
            
        except (NotFoundError, ValidationError):
            raise
        except Exception as e:
            logger.error(f"Failed to delete Docker image: {str(e)}")
            raise ValidationError("Failed to delete Docker image")
    
    async def reparse_image(
        self,
        user_id: str,
        image_id: str,
        llm_provider: str = None,
        client_ip: str = None
    ) -> Dict[str, Any]:
        """
        Re-parse a Docker image using LLM.
        
        Args:
            user_id: User ID
            image_id: Image ID
            llm_provider: LLM provider to use
            client_ip: Client IP address
            
        Returns:
            Updated Docker image data
            
        Raises:
            NotFoundError: If image not found
        """
        try:
            import uuid
            try:
                user_uuid = uuid.UUID(user_id)
            except ValueError:
                raise ValidationError("Invalid user ID format")
            
            image = await self._get_image_by_id(image_id)
            if not image or image.user_id != user_uuid:
                raise NotFoundError("Docker image not found")
            
            # Re-parse the registry page
            parsed_data = await llm_service.parse_docker_registry_page(
                url=image.registry_url,
                provider=llm_provider
            )
            
            # Update image with new parsed data
            image.parsed_data = parsed_data
            image.llm_provider = parsed_data.get("llm_provider", llm_provider)
            
            # Update other fields if available
            if parsed_data.get("image_digest"):
                image.image_digest = parsed_data.get("image_digest")
            if parsed_data.get("size"):
                image.image_size = str(parsed_data.get("size"))
            if parsed_data.get("architecture"):
                image.architecture = parsed_data.get("architecture")
            if parsed_data.get("os"):
                image.os_type = parsed_data.get("os")
            if parsed_data.get("description"):
                image.description = parsed_data.get("description")
            
            # Log the re-parsing
            AuditLogger.log_action(
                user_id=user_id,
                action="docker_image_reparsed",
                resource_type="docker_image",
                resource_id=image_id,
                details={
                    "image_name": image.image_name,
                    "image_tag": image.image_tag,
                    "llm_provider": image.llm_provider
                },
                client_ip=client_ip
            )
            
            return self._image_to_dict(image)
            
        except NotFoundError:
            raise
        except Exception as e:
            logger.error(f"Failed to re-parse Docker image: {str(e)}")
            raise LLMError(f"Failed to re-parse Docker image: {str(e)}")
    
    async def get_supported_registries(self) -> Dict[str, Any]:
        """
        Get list of supported Docker registries.
        
        Returns:
            Supported registries information
        """
        try:
            registries = [
                {
                    "name": "dockerhub",
                    "display_name": "Docker Hub",
                    "url_pattern": "https://hub.docker.com/r/{image}/tags",
                    "description": "Official Docker Hub registry"
                },
                {
                    "name": "ecr",
                    "display_name": "Amazon ECR",
                    "url_pattern": "https://{account_id}.dkr.ecr.{region}.amazonaws.com/{repository}",
                    "description": "Amazon Elastic Container Registry"
                },
                {
                    "name": "github",
                    "display_name": "GitHub Container Registry",
                    "url_pattern": "https://ghcr.io/{owner}/{repository}",
                    "description": "GitHub Container Registry"
                },
                {
                    "name": "quay",
                    "display_name": "Quay.io",
                    "url_pattern": "https://quay.io/repository/{namespace}/{repository}",
                    "description": "Quay.io container registry"
                },
                {
                    "name": "gcr",
                    "display_name": "Google Container Registry",
                    "url_pattern": "https://gcr.io/{project}/{image}",
                    "description": "Google Container Registry"
                }
            ]
            
            return {"registries": registries}
            
        except Exception as e:
            logger.error(f"Failed to get supported registries: {str(e)}")
            raise ValidationError("Failed to retrieve supported registries")
    
    # Helper methods
    
    async def _get_image_by_id(self, image_id: str) -> Optional[DockerImage]:
        """Get image by ID."""
        import uuid
        try:
            # Convert string to UUID for proper comparison
            uuid_obj = uuid.UUID(image_id)
            result = await self.db.execute(
                select(DockerImage).where(DockerImage.id == uuid_obj).where(DockerImage.is_active == True)
            )
            return result.scalar_one_or_none()
        except ValueError:
            # Invalid UUID format
            return None
    
    async def _get_image_by_name_tag(
        self,
        user_id: str,
        image_name: str,
        image_tag: str,
        registry_url: str
    ) -> Optional[DockerImage]:
        """Get image by user ID, name, tag, and registry URL."""
        import uuid
        try:
            user_uuid = uuid.UUID(user_id)
        except ValueError:
            return None
        
        result = await self.db.execute(
            select(DockerImage)
            .where(DockerImage.user_id == user_uuid)
            .where(DockerImage.image_name == image_name)
            .where(DockerImage.image_tag == image_tag)
            .where(DockerImage.registry_url == registry_url)
            .where(DockerImage.is_active == True)
        )
        return result.scalar_one_or_none()
    
    def _image_to_dict(self, image: DockerImage) -> Dict[str, Any]:
        """Convert image to dictionary."""
        return {
            "id": str(image.id),
            "registry_url": image.registry_url,
            "image_name": image.image_name,
            "image_tag": image.image_tag,
            "registry_type": image.registry_type,
            "image_digest": image.image_digest,
            "image_size": image.image_size,
            "architecture": image.architecture,
            "os_type": image.os_type,
            "description": image.description,
            "parsed_data": image.parsed_data,
            "llm_provider": image.llm_provider,
            "created_at": image.created_at.isoformat(),
            "updated_at": image.updated_at.isoformat()
        }