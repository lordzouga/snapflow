"""
Pydantic schemas for SnapFlow API service.
"""

from .auth import (
    UserRegister,
    UserLogin,
    UserResponse,
    TokenResponse,
    RefreshTokenRequest,
    PasswordResetRequest,
    PasswordResetConfirm,
    EmailVerificationRequest,
    ChangePasswordRequest
)
from .aws import (
    AWSCredentialCreate,
    AWSCredentialUpdate,
    AWSCredentialResponse,
    AWSCredentialTest,
    AWSCredentialTestResponse,
    AWSCredentialList,
    AWSCredentialPublic
)
from .docker import (
    DockerImageParseRequest,
    DockerImageResponse,
    DockerImageCreate,
    DockerImageUpdate,
    DockerImageList,
    LLMProviderConfig,
    ParseProgress,
    RegistryType,
    SupportedRegistries
)
from .conversion import (
    AMIConversionCreate,
    AMIConversionUpdate,
    AMIConversionResponse,
    AMIConversionLog,
    AMIConversionList,
    ConversionProgress,
    BaseAMIOptions,
    BaseAMIResponse,
    InstanceType,
    InstanceTypeList
)
from .marketplace import (
    MarketplaceProductCreate,
    MarketplaceProductUpdate,
    MarketplaceProductResponse,
    MarketplaceProductList,
    MarketplaceProductSubmit,
    MarketplaceProductStatus,
    PricingDimensionCreate,
    PricingDimensionUpdate,
    PricingDimensionResponse,
    PricingDimensionList,
    MarketplaceCategoryList
)
from .job import (
    BackgroundJobCreate,
    BackgroundJobUpdate,
    BackgroundJobResponse,
    BackgroundJobList,
    JobProgress,
    JobCancelRequest,
    JobRetryRequest,
    JobLogList,
    JobQueueStats,
    JobStatus,
    JobType,
    JobLogEntry,
    JobWorkerStatus,
    JobWorkerList
)

# These will be added as we create them
# from .user import (
#     UserCreate,
#     UserUpdate,
#     UserPublic,
#     UserProfile
# )

__all__ = [
    # Auth schemas
    "UserRegister",
    "UserLogin",
    "UserResponse",
    "TokenResponse",
    "RefreshTokenRequest",
    "PasswordResetRequest",
    "PasswordResetConfirm",
    "EmailVerificationRequest",
    "ChangePasswordRequest",
    
    # AWS schemas
    "AWSCredentialCreate",
    "AWSCredentialUpdate",
    "AWSCredentialResponse",
    "AWSCredentialTest",
    "AWSCredentialTestResponse",
    "AWSCredentialList",
    "AWSCredentialPublic",
    
    # Docker schemas
    "DockerImageParseRequest",
    "DockerImageResponse",
    "DockerImageCreate",
    "DockerImageUpdate",
    "DockerImageList",
    "LLMProviderConfig",
    "ParseProgress",
    "RegistryType",
    "SupportedRegistries",
    
    # Conversion schemas
    "AMIConversionCreate",
    "AMIConversionUpdate",
    "AMIConversionResponse",
    "AMIConversionLog",
    "AMIConversionList",
    "ConversionProgress",
    "BaseAMIOptions",
    "BaseAMIResponse",
    "InstanceType",
    "InstanceTypeList",
    
    # Marketplace schemas
    "MarketplaceProductCreate",
    "MarketplaceProductUpdate",
    "MarketplaceProductResponse",
    "MarketplaceProductList",
    "MarketplaceProductSubmit",
    "MarketplaceProductStatus",
    "PricingDimensionCreate",
    "PricingDimensionUpdate",
    "PricingDimensionResponse",
    "PricingDimensionList",
    "MarketplaceCategoryList",
    
    # Job schemas
    "BackgroundJobCreate",
    "BackgroundJobUpdate",
    "BackgroundJobResponse",
    "BackgroundJobList",
    "JobProgress",
    "JobCancelRequest",
    "JobRetryRequest",
    "JobLogList",
    "JobQueueStats",
    "JobStatus",
    "JobType",
    "JobLogEntry",
    "JobWorkerStatus",
    "JobWorkerList",
    
    # These will be added as we create them
    # "UserCreate",
    # "UserUpdate",
    # "UserPublic",
    # "UserProfile",
]