"""
Tests for AMI conversions endpoints.
"""

import pytest
from httpx import AsyncClient
from unittest.mock import patch, MagicMock

from app.models.conversion import AMIConversion


class TestAMIConversions:
    """Test AMI conversions endpoints."""
    
    @pytest.mark.asyncio
    async def test_create_conversion(
        self, 
        client: AsyncClient, 
        test_user_token, 
        test_docker_image, 
        test_aws_credential,
        mock_aws_service
    ):
        """Test creating an AMI conversion."""
        with patch('app.services.conversion_service.AWSService', return_value=mock_aws_service), \
             patch('app.services.conversion_service.ConversionService._run_conversion_background') as mock_background:
            response = await client.post(
                "/api/v1/conversions/",
                headers={"Authorization": f"Bearer {test_user_token}"},
                json={
                    "docker_image_id": str(test_docker_image.id),
                    "aws_credential_id": str(test_aws_credential.id),
                    "conversion_name": "Test-Conversion",
                    "instance_type": "t3.micro",
                    "region": "us-east-1"
                }
            )
            
            assert response.status_code == 201
            data = response.json()
            assert "id" in data
            assert data["docker_image_id"] == str(test_docker_image.id)
            assert data["aws_credential_id"] == str(test_aws_credential.id)
            assert data["conversion_name"] == "Test-Conversion"
            assert data["instance_type"] == "t3.micro"
            assert data["region"] == "us-east-1"
            assert data["status"] == "pending"
    
    @pytest.mark.asyncio
    async def test_create_conversion_unauthorized(self, client: AsyncClient, test_docker_image, test_aws_credential):
        """Test creating an AMI conversion without authorization."""
        response = await client.post(
            "/api/v1/conversions/",
            json={
                "docker_image_id": str(test_docker_image.id),
                "aws_credential_id": str(test_aws_credential.id),
                "conversion_name": "Test-Conversion",
                "instance_type": "t3.micro",
                "region": "us-east-1"
            }
        )
        
        assert response.status_code == 403
    
    @pytest.mark.asyncio
    async def test_create_conversion_invalid_docker_image(
        self, 
        client: AsyncClient, 
        test_user_token, 
        test_aws_credential
    ):
        """Test creating an AMI conversion with invalid Docker image ID."""
        response = await client.post(
            "/api/v1/conversions/",
            headers={"Authorization": f"Bearer {test_user_token}"},
            json={
                "docker_image_id": "00000000-0000-0000-0000-000000000000",
                "aws_credential_id": str(test_aws_credential.id),
                "conversion_name": "Test-Conversion",
                "instance_type": "t3.micro",
                "region": "us-east-1"
            }
        )
        
        assert response.status_code == 404
    
    @pytest.mark.asyncio
    async def test_create_conversion_invalid_aws_credential(
        self, 
        client: AsyncClient, 
        test_user_token, 
        test_docker_image
    ):
        """Test creating an AMI conversion with invalid AWS credential ID."""
        response = await client.post(
            "/api/v1/conversions/",
            headers={"Authorization": f"Bearer {test_user_token}"},
            json={
                "docker_image_id": str(test_docker_image.id),
                "aws_credential_id": "00000000-0000-0000-0000-000000000000",
                "conversion_name": "Test-Conversion",
                "instance_type": "t3.micro",
                "region": "us-east-1"
            }
        )
        
        assert response.status_code == 404
    
    @pytest.mark.asyncio
    async def test_get_conversions(self, client: AsyncClient, test_user_token, test_ami_conversion):
        """Test getting AMI conversions."""
        response = await client.get(
            "/api/v1/conversions/",
            headers={"Authorization": f"Bearer {test_user_token}"}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert "conversions" in data
        assert "total" in data
        assert "page" in data
        assert "size" in data
        assert len(data["conversions"]) >= 1
        assert data["total"] >= 1
    
    @pytest.mark.asyncio
    async def test_get_conversions_unauthorized(self, client: AsyncClient):
        """Test getting AMI conversions without authorization."""
        response = await client.get("/api/v1/conversions/")
        
        assert response.status_code == 403
    
    @pytest.mark.asyncio
    async def test_get_conversion(self, client: AsyncClient, test_user_token, test_ami_conversion):
        """Test getting a specific AMI conversion."""
        response = await client.get(
            f"/api/v1/conversions/{test_ami_conversion.id}",
            headers={"Authorization": f"Bearer {test_user_token}"}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == str(test_ami_conversion.id)
        assert data["conversion_name"] == test_ami_conversion.conversion_name
        assert data["status"] == test_ami_conversion.status
    
    @pytest.mark.asyncio
    async def test_get_conversion_not_found(self, client: AsyncClient, test_user_token):
        """Test getting an AMI conversion that doesn't exist."""
        response = await client.get(
            "/api/v1/conversions/00000000-0000-0000-0000-000000000000",
            headers={"Authorization": f"Bearer {test_user_token}"}
        )
        
        assert response.status_code == 404
    
    @pytest.mark.asyncio
    async def test_get_conversion_unauthorized(self, client: AsyncClient, test_ami_conversion):
        """Test getting an AMI conversion without authorization."""
        response = await client.get(f"/api/v1/conversions/{test_ami_conversion.id}")
        
        assert response.status_code == 403
    
    @pytest.mark.asyncio
    async def test_update_conversion(self, client: AsyncClient, test_user_token, test_ami_conversion):
        """Test updating an AMI conversion."""
        response = await client.put(
            f"/api/v1/conversions/{test_ami_conversion.id}",
            headers={"Authorization": f"Bearer {test_user_token}"},
            json={
                "conversion_name": "Updated-Conversion-Name"
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == str(test_ami_conversion.id)
        assert data["conversion_name"] == "Updated-Conversion-Name"
    
    @pytest.mark.asyncio
    async def test_update_conversion_not_found(self, client: AsyncClient, test_user_token):
        """Test updating an AMI conversion that doesn't exist."""
        response = await client.put(
            "/api/v1/conversions/00000000-0000-0000-0000-000000000000",
            headers={"Authorization": f"Bearer {test_user_token}"},
            json={
                "conversion_name": "Updated-Conversion-Name"
            }
        )
        
        assert response.status_code == 404
    
    @pytest.mark.asyncio
    async def test_update_conversion_unauthorized(self, client: AsyncClient, test_ami_conversion):
        """Test updating an AMI conversion without authorization."""
        response = await client.put(
            f"/api/v1/conversions/{test_ami_conversion.id}",
            json={
                "conversion_name": "Updated Conversion Name"
            }
        )
        
        assert response.status_code == 403
    
    @pytest.mark.asyncio
    async def test_cancel_conversion(self, client: AsyncClient, test_user_token, test_ami_conversion):
        """Test cancelling an AMI conversion."""
        response = await client.post(
            f"/api/v1/conversions/{test_ami_conversion.id}/cancel",
            headers={"Authorization": f"Bearer {test_user_token}"}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert "message" in data
    
    @pytest.mark.asyncio
    async def test_cancel_conversion_not_found(self, client: AsyncClient, test_user_token):
        """Test cancelling an AMI conversion that doesn't exist."""
        response = await client.post(
            "/api/v1/conversions/00000000-0000-0000-0000-000000000000/cancel",
            headers={"Authorization": f"Bearer {test_user_token}"}
        )
        
        assert response.status_code == 404
    
    @pytest.mark.asyncio
    async def test_cancel_conversion_unauthorized(self, client: AsyncClient, test_ami_conversion):
        """Test cancelling an AMI conversion without authorization."""
        response = await client.post(f"/api/v1/conversions/{test_ami_conversion.id}/cancel")
        
        assert response.status_code == 403
    
    @pytest.mark.asyncio
    async def test_get_base_ami_options(self, client: AsyncClient, test_user_token):
        """Test getting base AMI options."""
        response = await client.post(
            "/api/v1/conversions/base-ami-options",
            headers={"Authorization": f"Bearer {test_user_token}"},
            json={
                "os_type": "linux",
                "os_version": "ubuntu-20.04",
                "architecture": "x86_64",
                "region": "us-east-1"
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        assert "base_amis" in data
        assert len(data["base_amis"]) >= 1
    
    @pytest.mark.asyncio
    async def test_get_base_ami_options_unauthorized(self, client: AsyncClient):
        """Test getting base AMI options without authorization."""
        response = await client.post(
            "/api/v1/conversions/base-ami-options",
            json={
                "os_type": "linux",
                "os_version": "ubuntu-20.04",
                "architecture": "x86_64",
                "region": "us-east-1"
            }
        )
        
        assert response.status_code == 403
    
    @pytest.mark.asyncio
    async def test_get_instance_types(self, client: AsyncClient, test_user_token):
        """Test getting available instance types."""
        response = await client.get(
            "/api/v1/conversions/instance-types",
            headers={"Authorization": f"Bearer {test_user_token}"},
            params={"region": "us-east-1"}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert "instance_types" in data
        assert "region" in data
        assert len(data["instance_types"]) >= 1
    
    @pytest.mark.asyncio
    async def test_get_instance_types_unauthorized(self, client: AsyncClient):
        """Test getting available instance types without authorization."""
        response = await client.get(
            "/api/v1/conversions/instance-types",
            params={"region": "us-east-1"}
        )
        
        assert response.status_code == 403