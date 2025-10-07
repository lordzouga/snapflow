# Database Schema for SnapFlow API Service

## Overview
This document outlines the database schema for the SnapFlow API service that enables users to convert Docker images to Amazon AMIs and list them on the AWS Marketplace.

## Tables

### 1. users
Stores user account information and authentication data.

```sql
CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email VARCHAR(255) UNIQUE NOT NULL,
    username VARCHAR(100) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    full_name VARCHAR(255),
    is_active BOOLEAN DEFAULT TRUE,
    is_verified BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);
```

### 2. aws_credentials
Stores encrypted AWS credentials for each user.

```sql
CREATE TABLE aws_credentials (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name VARCHAR(100) NOT NULL,
    aws_access_key_id_encrypted TEXT NOT NULL,
    aws_secret_access_key_encrypted TEXT NOT NULL,
    aws_region VARCHAR(50) DEFAULT 'us-east-1',
    is_default BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(user_id, name)
);
```

### 3. docker_images
Stores parsed information from Docker registry pages.

```sql
CREATE TABLE docker_images (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    registry_url VARCHAR(500) NOT NULL,
    image_name VARCHAR(255) NOT NULL,
    image_tag VARCHAR(100) NOT NULL,
    parsed_data JSONB NOT NULL,
    llm_provider VARCHAR(50) NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(user_id, registry_url, image_name, image_tag)
);
```

### 4. ami_conversions
Tracks the Docker image to AMI conversion process.

```sql
CREATE TABLE ami_conversions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    aws_credential_id UUID NOT NULL REFERENCES aws_credentials(id) ON DELETE CASCADE,
    docker_image_id UUID REFERENCES docker_images(id) ON DELETE SET NULL,
    conversion_name VARCHAR(255) NOT NULL,
    base_ami_id VARCHAR(50),
    instance_id VARCHAR(50),
    ami_id VARCHAR(50),
    status VARCHAR(50) NOT NULL DEFAULT 'pending', -- pending, running, completed, failed
    error_message TEXT,
    progress_percentage INTEGER DEFAULT 0,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    completed_at TIMESTAMP WITH TIME ZONE
);
```

### 5. marketplace_products
Stores AWS Marketplace product information.

```sql
CREATE TABLE marketplace_products (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    aws_credential_id UUID NOT NULL REFERENCES aws_credentials(id) ON DELETE CASCADE,
    ami_conversion_id UUID NOT NULL REFERENCES ami_conversions(id) ON DELETE CASCADE,
    product_id VARCHAR(100), -- AWS Marketplace product ID
    product_type VARCHAR(50) DEFAULT 'AmiProduct@1.0',
    product_title VARCHAR(255) NOT NULL,
    short_description TEXT,
    long_description TEXT,
    logo_url VARCHAR(500),
    support_description TEXT,
    categories JSONB,
    search_keywords JSONB,
    highlights JSONB,
    additional_resources JSONB,
    status VARCHAR(50) NOT NULL DEFAULT 'draft', -- draft, submitted, published, failed
    marketplace_product_id VARCHAR(100), -- Actual AWS Marketplace product ID
    error_message TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);
```

### 6. marketplace_product_versions
Tracks different versions of marketplace products.

```sql
CREATE TABLE marketplace_product_versions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    marketplace_product_id UUID NOT NULL REFERENCES marketplace_products(id) ON DELETE CASCADE,
    version_title VARCHAR(100) NOT NULL,
    ami_id VARCHAR(50) NOT NULL,
    role_arn VARCHAR(255) NOT NULL,
    user_name VARCHAR(100) NOT NULL,
    operating_system_name VARCHAR(100) NOT NULL,
    operating_system_version VARCHAR(50) NOT NULL,
    status VARCHAR(50) NOT NULL DEFAULT 'pending', -- pending, verified, failed
    error_message TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);
```

### 7. pricing_dimensions
Stores pricing information for marketplace products.

```sql
CREATE TABLE pricing_dimensions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    marketplace_product_id UUID NOT NULL REFERENCES marketplace_products(id) ON DELETE CASCADE,
    description TEXT NOT NULL,
    dimension_key VARCHAR(100) NOT NULL,
    unit VARCHAR(50) NOT NULL,
    name VARCHAR(255) NOT NULL,
    types JSONB NOT NULL, -- ["Metered"] or other pricing types
    rate DECIMAL(10, 6),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);
```

### 8. background_jobs
Tracks background job processing for long-running tasks.

```sql
CREATE TABLE background_jobs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    job_type VARCHAR(100) NOT NULL, -- ami_conversion, marketplace_creation, etc.
    job_data JSONB NOT NULL,
    status VARCHAR(50) NOT NULL DEFAULT 'pending', -- pending, running, completed, failed
    progress_percentage INTEGER DEFAULT 0,
    result JSONB,
    error_message TEXT,
    started_at TIMESTAMP WITH TIME ZONE,
    completed_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);
```

### 9. user_sessions
Stores user session information for authentication.

```sql
CREATE TABLE user_sessions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    session_token VARCHAR(255) UNIQUE NOT NULL,
    expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);
```

## Indexes

```sql
-- Performance indexes
CREATE INDEX idx_users_email ON users(email);
CREATE INDEX idx_users_username ON users(username);
CREATE INDEX idx_aws_credentials_user_id ON aws_credentials(user_id);
CREATE INDEX idx_docker_images_user_id ON docker_images(user_id);
CREATE INDEX idx_ami_conversions_user_id ON ami_conversions(user_id);
CREATE INDEX idx_ami_conversions_status ON ami_conversions(status);
CREATE INDEX idx_marketplace_products_user_id ON marketplace_products(user_id);
CREATE INDEX idx_marketplace_products_status ON marketplace_products(status);
CREATE INDEX idx_background_jobs_user_id ON background_jobs(user_id);
CREATE INDEX idx_background_jobs_status ON background_jobs(status);
CREATE INDEX idx_user_sessions_token ON user_sessions(session_token);
CREATE INDEX idx_user_sessions_expires_at ON user_sessions(expires_at);
```

## Relationships

- A user can have multiple AWS credentials
- A user can have multiple Docker images
- A user can have multiple AMI conversions
- A user can have multiple marketplace products
- Each marketplace product can have multiple versions
- Each marketplace product can have multiple pricing dimensions
- Each background job is associated with a user

## Security Considerations

1. All AWS credentials are encrypted at rest using a service-side encryption key
2. Passwords are hashed using bcrypt
3. Session tokens are randomly generated and have expiration times
4. All timestamps use UTC timezone
5. Sensitive operations require proper authentication and authorization