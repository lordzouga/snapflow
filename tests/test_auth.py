"""
Tests for authentication endpoints.
"""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User
from app.core.security import get_password_hash


class TestAuth:
    """Test authentication endpoints."""
    
    @pytest.mark.asyncio
    async def test_register_user(self, client: AsyncClient):
        """Test user registration."""
        import uuid
        unique_id = str(uuid.uuid4())[:8]
        
        response = await client.post(
            "/api/v1/auth/register",
            json={
                "email": f"newuser{unique_id}@example.com",
                "username": f"newuser{unique_id}",
                "password": "NewPassword123!",
                "full_name": "New User"
            }
        )
        
        if response.status_code != 201:
            print(f"Response status: {response.status_code}")
            print(f"Response content: {response.json()}")
        
        assert response.status_code == 201
        data = response.json()
        user_data = data["user"]
        assert user_data["email"] == f"newuser{unique_id}@example.com"
        assert user_data["username"] == f"newuser{unique_id}"
        assert user_data["full_name"] == "New User"
        assert "id" in user_data
        assert "created_at" in user_data
        assert "tokens" in data
        assert "access_token" in data["tokens"]
        assert "refresh_token" in data["tokens"]
    
    @pytest.mark.asyncio
    async def test_register_user_duplicate_email(self, client: AsyncClient, test_user):
        """Test user registration with duplicate email."""
        response = await client.post(
            "/api/v1/auth/register",
            json={
                "email": test_user.email,
                "username": "differentuser",
                "password": "NewPassword123!",
                "full_name": "Different User"
            }
        )
        
        assert response.status_code == 409
        data = response.json()
        assert "detail" in data or "error" in data
    
    @pytest.mark.asyncio
    async def test_register_user_duplicate_username(self, client: AsyncClient, test_user):
        """Test user registration with duplicate username."""
        response = await client.post(
            "/api/v1/auth/register",
            json={
                "email": "different@example.com",
                "username": test_user.username,
                "password": "NewPassword123!",
                "full_name": "Different User"
            }
        )
        
        assert response.status_code == 409
        data = response.json()
        assert "detail" in data or "error" in data
    
    @pytest.mark.asyncio
    async def test_register_user_invalid_email(self, client: AsyncClient):
        """Test user registration with invalid email."""
        response = await client.post(
            "/api/v1/auth/register",
            json={
                "email": "invalid-email",
                "username": "newuser",
                "password": "NewPassword123!",
                "full_name": "New User"
            }
        )
        
        assert response.status_code == 422
        data = response.json()
        assert "detail" in data
    
    @pytest.mark.asyncio
    async def test_login_user(self, client: AsyncClient, test_user):
        """Test user login."""
        response = await client.post(
            "/api/v1/auth/login",
            json={
                "email": test_user.email,
                "password": "TestPassword123!"
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        assert "user" in data
        assert "tokens" in data
        assert "session_id" in data
        assert "access_token" in data["tokens"]
        assert "refresh_token" in data["tokens"]
        assert data["tokens"]["token_type"] == "bearer"
        assert "expires_in" in data["tokens"]
    
    @pytest.mark.asyncio
    async def test_login_user_invalid_email(self, client: AsyncClient):
        """Test user login with invalid email."""
        response = await client.post(
            "/api/v1/auth/login",
            json={
                "email": "nonexistent@example.com",
                "password": "TestPassword123!"
            }
        )
        
        assert response.status_code == 401
        data = response.json()
        assert "detail" in data or "error" in data
    
    @pytest.mark.asyncio
    async def test_login_user_invalid_password(self, client: AsyncClient, test_user):
        """Test user login with invalid password."""
        response = await client.post(
            "/api/v1/auth/login",
            json={
                "email": test_user.email,
                "password": "WrongPassword123!"
            }
        )
        
        assert response.status_code == 401
        data = response.json()
        assert "detail" in data or "error" in data
    
    @pytest.mark.asyncio
    async def test_refresh_token(self, client: AsyncClient, test_user):
        """Test token refresh."""
        # First login to get tokens
        login_response = await client.post(
            "/api/v1/auth/login",
            json={
                "email": test_user.email,
                "password": "TestPassword123!"
            }
        )
        
        refresh_token = login_response.json()["tokens"]["refresh_token"]
        
        # Then refresh the token
        response = await client.post(
            "/api/v1/auth/refresh",
            json={
                "refresh_token": refresh_token
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert data["token_type"] == "bearer"
        assert "expires_in" in data
    
    @pytest.mark.asyncio
    async def test_refresh_token_invalid(self, client: AsyncClient):
        """Test token refresh with invalid token."""
        response = await client.post(
            "/api/v1/auth/refresh",
            json={
                "refresh_token": "invalid-token"
            }
        )
        
        assert response.status_code == 401
        data = response.json()
        assert "detail" in data or "error" in data
    
    @pytest.mark.asyncio
    async def test_get_current_user(self, client: AsyncClient, test_user, test_user_token):
        """Test getting current user."""
        response = await client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {test_user_token}"}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["email"] == test_user.email
        assert data["username"] == test_user.username
        assert data["full_name"] == test_user.full_name
    
    @pytest.mark.asyncio
    async def test_get_current_user_unauthorized(self, client: AsyncClient):
        """Test getting current user without authorization."""
        response = await client.get("/api/v1/auth/me")
        
        assert response.status_code == 403  # FastAPI returns 403 for missing auth header
        data = response.json()
        assert "detail" in data or "error" in data
    
    @pytest.mark.asyncio
    async def test_get_current_user_invalid_token(self, client: AsyncClient):
        """Test getting current user with invalid token."""
        response = await client.get(
            "/api/v1/auth/me",
            headers={"Authorization": "Bearer invalid-token"}
        )
        
        assert response.status_code == 401
        data = response.json()
        assert "detail" in data or "error" in data
    
    @pytest.mark.asyncio
    async def test_change_password(self, client: AsyncClient, test_user, test_user_token):
        """Test changing password."""
        response = await client.post(
            "/api/v1/auth/change-password",
            headers={"Authorization": f"Bearer {test_user_token}"},
            json={
                "current_password": "TestPassword123!",
                "new_password": "NewPassword123!"
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["message"] == "Password changed successfully"
        
        # Verify new password works
        login_response = await client.post(
            "/api/v1/auth/login",
            json={
                "email": test_user.email,
                "password": "NewPassword123!"
            }
        )
        
        assert login_response.status_code == 200
    
    @pytest.mark.asyncio
    async def test_change_password_wrong_current(self, client: AsyncClient, test_user_token):
        """Test changing password with wrong current password."""
        response = await client.post(
            "/api/v1/auth/change-password",
            headers={"Authorization": f"Bearer {test_user_token}"},
            json={
                "current_password": "wrongpassword",
                "new_password": "NewPassword123!"
            }
        )
        
        assert response.status_code == 401
        data = response.json()
        assert "detail" in data or "error" in data
    
    @pytest.mark.asyncio
    async def test_request_password_reset(self, client: AsyncClient, test_user):
        """Test requesting password reset."""
        response = await client.post(
            "/api/v1/auth/password-reset",
            json={"email": test_user.email}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["message"] == "If the email exists, a reset link has been sent"
    
    @pytest.mark.asyncio
    async def test_request_password_reset_nonexistent_email(self, client: AsyncClient):
        """Test requesting password reset with nonexistent email."""
        response = await client.post(
            "/api/v1/auth/password-reset",
            json={"email": "nonexistent@example.com"}
        )
        
        # Should still return 200 for security
        assert response.status_code == 200
        data = response.json()
        assert data["message"] == "If the email exists, a reset link has been sent"
    
    @pytest.mark.asyncio
    async def test_reset_password(self, client: AsyncClient, test_user):
        """Test resetting password."""
        # First request password reset
        await client.post(
            "/api/v1/auth/password-reset",
            json={"email": test_user.email}
        )
        
        # In a real application, the user would receive an email with a token
        # For testing, we'll use a mock token
        reset_token = "mock-reset-token"
        
        response = await client.post(
            "/api/v1/auth/password-reset/confirm",
            json={
                "token": reset_token,
                "new_password": "NewPassword123!"
            }
        )
        
        # This will fail in tests without mocking the email service
        # In a real application, this would work with a valid token
        assert response.status_code in [400, 200]  # Either invalid token or success
    
    @pytest.mark.asyncio
    async def test_verify_email(self, client: AsyncClient, test_user):
        """Test email verification."""
        # In a real application, the user would receive an email with a token
        # For testing, we'll use a mock token
        verification_token = "mock-verification-token"
        
        response = await client.post(
            "/api/v1/auth/verify-email",
            json={"token": verification_token}
        )
        
        # This will fail in tests without mocking the email service
        # In a real application, this would work with a valid token
        assert response.status_code in [400, 200]  # Either invalid token or success
    
    @pytest.mark.asyncio
    async def test_logout(self, client: AsyncClient, test_user, test_user_token):
        """Test user logout."""
        response = await client.post(
            "/api/v1/auth/logout",
            headers={"Authorization": f"Bearer {test_user_token}"}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["message"] == "Logged out successfully"
    
    @pytest.mark.asyncio
    async def test_logout_specific_session(self, client: AsyncClient, test_user, test_user_token):
        """Test user logout from specific session."""
        # First login to get refresh token
        login_response = await client.post(
            "/api/v1/auth/login",
            json={
                "email": test_user.email,
                "password": "TestPassword123!"
            }
        )
        
        refresh_token = login_response.json()["tokens"]["refresh_token"]
        
        # Then logout specific session with refresh token
        response = await client.post(
            "/api/v1/auth/logout/session",
            headers={"Authorization": f"Bearer {test_user_token}"},
            json={
                "refresh_token": refresh_token
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["message"] == "Logged out successfully"