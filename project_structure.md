# SnapFlow Project Structure

## Directory Layout

```
snapflow/
├── app/
│   ├── __init__.py
│   ├── main.py                 # FastAPI application entry point
│   ├── config.py               # Configuration settings
│   ├── database.py             # Database connection and session management
│   ├── dependencies.py         # FastAPI dependencies
│   │
│   ├── api/
│   │   ├── __init__.py
│   │   ├── v1/
│   │   │   ├── __init__.py
│   │   │   ├── auth.py         # Authentication endpoints
│   │   │   ├── credentials.py  # AWS credentials endpoints
│   │   │   ├── docker.py       # Docker image parsing endpoints
│   │   │   ├── conversions.py  # AMI conversion endpoints
│   │   │   ├── marketplace.py  # Marketplace product endpoints
│   │   │   ├── jobs.py         # Background job endpoints
│   │   │   └── users.py        # User management endpoints
│   │   └── middleware.py       # Custom middleware
│   │
│   ├── core/
│   │   ├── __init__.py
│   │   ├── auth.py             # Authentication logic
│   │   ├── security.py         # Security utilities (encryption, hashing)
│   │   ├── exceptions.py       # Custom exceptions
│   │   └── logging.py          # Logging configuration
│   │
│   ├── models/
│   │   ├── __init__.py
│   │   ├── base.py             # Base model classes
│   │   ├── user.py             # User models
│   │   ├── aws.py              # AWS credential models
│   │   ├── docker.py           # Docker image models
│   │   ├── conversion.py       # AMI conversion models
│   │   ├── marketplace.py      # Marketplace product models
│   │   └── job.py              # Background job models
│   │
│   ├── schemas/
│   │   ├── __init__.py
│   │   ├── auth.py             # Authentication request/response schemas
│   │   ├── user.py             # User schemas
│   │   ├── aws.py              # AWS credential schemas
│   │   ├── docker.py           # Docker image schemas
│   │   ├── conversion.py       # AMI conversion schemas
│   │   ├── marketplace.py      # Marketplace product schemas
│   │   └── job.py              # Background job schemas
│   │
│   ├── services/
│   │   ├── __init__.py
│   │   ├── auth_service.py     # Authentication business logic
│   │   ├── aws_service.py      # AWS integration service
│   │   ├── docker_service.py   # Docker registry parsing service
│   │   ├── conversion_service.py # AMI conversion service
│   │   ├── marketplace_service.py # Marketplace service
│   │   ├── llm_service.py      # LLM integration service
│   │   └── encryption_service.py # Encryption/decryption service
│   │
│   ├── workers/
│   │   ├── __init__.py
│   │   ├── celery_app.py       # Celery application configuration
│   │   ├── conversion_worker.py # AMI conversion background tasks
│   │   ├── marketplace_worker.py # Marketplace background tasks
│   │   └── docker_worker.py    # Docker parsing background tasks
│   │
│   └── utils/
│       ├── __init__.py
│       ├── aws_helpers.py      # AWS utility functions
│       ├── docker_helpers.py   # Docker utility functions
│       ├── validators.py       # Custom validators
│       └── helpers.py          # General utility functions
│
├── alembic/                    # Database migrations
│   ├── versions/
│   ├── env.py
│   ├── script.py.mako
│   └── alembic.ini
│
├── tests/
│   ├── __init__.py
│   ├── conftest.py             # Test configuration
│   ├── test_auth.py            # Authentication tests
│   ├── test_aws.py             # AWS service tests
│   ├── test_docker.py          # Docker service tests
│   ├── test_conversion.py      # Conversion service tests
│   ├── test_marketplace.py     # Marketplace service tests
│   └── test_utils.py           # Utility tests
│
├── scripts/
│   ├── init_db.py              # Database initialization
│   ├── create_admin.py         # Create admin user
│   └── migrate.py              # Run migrations
│
├── docs/
│   ├── api.md                  # API documentation
│   ├── deployment.md           # Deployment guide
│   └── development.md          # Development setup
│
├── .env.example                # Environment variables example
├── .gitignore
├── docker-compose.yml          # Development environment
├── Dockerfile                  # Production container
├── requirements.txt            # Python dependencies
├── pyproject.toml             # Project configuration
└── README.md                  # Project documentation
```

## Key Components Explained

### 1. Application Layer (`app/`)
- **main.py**: FastAPI application setup, middleware registration, route inclusion
- **config.py**: Environment-based configuration management
- **database.py**: SQLAlchemy async session management
- **dependencies.py**: FastAPI dependency injection functions

### 2. API Layer (`app/api/`)
- **v1/**: Version 1 API endpoints organized by feature
- **middleware.py**: Custom middleware for authentication, CORS, logging

### 3. Core Layer (`app/core/`)
- **auth.py**: JWT token management, password verification
- **security.py**: Encryption/decryption utilities, secure token generation
- **exceptions.py**: Custom exception classes and handlers
- **logging.py**: Structured logging configuration

### 4. Data Models (`app/models/`)
- **base.py**: Base SQLAlchemy model with common fields
- **Feature models**: SQLAlchemy models for each database table
- **Relationships**: Proper foreign key relationships defined

### 5. Schemas (`app/schemas/`)
- **Pydantic models**: Request/response validation schemas
- **Data serialization**: Converting between database models and API responses
- **Validation**: Input validation and sanitization

### 6. Services (`app/services/`)
- **Business logic**: Core application logic separated from API layer
- **External integrations**: AWS, Docker, LLM provider integrations
- **Data processing**: Complex data transformations and workflows

### 7. Workers (`app/workers/`)
- **Background tasks**: Celery tasks for long-running operations
- **Job processing**: AMI conversion, marketplace creation, Docker parsing
- **Error handling**: Robust error handling and retry logic

### 8. Utilities (`app/utils/`)
- **Helper functions**: Reusable utility functions
- **AWS helpers**: Simplified AWS operations
- **Validators**: Custom validation logic

## Configuration Management

### Environment Variables
```python
# .env.example
# Database
DATABASE_URL=postgresql+asyncpg://user:password@localhost/snapflow

# Redis
REDIS_URL=redis://localhost:6379/0

# Authentication
SECRET_KEY=your-secret-key-here
ACCESS_TOKEN_EXPIRE_MINUTES=30
REFRESH_TOKEN_EXPIRE_DAYS=7

# LLM Providers
OPENAI_API_KEY=your-openai-key
ANTHROPIC_API_KEY=your-anthropic-key

# Encryption
ENCRYPTION_KEY=your-encryption-key

# AWS (for service operations)
AWS_DEFAULT_REGION=us-east-1

# Application
DEBUG=False
LOG_LEVEL=INFO
```

### Configuration Class
```python
# app/config.py
from pydantic_settings import BaseSettings
from typing import Optional

class Settings(BaseSettings):
    # Database
    database_url: str
    
    # Redis
    redis_url: str
    
    # Authentication
    secret_key: str
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7
    
    # LLM Providers
    openai_api_key: Optional[str] = None
    anthropic_api_key: Optional[str] = None
    
    # Encryption
    encryption_key: str
    
    # AWS
    aws_default_region: str = "us-east-1"
    
    # Application
    debug: bool = False
    log_level: str = "INFO"
    
    class Config:
        env_file = ".env"

settings = Settings()
```

## Database Migration Strategy

### Alembic Configuration
- **Auto-generation**: Create migrations from model changes
- **Environment-specific**: Different migration strategies for dev/prod
- **Rollback support**: Ability to rollback migrations if needed

### Migration Workflow
1. Make model changes in `app/models/`
2. Generate migration: `alembic revision --autogenerate -m "description"`
3. Review generated migration
4. Apply migration: `alembic upgrade head`

## Testing Strategy

### Test Organization
- **Unit tests**: Test individual functions and classes
- **Integration tests**: Test service interactions
- **API tests**: Test endpoint functionality
- **Fixtures**: Reusable test data and configurations

### Test Database
- **Separate instance**: Use test database for isolation
- **Fixtures**: Create and destroy test data
- **Mocking**: Mock external services (AWS, LLM providers)

## Deployment Considerations

### Container Strategy
- **Multi-stage builds**: Optimize image size
- **Health checks**: Container health monitoring
- **Environment variables**: Configuration via environment

### Orchestration
- **Kubernetes**: Production deployment with scaling
- **Docker Compose**: Local development environment
- **Service discovery**: Internal service communication

### Monitoring
- **Logging**: Structured logs with correlation IDs
- **Metrics**: Application performance metrics
- **Health checks**: Service health monitoring