"""
LLM service for parsing Docker registry pages.
"""

import json
import asyncio
from typing import Dict, Any, Optional, List
from abc import ABC, abstractmethod
import aiohttp
from bs4 import BeautifulSoup
from openai import AsyncOpenAI

from app.config import settings
from app.core.exceptions import LLMError, ValidationError
from app.core.logging import get_logger

logger = get_logger(__name__)


class LLMProvider(ABC):
    """
    Abstract base class for LLM providers.
    """
    
    @abstractmethod
    async def parse_docker_registry_page(self, url: str, html_content: str) -> Dict[str, Any]:
        """
        Parse Docker registry page content.
        
        Args:
            url: Registry page URL
            html_content: HTML content of the page
            
        Returns:
            Parsed data dictionary
        """
        pass


class OpenAICompatibleProvider(LLMProvider):
    """
    OpenAI-compatible LLM provider that can work with OpenAI, DeepSeek, OpenRouter, etc.
    """
    
    def __init__(self, api_key: str, base_url: str, model: str, provider_name: str):
        self.client = AsyncOpenAI(
            api_key=api_key,
            base_url=base_url
        )
        self.model = model
        self.provider_name = provider_name
    
    async def parse_docker_registry_page(self, url: str, html_content: str) -> Dict[str, Any]:
        """
        Parse Docker registry page using OpenAI-compatible API.
        
        Args:
            url: Registry page URL
            html_content: HTML content of the page
            
        Returns:
            Parsed data dictionary
        """
        try:
            # Extract visible text from HTML
            soup = BeautifulSoup(html_content, 'html.parser')
            visible_text = soup.get_text()
            
            # Limit text length to avoid token limits
            max_length = 10000
            if len(visible_text) > max_length:
                visible_text = visible_text[:max_length] + "..."
            
            # Create prompt
            prompt = f"""
            Parse the following Docker Hub page content and extract the image information in JSON format.
            
            URL: {url}
            
            Content:
            {visible_text}
            
            Extract the following information and return it as a JSON object:
            - image_name: The name of the Docker image
            - image_tag: The specific tag/version of the image
            - description: A brief description of the image
            - size: The size of the image if available
            - architecture: The architecture (e.g., amd64, arm64) if available
            - os: The operating system if available
            - pulls: Number of pulls if available
            - stars: Number of stars if available
            - last_updated: Last updated date if available
            - official: Whether this is an official image (true/false)
            
            Return only the JSON object, no additional text.
            """
            
            # Call OpenAI-compatible API
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": "You are a helpful assistant that parses Docker Hub pages and extracts image information in JSON format."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.1,
                max_tokens=1000
            )
            
            if not response.choices:
                raise LLMError(f"No response from {self.provider_name} API")
            
            content = response.choices[0].message.content
            
            # Extract JSON from response
            try:
                # Look for JSON in the response
                start_idx = content.find('{')
                end_idx = content.rfind('}') + 1
                
                if start_idx >= 0 and end_idx > start_idx:
                    json_str = content[start_idx:end_idx]
                    parsed_data = json.loads(json_str)
                    return parsed_data
                else:
                    raise ValueError("No JSON found in response")
            except json.JSONDecodeError as e:
                logger.error(f"Failed to parse JSON from {self.provider_name} response: {e}")
                raise LLMError(f"Failed to parse response: {str(e)}")
                
        except Exception as e:
            logger.error(f"{self.provider_name} API error: {str(e)}")
            raise LLMError(f"{self.provider_name} API error: {str(e)}")


# Provider configurations
PROVIDER_CONFIGS = {
    "openai": {
        "base_url": "https://api.openai.com/v1",
        "default_model": "gpt-3.5-turbo",
        "env_key": "openai_api_key"
    },
    "deepseek": {
        "base_url": "https://api.deepseek.com",
        "default_model": "deepseek-chat",
        "env_key": "deepseek_api_key"
    },
    "openrouter": {
        "base_url": "https://openrouter.ai/api/v1",
        "default_model": "openai/gpt-3.5-turbo",
        "env_key": "openrouter_api_key"
    }
}


class LLMService:
    """
    Service for managing LLM providers and parsing Docker registry pages.
    """
    
    def __init__(self):
        self.providers = {}
        self._initialize_providers()
    
    def _initialize_providers(self):
        """Initialize available LLM providers."""
        for provider_name, config in PROVIDER_CONFIGS.items():
            api_key = getattr(settings, config["env_key"], None)
            if api_key:
                try:
                    self.providers[provider_name] = OpenAICompatibleProvider(
                        api_key=api_key,
                        base_url=config["base_url"],
                        model=config["default_model"],
                        provider_name=provider_name
                    )
                    logger.info(f"{provider_name.capitalize()} provider initialized")
                except Exception as e:
                    logger.error(f"Failed to initialize {provider_name} provider: {str(e)}")
    
    def is_provider_available(self, provider: str) -> bool:
        """
        Check if an LLM provider is available.
        
        Args:
            provider: Provider name
            
        Returns:
            True if provider is available
        """
        return provider in self.providers
    
    def get_available_providers(self) -> List[str]:
        """
        Get list of available LLM providers.
        
        Returns:
            List of provider names
        """
        return list(self.providers.keys())
    
    def get_provider_info(self, provider: str) -> Dict[str, Any]:
        """
        Get information about a specific provider.
        
        Args:
            provider: Provider name
            
        Returns:
            Provider information dictionary
        """
        if provider not in PROVIDER_CONFIGS:
            raise ValidationError(f"Unknown provider: {provider}")
        
        config = PROVIDER_CONFIGS[provider]
        return {
            "name": provider,
            "base_url": config["base_url"],
            "default_model": config["default_model"],
            "available": self.is_provider_available(provider)
        }
    
    def get_all_providers_info(self) -> Dict[str, Dict[str, Any]]:
        """
        Get information about all providers.
        
        Returns:
            Dictionary of provider information
        """
        return {
            provider: self.get_provider_info(provider)
            for provider in PROVIDER_CONFIGS.keys()
        }
    
    async def parse_docker_registry_page(
        self,
        url: str,
        provider: str = None,
        html_content: str = None
    ) -> Dict[str, Any]:
        """
        Parse Docker registry page using specified LLM provider.
        
        Args:
            url: Registry page URL
            provider: LLM provider to use (default: configured default)
            html_content: HTML content of the page (if None, will be fetched)
            
        Returns:
            Parsed data dictionary
            
        Raises:
            LLMError: If parsing fails
            ValidationError: If parameters are invalid
        """
        try:
            # Validate URL
            if not url or not url.strip():
                raise ValidationError("URL is required")
            
            # Use default provider if not specified
            if not provider:
                provider = settings.default_llm_provider or "openai"
            
            # Check if provider is valid
            if provider not in PROVIDER_CONFIGS:
                raise ValidationError(f"Unknown provider: {provider}")
            
            # Check if provider is available
            if not self.is_provider_available(provider):
                raise ValidationError(f"LLM provider '{provider}' is not available")
            
            # Fetch HTML content if not provided
            if not html_content:
                html_content = await self._fetch_html_content(url)
            
            # Parse using specified provider
            llm_provider = self.providers[provider]
            parsed_data = await llm_provider.parse_docker_registry_page(url, html_content)
            
            # Validate parsed data
            if not parsed_data or not isinstance(parsed_data, dict):
                raise LLMError("Invalid parsed data received from LLM")
            
            # Add metadata
            parsed_data["source_url"] = url
            parsed_data["llm_provider"] = provider
            parsed_data["parsed_at"] = asyncio.get_event_loop().time()
            
            return parsed_data
            
        except (ValidationError, LLMError):
            raise
        except Exception as e:
            logger.error(f"Failed to parse Docker registry page: {str(e)}")
            raise LLMError(f"Failed to parse Docker registry page: {str(e)}")
    
    async def _fetch_html_content(self, url: str) -> str:
        """
        Fetch HTML content from URL.
        
        Args:
            url: URL to fetch
            
        Returns:
            HTML content
            
        Raises:
            LLMError: If fetching fails
        """
        try:
            timeout = aiohttp.ClientTimeout(total=30)
            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
            }
            
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.get(url, headers=headers) as response:
                    if response.status == 200:
                        return await response.text()
                    else:
                        raise LLMError(f"Failed to fetch content: HTTP {response.status}")
                        
        except asyncio.TimeoutError:
            raise LLMError("Request timed out")
        except Exception as e:
            raise LLMError(f"Failed to fetch HTML content: {str(e)}")
    
    def get_registry_type_from_url(self, url: str) -> str:
        """
        Determine registry type from URL.
        
        Args:
            url: Registry URL
            
        Returns:
            Registry type
        """
        url_lower = url.lower()
        
        if "hub.docker.com" in url_lower:
            return "dockerhub"
        elif "amazonaws.com" in url_lower and "ecr" in url_lower:
            return "ecr"
        elif "ghcr.io" in url_lower:
            return "github"
        elif "quay.io" in url_lower:
            return "quay"
        elif "gcr.io" in url_lower:
            return "gcr"
        else:
            return "unknown"
    
    def extract_image_name_from_url(self, url: str) -> Optional[str]:
        """
        Extract image name from Docker Hub URL.
        
        Args:
            url: Registry URL
            
        Returns:
            Image name or None
        """
        import re
        
        # Docker Hub pattern: https://hub.docker.com/r/{image}/tags
        dockerhub_pattern = r"https?://hub\.docker\.com/r/([^/]+)/"
        match = re.search(dockerhub_pattern, url)
        if match:
            return match.group(1)
        
        # ECR pattern: https://{account}.dkr.ecr.{region}.amazonaws.com/{repository}
        ecr_pattern = r"https?://[^/]+\.dkr\.ecr\.[^/]+\.amazonaws\.com/([^/]+)"
        match = re.search(ecr_pattern, url)
        if match:
            return match.group(1)
        
        return None


# Global LLM service instance
llm_service = LLMService()