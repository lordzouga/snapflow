# SnapFlow API Architecture

## Overview
SnapFlow is a FastAPI-based service that enables users to convert Docker images to Amazon AMIs and list them on the AWS Marketplace. The service uses PostgreSQL for data storage, integrates with multiple LLM providers for parsing Docker registry pages, and provides secure credential management.

## System Architecture

```mermaid
graph TB
    subgraph "Client Applications"
        A[Web UI] --> B[API Client]
        C[CLI Tool] --> B
    end
    
    subgraph "SnapFlow API Service"
        B --> D[FastAPI Application]
        D --> E[Authentication Middleware]
        D --> F[API Endpoints]
        D --> G[Background Job Queue]
        D --> H[LLM Integration]
        D --> I[AWS Integration]
    end
    
    subgraph "Data Storage"
        F --> J[PostgreSQL Database]
        G --> K[Redis Queue]
    end
    
    subgraph "External Services"
        H --> L[OpenAI/Claude/etc.]
        I --> M[AWS EC2]
        I --> N[AWS Marketplace]
        I --> O[AWS S3]
        I --> P[AWS IAM]
    end
    
    subgraph "Docker Registry"
        Q[Docker Hub/ECR] --> H
    end
```

## Core Components

### 1. FastAPI Application
- **Framework**: FastAPI with async support
- **Authentication**: JWT-based with secure password hashing
- **API Documentation**: Auto-generated OpenAPI/Swagger docs
- **Validation**: Pydantic models for request/response validation

### 2. Authentication & Authorization
- **User Registration**: Email verification, password strength validation
- **Login/Logout**: JWT token generation and validation
- **Session Management**: Secure token storage with expiration
- **Authorization**: Role-based access control for user resources

### 3. Database Layer
- **ORM**: SQLAlchemy with async support
- **Migrations**: Alembic for schema management
- **Connection Pooling**: Optimized for concurrent requests
- **Encryption**: Service-side encryption for sensitive data

### 4. Background Job Processing
- **Queue**: Redis-based job queue
- **Worker**: Celery workers for long-running tasks
- **Monitoring**: Flower for job monitoring
- **Retry Logic**: Automatic retry with exponential backoff

### 5. LLM Integration
- **Providers**: Configurable support for OpenAI, Claude, and others
- **Parsing**: Docker registry page content extraction
- **Fallback**: Multiple provider support with failover
- **Caching**: Redis caching for parsed results

### 6. AWS Integration
- **SDK**: Boto3 for AWS service interactions
- **Services**: EC2, Marketplace Catalog, S3, IAM
- **Credentials**: Secure management of user AWS credentials
- **Regions**: Multi-region support

## API Endpoints

### Authentication Endpoints
```
POST /api/v1/auth/register
POST /api/v1/auth/login
POST /api/v1/auth/logout
POST /api/v1/auth/refresh
GET  /api/v1/auth/me
```

### AWS Credentials Management
```
GET    /api/v1/credentials
POST   /api/v1/credentials
GET    /api/v1/credentials/{id}
PUT    /api/v1/credentials/{id}
DELETE /api/v1/credentials/{id}
POST   /api/v1/credentials/{id}/test
```

### Docker Image Management
```
POST /api/v1/docker/parse
GET  /api/v1/docker/images
GET  /api/v1/docker/images/{id}
```

### AMI Conversion
```
POST /api/v1/conversions
GET  /api/v1/conversions
GET  /api/v1/conversions/{id}
GET  /api/v1/conversions/{id}/logs
```

### Marketplace Products
```
GET    /api/v1/marketplace/products
POST   /api/v1/marketplace/products
GET    /api/v1/marketplace/products/{id}
PUT    /api/v1/marketplace/products/{id}
DELETE /api/v1/marketplace/products/{id}
POST   /api/v1/marketplace/products/{id}/submit
POST   /api/v1/marketplace/products/{id}/release
```

### Background Jobs
```
GET  /api/v1/jobs
GET  /api/v1/jobs/{id}
POST /api/v1/jobs/{id}/cancel
```

## Data Flow

### Docker Image to AMI Conversion Flow
1. User provides Docker registry URL
2. LLM parses the registry page to extract image information
3. User selects AWS credentials and configuration
4. Background job is created for AMI conversion
5. EC2 instance is launched with base AMI
6. Docker image is pulled and configured
7. AMI is created from the configured instance
8. Instance is terminated
9. User is notified of completion

### Marketplace Product Creation Flow
1. User selects an existing AMI conversion
2. Product metadata is collected
3. Marketplace draft product is created
4. Product information is updated
5. AMI delivery option is added (with verification)
6. Pricing dimensions are configured
7. Product is released to limited state
8. User can manage product lifecycle

## Security Considerations

### Authentication & Authorization
- JWT tokens with short expiration times
- Secure password hashing with bcrypt
- Rate limiting on authentication endpoints
- CSRF protection for web interfaces

### Data Protection
- Encryption of AWS credentials at rest
- Encrypted database connections
- Secure secret management
- Regular credential rotation

### AWS Security
- Principle of least privilege for IAM roles
- Temporary credentials when possible
- VPC isolation for worker instances
- Security groups with minimal required ports

### API Security
- HTTPS enforcement
- Request validation and sanitization
- SQL injection prevention
- XSS protection

## Scalability Considerations

### Horizontal Scaling
- Stateless API design
- Load balancer ready
- Database connection pooling
- Redis clustering for job queue

### Performance Optimization
- Async I/O throughout the application
- Database query optimization
- Caching frequently accessed data
- Efficient background job processing

### Monitoring & Observability
- Structured logging with correlation IDs
- Metrics collection for performance monitoring
- Health check endpoints
- Error tracking and alerting

## Deployment Architecture

### Container Deployment
- Docker containerization
- Kubernetes or ECS orchestration
- Environment-specific configurations
- Blue-green deployment strategy

### Database Deployment
- PostgreSQL with read replicas
- Connection pooling with PgBouncer
- Automated backups and point-in-time recovery
- Migration management with Alembic

### Infrastructure as Code
- Terraform for AWS resources
- Environment-specific configurations
- Automated provisioning and scaling
- Cost optimization strategies