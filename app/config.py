"""
Configuration management for SnapFlow API service.
"""

import os
from typing import Optional, List
from pydantic import field_validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings with environment variable support."""
    
    # Application
    app_name: str = "SnapFlow API"
    app_version: str = "0.1.0"
    debug: bool = False
    log_level: str = "INFO"
    
    # Database
    database_url: str
    
    # Redis
    redis_url: str = "redis://localhost:6379/0"
    
    # Authentication
    secret_key: str
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7
    algorithm: str = "HS256"
    enforce_email_verification: bool = False
    
    # Encryption
    encryption_key: str
    
    # CORS
    allowed_origins: List[str] = ["*"]
    allowed_methods: List[str] = ["*"]
    allowed_headers: List[str] = ["*"]
    
    # LLM Providers
    openai_api_key: Optional[str] = None
    deepseek_api_key: Optional[str] = None
    openrouter_api_key: Optional[str] = None
    default_llm_provider: str = "deepseek"
    
    # AWS
    aws_default_region: str = "us-east-1"
    aws_session_timeout: int = 3600  # 1 hour
    
    # Email (for verification)
    smtp_host: Optional[str] = None
    smtp_port: int = 587
    smtp_username: Optional[str] = None
    smtp_password: Optional[str] = None
    smtp_use_tls: bool = True
    from_email: Optional[str] = None
    
    # Background Jobs
    celery_broker_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/0"
    task_soft_time_limit: int = 3600  # 1 hour
    task_time_limit: int = 7200  # 2 hours
    
    # File Upload
    max_file_size: int = 10 * 1024 * 1024  # 10MB
    upload_dir: str = "uploads"
    
    # Rate Limiting
    rate_limit_per_minute: int = 60
    rate_limit_per_hour: int = 1000
    
    # Monitoring
    enable_metrics: bool = True
    metrics_port: int = 9090
    
    @field_validator("database_url")
    @classmethod
    def validate_database_url(cls, v):
        """Validate database URL format."""
        if not v.startswith(("postgresql://", "postgresql+asyncpg://", "sqlite://", "sqlite+aiosqlite://")):
            raise ValueError("Database URL must be a PostgreSQL or SQLite connection string")
        return v
    
    @field_validator("secret_key")
    @classmethod
    def validate_secret_key(cls, v):
        """Validate secret key length."""
        if len(v) < 32:
            raise ValueError("Secret key must be at least 32 characters long")
        return v
    
    @field_validator("encryption_key")
    @classmethod
    def validate_encryption_key(cls, v):
        """Validate encryption key."""
        # Fernet keys must be 32 url-safe base64-encoded bytes
        # When encoded as a string, they should be 44 characters long
        if len(v) != 44:
            raise ValueError("Encryption key must be a valid Fernet key (44 characters)")
        return v
    
    @field_validator("allowed_origins", mode="before")
    @classmethod
    def parse_allowed_origins(cls, v):
        """Parse allowed origins from string or list."""
        if isinstance(v, str):
            # Handle quoted wildcards
            if v == '"*"':
                return ["*"]
            # Handle unquoted wildcards
            if v == "*":
                return ["*"]
            return [origin.strip() for origin in v.split(",")]
        return v
    
    @field_validator("allowed_methods", mode="before")
    @classmethod
    def parse_allowed_methods(cls, v):
        """Parse allowed methods from string or list."""
        if isinstance(v, str):
            # Handle quoted wildcards
            if v == '"*"':
                return ["*"]
            # Handle unquoted wildcards
            if v == "*":
                return ["*"]
            return [method.strip() for method in v.split(",")]
        return v
    
    @field_validator("allowed_headers", mode="before")
    @classmethod
    def parse_allowed_headers(cls, v):
        """Parse allowed headers from string or list."""
        if isinstance(v, str):
            # Handle quoted wildcards
            if v == '"*"':
                return ["*"]
            # Handle unquoted wildcards
            if v == "*":
                return ["*"]
            return [header.strip() for header in v.split(",")]
        return v
    
    model_config = {
        "env_file": ".env",
        "case_sensitive": False
    }


# Create global settings instance
settings = Settings()


def get_database_url(async_driver: bool = True) -> str:
    """Get database URL with appropriate driver."""
    if async_driver and not settings.database_url.startswith("postgresql+asyncpg://"):
        return settings.database_url.replace("postgresql://", "postgresql+asyncpg://")
    return settings.database_url


def is_llm_provider_configured(provider: str) -> bool:
    """Check if an LLM provider is properly configured."""
    if provider == "openai":
        return bool(settings.openai_api_key)
    elif provider == "anthropic":
        return bool(settings.anthropic_api_key)
    return False


def get_configured_llm_providers() -> List[str]:
    """Get list of configured LLM providers."""
    providers = []
    if is_llm_provider_configured("openai"):
        providers.append("openai")
    if is_llm_provider_configured("anthropic"):
        providers.append("anthropic")
    return providers


def is_email_configured() -> bool:
    """Check if email configuration is complete."""
    return all([
        settings.smtp_host,
        settings.smtp_username,
        settings.smtp_password,
        settings.from_email
    ])