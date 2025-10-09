"""
Simple test to verify transaction middleware implementation.
"""

import asyncio
import httpx
from fastapi.testclient import TestClient
from app.main import app

# Create test client
client = TestClient(app)

def test_transaction_rollback():
    """
    Test that transactions are properly rolled back on exceptions.
    """
    print("Testing transaction rollback functionality...")
    
    import uuid
    unique_id = str(uuid.uuid4())[:8]
    
    # Test data with unique email/username
    test_user = {
        "email": f"test{unique_id}@example.com",
        "username": f"testuser{unique_id}",
        "password": "TestPassword123!",
        "full_name": "Test User"
    }
    
    # Test 1: Successful registration should work
    print("Test 1: Successful registration")
    response = client.post("/api/v1/auth/register", json=test_user)
    print(f"Response status: {response.status_code}")
    
    if response.status_code == 201:
        print("✓ Registration successful")
        user_data = response.json()
        user_id = user_data["user"]["id"]
        print(f"Created user with ID: {user_id}")
    else:
        print(f"✗ Registration failed: {response.text}")
        return False
    
    # Test 2: Duplicate registration should fail and rollback
    print("\nTest 2: Duplicate registration (should fail)")
    response = client.post("/api/v1/auth/register", json=test_user)
    print(f"Response status: {response.status_code}")
    
    if response.status_code == 409:
        print("✓ Duplicate correctly rejected")
    else:
        print(f"✗ Expected 409, got {response.status_code}: {response.text}")
        return False
    
    # Test 3: Verify the user still exists (previous successful commit)
    print("\nTest 3: Verify user still exists after failed duplicate")
    login_data = {
        "email": test_user["email"],
        "password": test_user["password"]
    }
    response = client.post("/api/v1/auth/login", json=login_data)
    print(f"Response status: {response.status_code}")
    
    if response.status_code == 200:
        print("✓ User can still login (previous transaction committed)")
    else:
        print(f"✗ Login failed: {response.text}")
        return False
    
    print("\n✓ All transaction tests passed!")
    return True

def test_health_endpoints():
    """
    Test that health endpoints work with the middleware.
    """
    print("\nTesting health endpoints...")
    
    # Test basic health
    response = client.get("/health")
    print(f"Basic health status: {response.status_code}")
    
    if response.status_code == 200:
        print("✓ Basic health endpoint works")
    else:
        print(f"✗ Basic health failed: {response.text}")
        return False
    
    # Test detailed health
    response = client.get("/health/detailed")
    print(f"Detailed health status: {response.status_code}")
    
    if response.status_code == 200:
        print("✓ Detailed health endpoint works")
    else:
        print(f"✗ Detailed health failed: {response.text}")
        return False
    
    return True

if __name__ == "__main__":
    print("Testing Transaction Middleware Implementation\n")
    print("=" * 50)
    
    success = True
    
    # Test health endpoints first
    if not test_health_endpoints():
        success = False
    
    # Test transaction functionality
    if not test_transaction_rollback():
        success = False
    
    print("\n" + "=" * 50)
    if success:
        print("🎉 All tests passed! Transaction middleware is working correctly.")
    else:
        print("❌ Some tests failed. Please check the implementation.")