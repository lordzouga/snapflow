"""
Transaction middleware for automatic database transaction management.
"""

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import AsyncSessionLocal
from app.core.logging import get_logger

logger = get_logger(__name__)


class TransactionMiddleware(BaseHTTPMiddleware):
    """
    Middleware that wraps each request in a database transaction.
    
    This middleware:
    1. Creates a new database session for each request
    2. Begins a transaction
    3. Stores the session in request.state.db
    4. Commits the transaction if no exceptions occur
    5. Rolls back the transaction if any exception occurs
    """
    
    async def dispatch(self, request: Request, call_next):
        """
        Process the request within a database transaction.
        
        Args:
            request: The incoming HTTP request
            call_next: The next middleware or endpoint in the chain
            
        Returns:
            The HTTP response from the next middleware/endpoint
        """
        # Create a new session for this request
        async with AsyncSessionLocal() as session:
            # Begin transaction
            transaction = await session.begin()
            try:
                # Store session in request state for access in endpoints
                request.state.db = session
                
                # Process the request
                response = await call_next(request)
                
                # Commit transaction if no exception
                await transaction.commit()
                logger.debug("Transaction committed successfully")
                return response
                
            except Exception as e:
                # Rollback on any exception
                try:
                    await transaction.rollback()
                    logger.error(f"Transaction rolled back due to: {str(e)}")
                except Exception as rollback_error:
                    logger.error(f"Failed to rollback transaction: {str(rollback_error)}")
                # Re-raise the exception to let FastAPI handle it
                raise
            finally:
                # Session automatically closed by context manager
                pass