"""
Tests for Docker images endpoints.
"""

import pytest
from httpx import AsyncClient
from unittest.mock import patch, MagicMock

from app.models.docker import DockerImage


class TestDockerImages:
    """Test Docker images endpoints."""
    
    @pytest.mark.asyncio
    async def test_parse_docker_image(self, client: AsyncClient, test_user_token, mock_llm_service):
        """Test parsing a Docker image."""
        # Configure the mock to return proper data as an awaitable
        from unittest.mock import AsyncMock
        
        mock_llm_service.parse_docker_registry_page = AsyncMock(return_value={
            "image_name": "ubuntu",
            "image_tag": "latest",
            "image_digest": "sha256:abc123",
            "size": 25000000,
            "architecture": "amd64",
            "os": "linux",
            "description": "Ubuntu OS",
            "llm_provider": "openrouter"
        })
        mock_llm_service.extract_image_name_from_url = MagicMock(return_value="ubuntu")
        mock_llm_service.get_registry_type_from_url = MagicMock(return_value="dockerhub")
        
        with patch('app.services.docker_service.llm_service', mock_llm_service):
            response = await client.post(
                "/api/v1/docker/parse",
                headers={"Authorization": f"Bearer {test_user_token}"},
                json={
                    "registry_url": "https://registry.hub.docker.com/_/ubuntu",
                    "llm_provider": "openrouter"
                }
            )
            
            assert response.status_code == 201
            data = response.json()
            assert "id" in data
            assert data["registry_url"] == "https://registry.hub.docker.com/_/ubuntu"
            assert data["image_name"] == "ubuntu"
            assert data["registry_type"] == "dockerhub"
            assert "parsed_data" in data
    
    @pytest.mark.asyncio
    async def test_parse_docker_image_unauthorized(self, client: AsyncClient):
        """Test parsing a Docker image without authorization."""
        response = await client.post(
            "/api/v1/docker/parse",
            json={
                "registry_url": "https://registry.hub.docker.com/_/ubuntu",
                "llm_provider": "openrouter"
            }
        )
        
        assert response.status_code == 403
    
    @pytest.mark.asyncio
    async def test_parse_docker_image_invalid_url(self, client: AsyncClient, test_user_token):
        """Test parsing a Docker image with invalid URL."""
        response = await client.post(
            "/api/v1/docker/parse",
            headers={"Authorization": f"Bearer {test_user_token}"},
            json={
                "registry_url": "invalid-url",
                "llm_provider": "openrouter"
            }
        )
        
        assert response.status_code == 422
    
    @pytest.mark.asyncio
    async def test_get_docker_images(self, client: AsyncClient, test_user_token, test_docker_image):
        """Test getting Docker images."""
        response = await client.get(
            "/api/v1/docker/",
            headers={"Authorization": f"Bearer {test_user_token}"}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert "images" in data
        assert "total" in data
        assert "page" in data
        assert "size" in data
        assert len(data["images"]) >= 1
        assert data["total"] >= 1
    
    @pytest.mark.asyncio
    async def test_get_docker_images_unauthorized(self, client: AsyncClient):
        """Test getting Docker images without authorization."""
        response = await client.get("/api/v1/docker/")
        
        assert response.status_code == 403
    
    @pytest.mark.asyncio
    async def test_get_docker_image(self, client: AsyncClient, test_user_token, test_docker_image):
        """Test getting a specific Docker image."""
        response = await client.get(
            f"/api/v1/docker/{test_docker_image.id}",
            headers={"Authorization": f"Bearer {test_user_token}"}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == str(test_docker_image.id)
        assert data["image_name"] == test_docker_image.image_name
        assert data["image_tag"] == test_docker_image.image_tag
    
    @pytest.mark.asyncio
    async def test_get_docker_image_not_found(self, client: AsyncClient, test_user_token):
        """Test getting a Docker image that doesn't exist."""
        response = await client.get(
            "/api/v1/docker/00000000-0000-0000-0000-000000000000",
            headers={"Authorization": f"Bearer {test_user_token}"}
        )
        
        assert response.status_code == 404
    
    @pytest.mark.asyncio
    async def test_get_docker_image_unauthorized(self, client: AsyncClient, test_docker_image):
        """Test getting a Docker image without authorization."""
        response = await client.get(f"/api/v1/docker/{test_docker_image.id}")
        
        assert response.status_code == 403
    
    @pytest.mark.asyncio
    async def test_update_docker_image(self, client: AsyncClient, test_user_token, test_docker_image):
        """Test updating a Docker image."""
        response = await client.put(
            f"/api/v1/docker/{test_docker_image.id}",
            headers={"Authorization": f"Bearer {test_user_token}"},
            json={
                "description": "Updated description"
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == str(test_docker_image.id)
        assert data["description"] == "Updated description"
    
    @pytest.mark.asyncio
    async def test_update_docker_image_not_found(self, client: AsyncClient, test_user_token):
        """Test updating a Docker image that doesn't exist."""
        response = await client.put(
            "/api/v1/docker/00000000-0000-0000-0000-000000000000",
            headers={"Authorization": f"Bearer {test_user_token}"},
            json={
                "description": "Updated description"
            }
        )
        
        assert response.status_code == 404
    
    @pytest.mark.asyncio
    async def test_update_docker_image_unauthorized(self, client: AsyncClient, test_docker_image):
        """Test updating a Docker image without authorization."""
        response = await client.put(
            f"/api/v1/docker/{test_docker_image.id}",
            json={
                "description": "Updated description"
            }
        )
        
        assert response.status_code == 403
    
    @pytest.mark.asyncio
    async def test_delete_docker_image(self, client: AsyncClient, test_user_token, test_docker_image):
        """Test deleting a Docker image."""
        response = await client.delete(
            f"/api/v1/docker/{test_docker_image.id}",
            headers={"Authorization": f"Bearer {test_user_token}"}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["message"] == "Docker image deleted successfully"
        
        # Verify the image is deleted
        get_response = await client.get(
            f"/api/v1/docker/{test_docker_image.id}",
            headers={"Authorization": f"Bearer {test_user_token}"}
        )
        
        assert get_response.status_code == 404
    
    @pytest.mark.asyncio
    async def test_delete_docker_image_not_found(self, client: AsyncClient, test_user_token):
        """Test deleting a Docker image that doesn't exist."""
        response = await client.delete(
            "/api/v1/docker/00000000-0000-0000-0000-000000000000",
            headers={"Authorization": f"Bearer {test_user_token}"}
        )
        
        assert response.status_code == 404
    
    @pytest.mark.asyncio
    async def test_delete_docker_image_unauthorized(self, client: AsyncClient, test_docker_image):
        """Test deleting a Docker image without authorization."""
        response = await client.delete(f"/api/v1/docker/{test_docker_image.id}")
        
        assert response.status_code == 403  # This endpoint requires authentication
    
    @pytest.mark.asyncio
    async def test_get_supported_registries(self, client: AsyncClient, test_user_token):
        """Test getting supported registries."""
        response = await client.get(
            "/api/v1/docker/registries/supported",
            headers={"Authorization": f"Bearer {test_user_token}"}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert "registries" in data
        assert len(data["registries"]) >= 1
        
        # Check that dockerhub is in the list
        registry_names = [r["name"] for r in data["registries"]]
        assert "dockerhub" in registry_names
    
    @pytest.mark.asyncio
    async def test_get_supported_registries_unauthorized(self, client: AsyncClient):
        """Test getting supported registries without authorization."""
        response = await client.get("/api/v1/docker/registries/supported")
        
        assert response.status_code == 403
    
    @pytest.mark.asyncio
    async def test_get_parse_progress(self, client: AsyncClient, test_user_token, test_docker_image):
        """Test getting parse progress."""
        response = await client.get(
            f"/api/v1/docker/{test_docker_image.id}/progress",
            headers={"Authorization": f"Bearer {test_user_token}"}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert "image_id" in data
        assert "status" in data
        assert "progress_percentage" in data
        assert "current_step" in data
        assert "started_at" in data
        assert "estimated_completion" in data
    
    @pytest.mark.asyncio
    async def test_get_parse_progress_not_found(self, client: AsyncClient, test_user_token):
        """Test getting parse progress for an image that doesn't exist."""
        response = await client.get(
            "/api/v1/docker/00000000-0000-0000-0000-000000000000/progress",
            headers={"Authorization": f"Bearer {test_user_token}"}
        )
        
        assert response.status_code == 404
    
    @pytest.mark.asyncio
    async def test_get_parse_progress_unauthorized(self, client: AsyncClient, test_docker_image):
        """Test getting parse progress without authorization."""
        response = await client.get(f"/api/v1/docker/{test_docker_image.id}/progress")
        
        assert response.status_code == 403
    
    @pytest.mark.asyncio
    async def test_get_llm_providers(self, client: AsyncClient, test_user_token):
        """Test getting LLM providers."""
        response = await client.get(
            "/api/v1/docker/llm-providers",
            headers={"Authorization": f"Bearer {test_user_token}"}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert "providers" in data
        assert len(data["providers"]) >= 1
        
        # Check that openrouter is in the list
        provider_names = [p["name"] for p in data["providers"]]
        assert "openrouter" in provider_names
    
    @pytest.mark.asyncio
    async def test_get_llm_providers_unauthorized(self, client: AsyncClient):
        """Test getting LLM providers without authorization."""
        response = await client.get("/api/v1/docker/llm-providers")
        
        assert response.status_code == 403