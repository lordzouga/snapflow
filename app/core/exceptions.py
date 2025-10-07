"""
Custom exceptions for SnapFlow API service.
"""

from typing import Dict, Any, Optional


class SnapFlowException(Exception):
    """
    Base exception for all SnapFlow custom exceptions.
    """
    
    def __init__(
        self,
        message: str,
        error_code: str = "GENERAL_ERROR",
        status_code: int = 500,
        details: Optional[Dict[str, Any]] = None
    ):
        self.message = message
        self.error_code = error_code
        self.status_code = status_code
        self.details = details or {}
        super().__init__(self.message)


class AuthenticationError(SnapFlowException):
    """
    Authentication related exceptions.
    """
    
    def __init__(self, message: str = "Authentication failed", details: Optional[Dict[str, Any]] = None):
        super().__init__(
            message=message,
            error_code="AUTHENTICATION_ERROR",
            status_code=401,
            details=details
        )


class AuthorizationError(SnapFlowException):
    """
    Authorization related exceptions.
    """
    
    def __init__(self, message: str = "Access denied", details: Optional[Dict[str, Any]] = None):
        super().__init__(
            message=message,
            error_code="AUTHORIZATION_ERROR",
            status_code=403,
            details=details
        )


class ValidationError(SnapFlowException):
    """
    Validation related exceptions.
    """
    
    def __init__(self, message: str = "Validation failed", details: Optional[Dict[str, Any]] = None):
        super().__init__(
            message=message,
            error_code="VALIDATION_ERROR",
            status_code=422,
            details=details
        )


class NotFoundError(SnapFlowException):
    """
    Resource not found exceptions.
    """
    
    def __init__(self, message: str = "Resource not found", details: Optional[Dict[str, Any]] = None):
        super().__init__(
            message=message,
            error_code="NOT_FOUND",
            status_code=404,
            details=details
        )


class ConflictError(SnapFlowException):
    """
    Resource conflict exceptions.
    """
    
    def __init__(self, message: str = "Resource conflict", details: Optional[Dict[str, Any]] = None):
        super().__init__(
            message=message,
            error_code="CONFLICT",
            status_code=409,
            details=details
        )


class RateLimitError(SnapFlowException):
    """
    Rate limiting exceptions.
    """
    
    def __init__(self, message: str = "Rate limit exceeded", details: Optional[Dict[str, Any]] = None):
        super().__init__(
            message=message,
            error_code="RATE_LIMIT_EXCEEDED",
            status_code=429,
            details=details
        )


class DatabaseError(SnapFlowException):
    """
    Database related exceptions.
    """
    
    def __init__(self, message: str = "Database error", details: Optional[Dict[str, Any]] = None):
        super().__init__(
            message=message,
            error_code="DATABASE_ERROR",
            status_code=500,
            details=details
        )


class ExternalServiceError(SnapFlowException):
    """
    External service related exceptions.
    """
    
    def __init__(
        self,
        message: str = "External service error",
        service_name: str = "unknown",
        details: Optional[Dict[str, Any]] = None
    ):
        if details is None:
            details = {}
        details["service"] = service_name
        
        super().__init__(
            message=message,
            error_code="EXTERNAL_SERVICE_ERROR",
            status_code=502,
            details=details
        )


class AWSError(ExternalServiceError):
    """
    AWS service related exceptions.
    """
    
    def __init__(self, message: str = "AWS service error", details: Optional[Dict[str, Any]] = None):
        super().__init__(
            message=message,
            service_name="AWS",
            details=details
        )


class LLMError(ExternalServiceError):
    """
    LLM service related exceptions.
    """
    
    def __init__(
        self,
        message: str = "LLM service error",
        provider: str = "unknown",
        details: Optional[Dict[str, Any]] = None
    ):
        if details is None:
            details = {}
        details["provider"] = provider
        
        super().__init__(
            message=message,
            service_name=f"LLM ({provider})",
            details=details
        )


class DockerError(ExternalServiceError):
    """
    Docker service related exceptions.
    """
    
    def __init__(self, message: str = "Docker service error", details: Optional[Dict[str, Any]] = None):
        super().__init__(
            message=message,
            service_name="Docker",
            details=details
        )


class JobError(SnapFlowException):
    """
    Background job related exceptions.
    """
    
    def __init__(self, message: str = "Job error", details: Optional[Dict[str, Any]] = None):
        super().__init__(
            message=message,
            error_code="JOB_ERROR",
            status_code=500,
            details=details
        )


class EncryptionError(SnapFlowException):
    """
    Encryption/decryption related exceptions.
    """
    
    def __init__(self, message: str = "Encryption error", details: Optional[Dict[str, Any]] = None):
        super().__init__(
            message=message,
            error_code="ENCRYPTION_ERROR",
            status_code=500,
            details=details
        )


class ConfigurationError(SnapFlowException):
    """
    Configuration related exceptions.
    """
    
    def __init__(self, message: str = "Configuration error", details: Optional[Dict[str, Any]] = None):
        super().__init__(
            message=message,
            error_code="CONFIGURATION_ERROR",
            status_code=500,
            details=details
        )


class EmailError(SnapFlowException):
    """
    Email service related exceptions.
    """
    
    def __init__(self, message: str = "Email service error", details: Optional[Dict[str, Any]] = None):
        super().__init__(
            message=message,
            error_code="EMAIL_ERROR",
            status_code=500,
            details=details
        )


class MarketplaceError(ExternalServiceError):
    """
    AWS Marketplace related exceptions.
    """
    
    def __init__(self, message: str = "Marketplace error", details: Optional[Dict[str, Any]] = None):
        super().__init__(
            message=message,
            service_name="AWS Marketplace",
            details=details
        )


class ConversionError(SnapFlowException):
    """
    AMI conversion related exceptions.
    """
    
    def __init__(self, message: str = "Conversion error", details: Optional[Dict[str, Any]] = None):
        super().__init__(
            message=message,
            error_code="CONVERSION_ERROR",
            status_code=500,
            details=details
        )