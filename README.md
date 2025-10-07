# SnapFlow API Service

A comprehensive API service that enables users to convert Docker images to Amazon AMIs and list them on the AWS Marketplace.

## Overview

SnapFlow provides a streamlined workflow for:
1. Parsing Docker registry pages using configurable LLM providers
2. Converting Docker images to Amazon AMIs
3. Publishing AMIs to the AWS Marketplace
4. Managing multiple AWS credentials per user
5. Tracking product lifecycle and performance

## Architecture

The service is built with:
- **FastAPI** for the REST API framework
- **PostgreSQL** for data storage with SQLAlchemy ORM
- **Redis** for background job queuing with Celery
- **Docker** for containerization and deployment
- **AWS SDK** for integration with EC2, Marketplace, S3, and IAM services
- **Configurable LLM providers** (OpenAI, Claude, etc.) for parsing Docker registry pages

### System Components

```mermaid
graph TB
    subgraph "Client Layer"
        A[Web UI] --> B[API Client]
        C[CLI Tool] --> B
    end
    
    subgraph "API Layer"
        B --> D[FastAPI Application]
        D --> E[Authentication Middleware]
        D --> F[API Endpoints]
    end
    
    subgraph "Service Layer"
        F --> G[User Service]
        F --> H[AWS Service]
        F --> I[Docker Service]
        F --> J[Marketplace Service]
        F --> K[LLM Service]
    end
    
    subgraph "Data Layer"
        G --> L[PostgreSQL]
        H --> L
        I --> L
        J --> L
    end
    
    subgraph "Background Processing"
        M[Celery Workers] --> N[Redis Queue]
        M --> H
        M --> I
        M --> J
    end
    
    subgraph "External Services"
        H --> O[AWS EC2]
        H --> P[AWS Marketplace]
        H --> Q[AWS S3]
        K --> R[OpenAI/Claude]
        I --> S[Docker Registry]
    end
```

## Key Features

### User Management
- Secure user registration with email verification
- JWT-based authentication with refresh tokens
- Multi-factor authentication support
- User profile and preference management

### AWS Credential Management
- Secure storage of multiple AWS credentials per user
- Encryption of sensitive credential data
- Credential validation and testing
- Default credential selection

### Docker Integration
- Docker registry page parsing with LLM
- Support for Docker Hub and private registries
- Image metadata extraction and validation
- Security scanning integration

### AMI Conversion
- Automated Docker image to AMI conversion
- EC2 instance provisioning and configuration
- AMI creation and validation
- Background job processing with progress tracking

### Marketplace Integration
- AWS Marketplace product creation
- Product metadata management
- Pricing dimension configuration
- Product lifecycle management

## Database Schema

The service uses PostgreSQL with the following main tables:

- **users**: User accounts and authentication data
- **aws_credentials**: Encrypted AWS credentials
- **docker_images**: Parsed Docker registry information
- **ami_conversions**: AMI conversion job tracking
- **marketplace_products**: Marketplace product information
- **marketplace_product_versions**: Product version management
- **pricing_dimensions**: Product pricing configuration
- **background_jobs**: Background job tracking
- **user_sessions**: Authentication session management

## API Endpoints

### Authentication
- `POST /api/v1/auth/register` - User registration
- `POST /api/v1/auth/login` - User login
- `POST /api/v1/auth/logout` - User logout
- `POST /api/v1/auth/refresh` - Token refresh
- `GET /api/v1/auth/me` - Current user info

### AWS Credentials
- `GET /api/v1/credentials` - List user credentials
- `POST /api/v1/credentials` - Add new credentials
- `GET /api/v1/credentials/{id}` - Get credential details
- `PUT /api/v1/credentials/{id}` - Update credentials
- `DELETE /api/v1/credentials/{id}` - Delete credentials
- `POST /api/v1/credentials/{id}/test` - Test credentials

### Docker Images
- `POST /api/v1/docker/parse` - Parse Docker registry page
- `GET /api/v1/docker/images` - List parsed images
- `GET /api/v1/docker/images/{id}` - Get image details

### AMI Conversions
- `POST /api/v1/conversions` - Start AMI conversion
- `GET /api/v1/conversions` - List conversions
- `GET /api/v1/conversions/{id}` - Get conversion details
- `GET /api/v1/conversions/{id}/logs` - Get conversion logs

### Marketplace Products
- `GET /api/v1/marketplace/products` - List products
- `POST /api/v1/marketplace/products` - Create product
- `GET /api/v1/marketplace/products/{id}` - Get product details
- `PUT /api/v1/marketplace/products/{id}` - Update product
- `DELETE /api/v1/marketplace/products/{id}` - Delete product
- `POST /api/v1/marketplace/products/{id}/submit` - Submit to Marketplace
- `POST /api/v1/marketplace/products/{id}/release` - Release product

### Background Jobs
- `GET /api/v1/jobs` - List jobs
- `GET /api/v1/jobs/{id}` - Get job details
- `POST /api/v1/jobs/{id}/cancel` - Cancel job

## Security Features

- **Encryption**: All AWS credentials are encrypted at rest
- **Authentication**: JWT-based authentication with secure token handling
- **Authorization**: Role-based access control for user resources
- **Input Validation**: Comprehensive request validation and sanitization
- **Rate Limiting**: Protection against API abuse
- **Audit Logging**: Complete audit trail for all operations

## Development Setup

### Prerequisites
- Python 3.12+
- PostgreSQL 14+
- Redis 6+
- Docker and Docker Compose

### Installation

1. Clone the repository:
```bash
git clone https://github.com/your-org/snapflow.git
cd snapflow
```

2. Set up the environment:
```bash
cp .env.example .env
# Edit .env with your configuration
```

3. Start the development environment:
```bash
docker-compose up -d
```

4. Run database migrations:
```bash
alembic upgrade head
```

5. Create an admin user:
```bash
python scripts/create_admin.py
```

### Running Tests

```bash
pytest tests/ -v --cov=app
```

## Deployment

### Production Deployment

1. Build the production image:
```bash
docker build -t snapflow:latest .
```

2. Configure environment variables
3. Run database migrations
4. Start the application with proper orchestration

### Environment Variables

Key environment variables include:
- `DATABASE_URL`: PostgreSQL connection string
- `REDIS_URL`: Redis connection string
- `SECRET_KEY`: JWT signing key
- `ENCRYPTION_KEY`: Credential encryption key
- `OPENAI_API_KEY`: OpenAI API key (optional)
- `ANTHROPIC_API_KEY`: Anthropic API key (optional)

## Monitoring

The service includes:
- Structured logging with correlation IDs
- Health check endpoints
- Performance metrics
- Error tracking and alerting

## Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Add tests for new functionality
5. Submit a pull request

## License

This project is licensed under the MIT License - see the LICENSE file for details.

## Support

For support and questions:
- Create an issue in the GitHub repository
- Contact the development team
- Check the documentation at `/docs`

## Roadmap

- [ ] Support for additional cloud providers
- [ ] Advanced Docker image optimization
- [ ] Marketplace analytics dashboard
- [ ] Automated security scanning
- [ ] Multi-region deployment support