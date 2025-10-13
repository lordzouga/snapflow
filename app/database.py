"""
Database connection and session management for SnapFlow.
"""

from sqlalchemy import create_engine, MetaData
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.pool import StaticPool
import logging

from app.config import settings, get_database_url

logger = logging.getLogger(__name__)

# Database engines
sync_engine = create_engine(
    get_database_url(async_driver=False),
    pool_pre_ping=True,
    pool_recycle=300,
    echo=settings.debug,
)

async_engine = create_async_engine(
    get_database_url(async_driver=True),
    pool_pre_ping=True,
    pool_recycle=300,
    echo=settings.debug,
)

# Session factories
SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=sync_engine
)

AsyncSessionLocal = async_sessionmaker(
    async_engine,
    class_=AsyncSession,
    expire_on_commit=False
)

# Import Base from models to ensure single source of truth
from app.models.base import Base

# Metadata for migrations
metadata = MetaData()


def get_db():
    """
    Dependency to get database session.
    For synchronous operations.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


async def get_async_db():
    """
    Dependency to get async database session.
    For asynchronous operations.
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()


async def init_db():
    """
    Initialize database tables.
    This should be called on application startup.
    """
    try:
        # Import all models to ensure they are registered with Base
        # Import here to avoid circular imports
        import app.models.user
        import app.models.aws
        import app.models.docker
        import app.models.conversion
        import app.models.marketplace
        import app.models.job
        
        # Create tables
        async with async_engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        
        logger.info("Database initialized successfully")
    except Exception as e:
        logger.error(f"Failed to initialize database: {e}")
        raise


async def close_db():
    """
    Close database connections.
    This should be called on application shutdown.
    """
    try:
        await async_engine.dispose()
        sync_engine.dispose()
        logger.info("Database connections closed")
    except Exception as e:
        logger.error(f"Error closing database connections: {e}")


class DatabaseManager:
    """
    Database manager for handling connections and transactions.
    """
    
    def __init__(self):
        self.async_engine = async_engine
        self.sync_engine = sync_engine
        self.async_session_factory = AsyncSessionLocal
        self.sync_session_factory = SessionLocal
    
    async def execute_query(self, query, params=None):
        """Execute a raw SQL query asynchronously."""
        async with self.async_session_factory() as session:
            try:
                result = await session.execute(query, params or {})
                await session.commit()
                return result
            except Exception as e:
                await session.rollback()
                logger.error(f"Query execution failed: {e}")
                raise
    
    def execute_sync_query(self, query, params=None):
        """Execute a raw SQL query synchronously."""
        with self.sync_session_factory() as session:
            try:
                result = session.execute(query, params or {})
                session.commit()
                return result
            except Exception as e:
                session.rollback()
                logger.error(f"Sync query execution failed: {e}")
                raise
    
    async def health_check(self) -> bool:
        """Check database health."""
        try:
            async with self.async_session_factory() as session:
                await session.execute("SELECT 1")
                return True
        except Exception as e:
            logger.error(f"Database health check failed: {e}")
            return False


# Global database manager instance
db_manager = DatabaseManager()


# Database dependency for FastAPI
async def get_database() -> AsyncSession:
    """
    FastAPI dependency to get database session.
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
        except Exception as e:
            await session.rollback()
            logger.error(f"Database session error: {e}")
            raise
        finally:
            await session.close()


# Transaction context manager
class DatabaseTransaction:
    """
    Context manager for database transactions.
    """
    
    def __init__(self, session: AsyncSession):
        self.session = session
        self.transaction = None
    
    async def __aenter__(self):
        self.transaction = await self.session.begin()
        return self.session
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if exc_type:
            await self.transaction.rollback()
            logger.error(f"Transaction rolled back: {exc_val}")
        else:
            await self.transaction.commit()
            logger.debug("Transaction committed")


# Utility functions
async def create_database_session() -> AsyncSession:
    """Create a new database session."""
    return AsyncSessionLocal()


def create_sync_database_session():
    """Create a new synchronous database session."""
    return SessionLocal()


# Database health check endpoint
async def check_database_health() -> dict:
    """Check database health and return status."""
    try:
        is_healthy = await db_manager.health_check()
        return {
            "status": "healthy" if is_healthy else "unhealthy",
            "database_url": settings.database_url.split("@")[-1] if "@" in settings.database_url else "unknown"
        }
    except Exception as e:
        return {
            "status": "error",
            "error": str(e)
        }