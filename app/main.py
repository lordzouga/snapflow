"""
Main FastAPI application for SnapFlow API service.
"""

import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
import time
import uuid

from app.config import settings
from app.database import init_db, close_db, check_database_health
from app.core.logging import setup_logging
from app.core.security import SecurityHeaders, rate_limiter
from app.core.exceptions import SnapFlowException
from app.middleware.transaction import TransactionMiddleware

# Setup logging
setup_logging()
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Application lifespan manager.
    
    Handles startup and shutdown events.
    """
    # Startup
    logger.info("Starting SnapFlow API service...")
    
    try:
        # Initialize database
        await init_db()
        logger.info("Database initialized successfully")
        
        # Add any other startup tasks here
        logger.info("SnapFlow API service started successfully")
        
    except Exception as e:
        logger.error(f"Failed to start application: {e}")
        raise
    
    yield
    
    # Shutdown
    logger.info("Shutting down SnapFlow API service...")
    
    try:
        # Close database connections
        await close_db()
        logger.info("Database connections closed")
        
        # Add any other cleanup tasks here
        logger.info("SnapFlow API service shut down successfully")
        
    except Exception as e:
        logger.error(f"Error during shutdown: {e}")


# Create FastAPI application
app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="A comprehensive API service for converting Docker images to Amazon AMIs and publishing them on the AWS Marketplace",
    docs_url="/docs" if settings.debug else None,
    redoc_url="/redoc" if settings.debug else None,
    openapi_url="/openapi.json" if settings.debug else None,
    lifespan=lifespan
)


# Add transaction middleware first (should be early in the stack)
app.add_middleware(TransactionMiddleware)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=settings.allowed_methods,
    allow_headers=settings.allowed_headers,
)


# Add trusted host middleware
if not settings.debug:
    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=["*"]  # Configure based on your deployment
    )


# Request ID middleware
@app.middleware("http")
async def add_request_id(request: Request, call_next):
    """
    Add unique request ID to each request for tracing.
    """
    request_id = str(uuid.uuid4())
    request.state.request_id = request_id
    
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    
    return response


# Security headers middleware
@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    """
    Add security headers to responses.
    """
    response = await call_next(request)
    
    # Add security headers
    security_headers = SecurityHeaders.get_default_headers()
    for header, value in security_headers.items():
        response.headers[header] = value
    
    return response


# Rate limiting middleware
@app.middleware("http")
async def rate_limiting(request: Request, call_next):
    """
    Apply rate limiting to requests.
    """
    # Skip rate limiting during tests
    if settings.debug:
        response = await call_next(request)
        return response
    
    # Get client IP
    client_ip = request.client.host
    
    # Check rate limit
    if not rate_limiter.is_allowed(
        key=client_ip,
        limit=settings.rate_limit_per_minute,
        window=60  # 1 minute
    ):
        raise HTTPException(
            status_code=429,
            detail="Rate limit exceeded"
        )
    
    response = await call_next(request)
    return response


# Request logging middleware
@app.middleware("http")
async def log_requests(request: Request, call_next):
    """
    Log incoming requests and response times.
    """
    start_time = time.time()
    
    # Log request
    logger.info(
        f"Request started",
        extra={
            "method": request.method,
            "url": str(request.url),
            "client_ip": request.client.host,
            "request_id": getattr(request.state, "request_id", None)
        }
    )
    
    response = await call_next(request)
    
    # Calculate duration
    process_time = time.time() - start_time
    
    # Log response
    logger.info(
        f"Request completed",
        extra={
            "method": request.method,
            "url": str(request.url),
            "status_code": response.status_code,
            "process_time": process_time,
            "client_ip": request.client.host,
            "request_id": getattr(request.state, "request_id", None)
        }
    )
    
    # Add process time header
    response.headers["X-Process-Time"] = str(process_time)
    
    return response


# Exception handlers
@app.exception_handler(SnapFlowException)
async def snapflow_exception_handler(request: Request, exc: SnapFlowException):
    """
    Handle custom SnapFlow exceptions.
    """
    logger.error(
        f"SnapFlow exception: {exc.message}",
        extra={
            "error_code": exc.error_code,
            "details": exc.details,
            "request_id": getattr(request.state, "request_id", None)
        }
    )
    
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": {
                "code": exc.error_code,
                "message": exc.message,
                "details": exc.details
            }
        }
    )


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    """
    Handle HTTP exceptions.
    """
    logger.warning(
        f"HTTP exception: {exc.detail}",
        extra={
            "status_code": exc.status_code,
            "request_id": getattr(request.state, "request_id", None)
        }
    )
    
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": {
                "code": f"HTTP_{exc.status_code}",
                "message": exc.detail
            }
        }
    )


@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    """
    Handle general exceptions.
    """
    logger.error(
        f"Unhandled exception: {str(exc)}",
        extra={
            "exception_type": type(exc).__name__,
            "request_id": getattr(request.state, "request_id", None)
        },
        exc_info=True
    )
    
    return JSONResponse(
        status_code=500,
        content={
            "error": {
                "code": "INTERNAL_SERVER_ERROR",
                "message": "An internal server error occurred"
            }
        }
    )


# Health check endpoints
@app.get("/health", tags=["Health"])
async def health_check():
    """
    Basic health check endpoint.
    """
    return {
        "status": "healthy",
        "service": settings.app_name,
        "version": settings.app_version
    }


@app.get("/health/detailed", tags=["Health"])
async def detailed_health_check():
    """
    Detailed health check endpoint.
    """
    # Check database health
    db_health = await check_database_health()
    
    overall_status = "healthy" if db_health["status"] == "healthy" else "unhealthy"
    
    return {
        "status": overall_status,
        "service": settings.app_name,
        "version": settings.app_version,
        "components": {
            "database": db_health
        }
    }


@app.get("/", tags=["Root"])
async def root():
    """
    Root endpoint.
    """
    return {
        "message": f"Welcome to {settings.app_name}",
        "version": settings.app_version,
        "docs": "/docs" if settings.debug else "Documentation not available in production"
    }


# Include API routers
from app.api.v1 import auth, credentials, docker, conversions, marketplace, jobs
app.include_router(auth.router, prefix="/api/v1/auth", tags=["Authentication"])
app.include_router(credentials.router, prefix="/api/v1/credentials", tags=["AWS Credentials"])
app.include_router(docker.router, prefix="/api/v1/docker", tags=["Docker Images"])
app.include_router(conversions.router, prefix="/api/v1/conversions", tags=["AMI Conversions"])
app.include_router(marketplace.router, prefix="/api/v1/marketplace", tags=["Marketplace"])
app.include_router(jobs.router, prefix="/api/v1/jobs", tags=["Background Jobs"])

# These will be added as we create them
# from app.api.v1 import users
# app.include_router(users.router, prefix="/api/v1/users", tags=["Users"])


if __name__ == "__main__":
    import uvicorn
    
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.debug,
        log_level=settings.log_level.lower()
    )