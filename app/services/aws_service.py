"""
AWS service for managing AWS credentials and operations.
"""

import boto3
from typing import Optional, Dict, Any, List
from botocore.exceptions import ClientError, NoCredentialsError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.models.aws import AWSCredential
from app.models.user import User
from app.schemas.aws import (
    AWSCredentialCreate,
    AWSCredentialUpdate
)
from app.core.security import (
    encrypt_sensitive_data,
    decrypt_sensitive_data
)
from app.core.exceptions import (
    ValidationError,
    NotFoundError,
    ConflictError,
    AWSError,
    AuthenticationError
)
from app.core.logging import get_logger, AuditLogger

logger = get_logger(__name__)


class AWSService:
    """
    Service for managing AWS credentials and operations.
    """
    
    def __init__(self, db: AsyncSession):
        self.db = db
    
    async def create_credential(
        self,
        user_id: str,
        credential_data: AWSCredentialCreate,
        client_ip: str = None
    ) -> Dict[str, Any]:
        """
        Create new AWS credentials for a user.
        
        Args:
            user_id: User ID
            credential_data: Credential data
            client_ip: Client IP address
            
        Returns:
            Created credential data
            
        Raises:
            ConflictError: If credential name already exists
            ValidationError: If validation fails
        """
        try:
            # Check if name already exists for this user
            existing = await self._get_credential_by_name(user_id, credential_data.name)
            if existing:
                raise ConflictError(f"Credential with name '{credential_data.name}' already exists")
            
            # If this is set as default, unset other defaults
            if credential_data.is_default:
                await self._unset_default_credentials(user_id)
            
            # Encrypt sensitive data
            encrypted_access_key = encrypt_sensitive_data(credential_data.aws_access_key_id)
            encrypted_secret_key = encrypt_sensitive_data(credential_data.aws_secret_access_key)
            encrypted_session_token = None
            if credential_data.aws_session_token:
                encrypted_session_token = encrypt_sensitive_data(credential_data.aws_session_token)
            
            # Create credential
            credential = AWSCredential(
                user_id=user_id,
                name=credential_data.name,
                aws_access_key_id_encrypted=encrypted_access_key,
                aws_secret_access_key_encrypted=encrypted_secret_key,
                aws_session_token_encrypted=encrypted_session_token,
                aws_region=credential_data.aws_region,
                description=credential_data.description,
                is_default=credential_data.is_default
            )
            
            self.db.add(credential)
            await self.db.commit()
            await self.db.refresh(credential)
            
            # Log the creation
            AuditLogger.log_action(
                user_id=user_id,
                action="aws_credential_created",
                resource_type="aws_credential",
                resource_id=str(credential.id),
                details={"name": credential_data.name, "region": credential_data.aws_region},
                client_ip=client_ip
            )
            
            return self._credential_to_dict(credential)
            
        except (ConflictError, ValidationError):
            raise
        except Exception as e:
            await self.db.rollback()
            logger.error(f"Failed to create AWS credential: {str(e)}")
            raise ValidationError("Failed to create AWS credential")
    
    async def get_credentials(
        self,
        user_id: str,
        page: int = 1,
        size: int = 20
    ) -> Dict[str, Any]:
        """
        Get all AWS credentials for a user.
        
        Args:
            user_id: User ID
            page: Page number
            size: Page size
            
        Returns:
            List of credentials
        """
        try:
            # Calculate offset
            offset = (page - 1) * size
            
            # Get credentials
            result = await self.db.execute(
                select(AWSCredential)
                .where(AWSCredential.user_id == user_id)
                .where(AWSCredential.is_active == True)
                .order_by(AWSCredential.is_default.desc(), AWSCredential.created_at.desc())
                .offset(offset)
                .limit(size)
            )
            credentials = result.scalars().all()
            
            # Get total count
            count_result = await self.db.execute(
                select(AWSCredential)
                .where(AWSCredential.user_id == user_id)
                .where(AWSCredential.is_active == True)
            )
            total = len(count_result.scalars().all())
            
            return {
                "credentials": [self._credential_to_dict(cred) for cred in credentials],
                "total": total,
                "page": page,
                "size": size
            }
            
        except Exception as e:
            logger.error(f"Failed to get AWS credentials: {str(e)}")
            raise ValidationError("Failed to retrieve AWS credentials")
    
    async def get_credential(
        self,
        user_id: str,
        credential_id: str
    ) -> Dict[str, Any]:
        """
        Get a specific AWS credential.
        
        Args:
            user_id: User ID
            credential_id: Credential ID
            
        Returns:
            Credential data
            
        Raises:
            NotFoundError: If credential not found
        """
        try:
            credential = await self._get_credential_by_id(credential_id)
            if not credential or credential.user_id != user_id:
                raise NotFoundError("AWS credential not found")
            
            return self._credential_to_dict(credential)
            
        except NotFoundError:
            raise
        except Exception as e:
            logger.error(f"Failed to get AWS credential: {str(e)}")
            raise ValidationError("Failed to retrieve AWS credential")
    
    async def update_credential(
        self,
        user_id: str,
        credential_id: str,
        update_data: AWSCredentialUpdate,
        client_ip: str = None
    ) -> Dict[str, Any]:
        """
        Update an AWS credential.
        
        Args:
            user_id: User ID
            credential_id: Credential ID
            update_data: Update data
            client_ip: Client IP address
            
        Returns:
            Updated credential data
            
        Raises:
            NotFoundError: If credential not found
            ConflictError: If name already exists
        """
        try:
            credential = await self._get_credential_by_id(credential_id)
            if not credential or credential.user_id != user_id:
                raise NotFoundError("AWS credential not found")
            
            # Check if name is being changed and if it conflicts
            if update_data.name and update_data.name != credential.name:
                existing = await self._get_credential_by_name(user_id, update_data.name)
                if existing:
                    raise ConflictError(f"Credential with name '{update_data.name}' already exists")
            
            # If this is being set as default, unset other defaults
            if update_data.is_default and not credential.is_default:
                await self._unset_default_credentials(user_id)
            
            # Update fields
            update_dict = update_data.dict(exclude_unset=True)
            
            # Handle sensitive data
            if "aws_access_key_id" in update_dict:
                update_dict["aws_access_key_id_encrypted"] = encrypt_sensitive_data(
                    update_dict.pop("aws_access_key_id")
                )
            
            if "aws_secret_access_key" in update_dict:
                update_dict["aws_secret_access_key_encrypted"] = encrypt_sensitive_data(
                    update_dict.pop("aws_secret_access_key")
                )
            
            if "aws_session_token" in update_dict and update_dict["aws_session_token"]:
                update_dict["aws_session_token_encrypted"] = encrypt_sensitive_data(
                    update_dict.pop("aws_session_token")
                )
            
            # Apply updates
            for field, value in update_dict.items():
                setattr(credential, field, value)
            
            await self.db.commit()
            await self.db.refresh(credential)
            
            # Log the update
            AuditLogger.log_action(
                user_id=user_id,
                action="aws_credential_updated",
                resource_type="aws_credential",
                resource_id=credential_id,
                details={"name": credential.name},
                client_ip=client_ip
            )
            
            return self._credential_to_dict(credential)
            
        except (NotFoundError, ConflictError):
            raise
        except Exception as e:
            await self.db.rollback()
            logger.error(f"Failed to update AWS credential: {str(e)}")
            raise ValidationError("Failed to update AWS credential")
    
    async def delete_credential(
        self,
        user_id: str,
        credential_id: str,
        client_ip: str = None
    ) -> Dict[str, Any]:
        """
        Delete an AWS credential.
        
        Args:
            user_id: User ID
            credential_id: Credential ID
            client_ip: Client IP address
            
        Returns:
            Deletion response
            
        Raises:
            NotFoundError: If credential not found
        """
        try:
            credential = await self._get_credential_by_id(credential_id)
            if not credential or credential.user_id != user_id:
                raise NotFoundError("AWS credential not found")
            
            # Soft delete
            credential.is_active = False
            await self.db.commit()
            
            # Log the deletion
            AuditLogger.log_action(
                user_id=user_id,
                action="aws_credential_deleted",
                resource_type="aws_credential",
                resource_id=credential_id,
                details={"name": credential.name},
                client_ip=client_ip
            )
            
            return {"message": "AWS credential deleted successfully"}
            
        except NotFoundError:
            raise
        except Exception as e:
            await self.db.rollback()
            logger.error(f"Failed to delete AWS credential: {str(e)}")
            raise ValidationError("Failed to delete AWS credential")
    
    async def test_credential(
        self,
        user_id: str,
        credential_id: str,
        client_ip: str = None
    ) -> Dict[str, Any]:
        """
        Test AWS credentials by attempting to call STS GetCallerIdentity.
        
        Args:
            user_id: User ID
            credential_id: Credential ID
            client_ip: Client IP address
            
        Returns:
            Test results
            
        Raises:
            NotFoundError: If credential not found
        """
        try:
            credential = await self._get_credential_by_id(credential_id)
            if not credential or credential.user_id != user_id:
                raise NotFoundError("AWS credential not found")
            
            # Get decrypted credentials
            aws_creds = await self._get_decrypted_credentials(credential)
            
            # Create STS client
            sts_client = boto3.client(
                'sts',
                aws_access_key_id=aws_creds["access_key_id"],
                aws_secret_access_key=aws_creds["secret_access_key"],
                aws_session_token=aws_creds.get("session_token"),
                region_name=credential.aws_region
            )
            
            # Test credentials
            response = sts_client.get_caller_identity()
            
            # Update credential verification status
            credential.mark_verified(response.get("Account"))
            await self.db.commit()
            
            # Log the test
            AuditLogger.log_action(
                user_id=user_id,
                action="aws_credential_tested",
                resource_type="aws_credential",
                resource_id=credential_id,
                details={"name": credential.name, "success": True},
                client_ip=client_ip
            )
            
            return {
                "success": True,
                "message": "Credentials verified successfully",
                "verified_at": credential.updated_at.isoformat(),
                "account_id": response.get("Account"),
                "user_arn": response.get("Arn")
            }
            
        except (ClientError, NoCredentialsError) as e:
            # Mark as failed
            credential.mark_failed()
            await self.db.commit()
            
            # Log the failed test
            AuditLogger.log_action(
                user_id=user_id,
                action="aws_credential_tested",
                resource_type="aws_credential",
                resource_id=credential_id,
                details={"name": credential.name, "success": False, "error": str(e)},
                client_ip=client_ip
            )
            
            return {
                "success": False,
                "message": f"Credential verification failed: {str(e)}",
                "verified_at": credential.updated_at.isoformat()
            }
        except NotFoundError:
            raise
        except Exception as e:
            logger.error(f"Failed to test AWS credential: {str(e)}")
            return {
                "success": False,
                "message": "Credential verification failed due to an unexpected error"
            }
    
    async def get_default_credential(self, user_id: str) -> Optional[Dict[str, Any]]:
        """
        Get the default AWS credential for a user.
        
        Args:
            user_id: User ID
            
        Returns:
            Default credential data or None
        """
        try:
            result = await self.db.execute(
                select(AWSCredential)
                .where(AWSCredential.user_id == user_id)
                .where(AWSCredential.is_default == True)
                .where(AWSCredential.is_active == True)
            )
            credential = result.scalar_one_or_none()
            
            if credential:
                return self._credential_to_dict(credential)
            
            return None
            
        except Exception as e:
            logger.error(f"Failed to get default AWS credential: {str(e)}")
            return None
    
    async def get_boto3_client(
        self,
        user_id: str,
        service: str,
        credential_id: str = None,
        region: str = None
    ):
        """
        Get a boto3 client for a specific service using user's AWS credentials.
        
        Args:
            user_id: User ID
            service: AWS service name (e.g., 'ec2', 's3')
            credential_id: Specific credential ID (optional)
            region: AWS region (optional)
            
        Returns:
            Boto3 client
            
        Raises:
            NotFoundError: If credential not found
            AWSError: If credentials are invalid
        """
        try:
            # Get credential
            if credential_id:
                credential = await self._get_credential_by_id(credential_id)
                if not credential or credential.user_id != user_id:
                    raise NotFoundError("AWS credential not found")
            else:
                # Get default credential
                credential_dict = await self.get_default_credential(user_id)
                if not credential_dict:
                    raise NotFoundError("No default AWS credential found")
                credential = await self._get_credential_by_id(credential_dict["id"])
            
            # Get decrypted credentials
            aws_creds = await self._get_decrypted_credentials(credential)
            
            # Create client
            client_kwargs = {
                "service_name": service,
                "aws_access_key_id": aws_creds["access_key_id"],
                "aws_secret_access_key": aws_creds["secret_access_key"],
                "region_name": region or credential.aws_region
            }
            
            if aws_creds.get("session_token"):
                client_kwargs["aws_session_token"] = aws_creds["session_token"]
            
            return boto3.client(**client_kwargs)
            
        except (NotFoundError, AWSError):
            raise
        except Exception as e:
            logger.error(f"Failed to create boto3 client: {str(e)}")
            raise AWSError(f"Failed to create AWS client: {str(e)}")
    
    # Helper methods
    
    async def _get_credential_by_id(self, credential_id: str) -> Optional[AWSCredential]:
        """Get credential by ID."""
        result = await self.db.execute(
            select(AWSCredential).where(AWSCredential.id == credential_id)
        )
        return result.scalar_one_or_none()
    
    async def _get_credential_by_name(self, user_id: str, name: str) -> Optional[AWSCredential]:
        """Get credential by user ID and name."""
        result = await self.db.execute(
            select(AWSCredential)
            .where(AWSCredential.user_id == user_id)
            .where(AWSCredential.name == name)
            .where(AWSCredential.is_active == True)
        )
        return result.scalar_one_or_none()
    
    async def _unset_default_credentials(self, user_id: str):
        """Unset all default credentials for a user."""
        result = await self.db.execute(
            select(AWSCredential)
            .where(AWSCredential.user_id == user_id)
            .where(AWSCredential.is_default == True)
            .where(AWSCredential.is_active == True)
        )
        credentials = result.scalars().all()
        
        for credential in credentials:
            credential.is_default = False
        
        await self.db.commit()
    
    async def _get_decrypted_credentials(self, credential: AWSCredential) -> Dict[str, str]:
        """Get decrypted AWS credentials."""
        return {
            "access_key_id": decrypt_sensitive_data(credential.aws_access_key_id_encrypted),
            "secret_access_key": decrypt_sensitive_data(credential.aws_secret_access_key_encrypted),
            "session_token": decrypt_sensitive_data(credential.aws_session_token_encrypted) if credential.aws_session_token_encrypted else None
        }
    
    def _credential_to_dict(self, credential: AWSCredential) -> Dict[str, Any]:
        """Convert credential to dictionary (without sensitive data)."""
        return {
            "id": str(credential.id),
            "name": credential.name,
            "aws_region": credential.aws_region,
            "is_default": credential.is_default,
            "description": credential.description,
            "verification_status": credential.verification_status,
            "last_verified": credential.last_verified,
            "created_at": credential.created_at.isoformat(),
            "updated_at": credential.updated_at.isoformat()
        }