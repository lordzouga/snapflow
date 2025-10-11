"""
Pytest configuration for SnapFlow API.
"""

import pytest
import pytest_asyncio
import asyncio
from typing import AsyncGenerator
from httpx import AsyncClient
from fastapi.testclient import TestClient
from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy import create_engine, text
import asyncio

from app.main import app
from app.database import get_async_db
from app.dependencies import get_db_from_request
from app.models.base import Base
from app.core.security import create_access_token, get_password_hash

# Test database URL
# Using PostgreSQL for testing to match production environment
TEST_DATABASE_URL = "postgresql+asyncpg://snapflow_user:@localhost:5432/snapflow_test"


@pytest.fixture(scope="session")
def event_loop():
    """Create an instance of the default event loop for the test session."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


# Configure pytest-asyncio
def pytest_configure(config):
    """Configure pytest with async settings."""
    config.addinivalue_line(
        "markers", "asyncio: mark test to run with asyncio"
    )


@pytest_asyncio.fixture(autouse=True)
async def cleanup_database_after_test(request, test_engine):
    """Clean up the database after each test."""
    from sqlalchemy.ext.asyncio import AsyncSession
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy import text
    
    async_session = sessionmaker(
        test_engine, class_=AsyncSession, expire_on_commit=False
    )
    
    # Register a finalizer to run after the test
    def finalizer():
        # Clean up after the test
        async def cleanup():
            async with async_session() as session:
                # Delete all data from tables in reverse order of dependencies
                # to avoid foreign key constraint violations
                tables = [
                    "marketplace_products",
                    "ami_conversions",
                    "background_jobs",
                    "docker_images",
                    "aws_credentials",
                    "users"
                ]
                
                for table in tables:
                    try:
                        await session.execute(text(f"DELETE FROM {table}"))
                        await session.commit()
                    except Exception as e:
                        # Ignore errors if table doesn't exist or other issues
                        print(f"Error cleaning up table {table}: {e}")
        
        # Run the cleanup in the current event loop
        import asyncio
        loop = asyncio.get_event_loop()
        if loop.is_running():
            # If the loop is already running, create a task
            asyncio.create_task(cleanup())
        else:
            # If the loop is not running, run the coroutine directly
            loop.run_until_complete(cleanup())
    
    # Add the finalizer to the test node
    request.addfinalizer(finalizer)




@pytest.fixture(scope="session")
def create_test_database():
    """Create test database if it doesn't exist."""
    # Use synchronous engine to create the database
    sync_engine = create_engine("postgresql://snapflow_user:@localhost:5432/postgres")
    
    with sync_engine.connect() as conn:
        # Check if database exists
        result = conn.execute(text("SELECT 1 FROM pg_database WHERE datname = 'snapflow_test'"))
        exists = result.fetchone() is not None
        
        # Create database if it doesn't exist
        if not exists:
            conn.execute(text("COMMIT"))  # End any transaction
            conn.execute(text("CREATE DATABASE snapflow_test"))
            conn.close()


@pytest_asyncio.fixture(scope="session")
async def test_engine(create_test_database):
    """Create a test database engine."""
    # Import all models to ensure they are registered with Base
    from app.models import user, aws, docker, conversion, marketplace, job
    from sqlalchemy.pool import NullPool
    
    engine = create_async_engine(
        TEST_DATABASE_URL,
        echo=False,
        poolclass=NullPool  # Use NullPool to prevent connection sharing
    )
    
    # Create all tables
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    yield engine
    
    # Drop all tables
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)




@pytest_asyncio.fixture
async def client(test_engine):
    """Create a test client."""
    # Create a session factory for the test database
    async_session = sessionmaker(
        test_engine, class_=AsyncSession, expire_on_commit=False
    )
    
    # Override the dependency to use the test database
    async def override_get_async_db():
        async with async_session() as session:
            try:
                yield session
            finally:
                await session.close()
    
    async def override_get_db_from_request(request: Request):
        """Override get_db_from_request for testing."""
        # For testing, we'll create a new session and store it in request.state
        # to simulate what the transaction middleware does
        async with async_session() as session:
            request.state.db = session
            try:
                yield session
                await session.commit()  # Commit the transaction
            except Exception:
                await session.rollback()  # Rollback on error
                raise
    
    app.dependency_overrides[get_async_db] = override_get_async_db
    app.dependency_overrides[get_db_from_request] = override_get_db_from_request
    
    # Create an AsyncClient for FastAPI
    from httpx import ASGITransport
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    
    # Clean up
    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def test_user(test_engine):
    """Create a test user."""
    from app.models.user import User
    import uuid
    
    async_session = sessionmaker(
        test_engine, class_=AsyncSession, expire_on_commit=False
    )
    
    async with async_session() as session:
        # Create test user with unique values to avoid conflicts
        user = User(
            email=f"test-{uuid.uuid4().hex[:8]}@example.com",
            username=f"testuser-{uuid.uuid4().hex[:8]}",
            password_hash=get_password_hash("TestPassword123!"),  # Strong password
            full_name="Test User",
            is_active=True,
            is_verified=True
        )
        
        session.add(user)
        await session.commit()
        await session.refresh(user)
        
        # Store the user for cleanup
        yield user


@pytest_asyncio.fixture
async def test_user_token(test_user):
    """Create a test user token."""
    return create_access_token(
        data={"sub": str(test_user.id), "email": test_user.email, "username": test_user.username}
    )


@pytest_asyncio.fixture
async def test_aws_credential(test_engine, test_user):
    """Create a test AWS credential."""
    from app.models.aws import AWSCredential
    from app.core.security import encrypt_sensitive_data
    
    async_session = sessionmaker(
        test_engine, class_=AsyncSession, expire_on_commit=False
    )
    
    async with async_session() as session:
        # Create test AWS credential
        aws_credential = AWSCredential(
            user_id=test_user.id,
            name="Test AWS Credential",
            aws_access_key_id_encrypted=encrypt_sensitive_data("test-access-key-id"),
            aws_secret_access_key_encrypted=encrypt_sensitive_data("test-secret-access-key"),
            aws_region="us-east-1"
        )
        
        session.add(aws_credential)
        await session.commit()
        await session.refresh(aws_credential)
        
        # Store the credential for cleanup
        yield aws_credential


@pytest_asyncio.fixture
async def test_docker_image(test_engine, test_user):
    """Create a test Docker image."""
    from app.models.docker import DockerImage
    
    async_session = sessionmaker(
        test_engine, class_=AsyncSession, expire_on_commit=False
    )
    
    async with async_session() as session:
        # Create test Docker image
        docker_image = DockerImage(
            user_id=test_user.id,
            registry_url="https://registry.hub.docker.com",
            image_name="ubuntu",
            image_tag="20.04",
            registry_type="dockerhub",
            parsed_data={"os": "linux", "architecture": "x86_64"},
            llm_provider="openrouter",
            os_type="linux",
            architecture="x86_64"
        )
        
        session.add(docker_image)
        await session.commit()
        await session.refresh(docker_image)
        
        # Store the image for cleanup
        yield docker_image


@pytest_asyncio.fixture
async def test_ami_conversion(test_engine, test_user, test_docker_image, test_aws_credential):
    """Create a test AMI conversion."""
    from app.models.conversion import AMIConversion
    
    async_session = sessionmaker(
        test_engine, class_=AsyncSession, expire_on_commit=False
    )
    
    async with async_session() as session:
        # Create test AMI conversion
        ami_conversion = AMIConversion(
            user_id=test_user.id,
            docker_image_id=test_docker_image.id,
            aws_credential_id=test_aws_credential.id,
            conversion_name="Test-Conversion",
            instance_type="t3.micro",
            region="us-east-1",
            ami_id="ami-12345678",
            ami_name="test-ami",
            status="pending",  # Changed to pending so it can be cancelled
            progress_percentage=0
        )
        
        session.add(ami_conversion)
        await session.commit()
        await session.refresh(ami_conversion)
        
        # Store the conversion for cleanup
        yield ami_conversion




@pytest_asyncio.fixture
async def test_marketplace_product(test_engine, test_user, test_ami_conversion):
    """Create a test Marketplace product."""
    from app.models.marketplace import MarketplaceProduct
    
    async_session = sessionmaker(
        test_engine, class_=AsyncSession, expire_on_commit=False
    )
    
    async with async_session() as session:
        # Create test Marketplace product
        marketplace_product = MarketplaceProduct(
            user_id=test_user.id,
            ami_conversion_id=test_ami_conversion.id,
            product_title="Test Product",
            short_description="Test short description",
            long_description="Test long description",
            product_highlights=["Test highlight 1", "Test highlight 2"],
            logo_s3_url="https://s3.amazonaws.com/test-bucket/test-logo.png",
            support_description="Test support description",
            categories=["Test category"],
            search_keywords=["test", "keyword"],
            additional_resources=[{"Text": "Test resource", "Url": "https://example.com"}],
            pricing_model="BYOL",
            region_availability=["us-east-1"],
            version_title="1.0.0",
            ami_id=test_ami_conversion.ami_id,
            ami_name=test_ami_conversion.ami_name,
            status="draft"
        )
        
        session.add(marketplace_product)
        await session.commit()
        await session.refresh(marketplace_product)
        
        # Store the product for cleanup
        yield marketplace_product


@pytest_asyncio.fixture
async def test_background_job(test_engine, test_user, test_docker_image):
    """Create a test background job."""
    from app.models.job import BackgroundJob, JobType, JobStatus
    
    async_session = sessionmaker(
        test_engine, class_=AsyncSession, expire_on_commit=False
    )
    
    async with async_session() as session:
        # Create test background job
        background_job = BackgroundJob(
            user_id=test_user.id,
            job_type=JobType.DOCKER_PARSE,
            resource_id=str(test_docker_image.id),
            status=JobStatus.COMPLETED,
            priority=0,
            max_retries=3,
            current_retries=0,
            timeout_seconds=3600,
            progress_percentage=100
        )
        
        session.add(background_job)
        await session.commit()
        await session.refresh(background_job)
        
        # Store the job for cleanup
        yield background_job


# Mock fixtures for external services
@pytest_asyncio.fixture
async def mock_llm_service():
    """Mock LLM service."""
    from unittest.mock import MagicMock, AsyncMock
    
    mock = MagicMock()
    # Make parse_docker_registry_page an async mock
    mock.parse_docker_registry_page = AsyncMock(return_value={
        "os": "linux",
        "architecture": "x86_64",
        "description": "Test description"
    })
    
    return mock


@pytest_asyncio.fixture
async def mock_aws_service():
    """Mock AWS service."""
    from unittest.mock import MagicMock
    
    mock = MagicMock()
    mock.get_boto3_client.return_value = MagicMock()
    
    return mock


@pytest_asyncio.fixture
async def mock_marketplace_service():
    """Mock Marketplace service."""
    from unittest.mock import MagicMock
    
    mock = MagicMock()
    mock.create_marketplace_product.return_value = "prod-1234567890abcdef"
    
    return mock


@pytest_asyncio.fixture
async def cleanup_sse_connections():
    """Clean up SSE connections after tests."""
    from app.core.sse import sse_manager
    import asyncio
    
    yield
    
    # Clean up all SSE connections after the test
    try:
        # Get a copy of the connections to avoid modifying during iteration
        connections_copy = {}
        for user_id, queues in sse_manager.connections.items():
            connections_copy[user_id] = list(queues)
        
        # Disconnect all connections
        for user_id, queues in connections_copy.items():
            for queue in queues:
                try:
                    await sse_manager.disconnect(user_id, queue)
                except Exception as e:
                    print(f"Error disconnecting SSE connection: {e}")
        
        # Clear the connections dictionary
        sse_manager.connections.clear()
        sse_manager.connection_metadata.clear()
        
        # Give a moment for cleanup to complete
        await asyncio.sleep(0.1)
    except Exception as e:
        print(f"Error during SSE cleanup: {e}")