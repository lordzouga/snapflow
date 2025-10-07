"""
LLM service for parsing Docker registry pages.
"""

import json
import asyncio
from typing import Dict, Any, Optional, List
from abc import ABC, abstractmethod
import aiohttp
from bs4 import BeautifulSoup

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


class OpenRouterProvider(LLMProvider):
    """
    OpenRouter LLM provider.
    """
    
    def __init__(self, api_key: str, model: str = "openai/gpt-3.5-turbo"):
        self.api_key = api_key
        self.model = model
        self.base_url = "https://openrouter.ai/api/v1"
    
    async def parse_docker_registry_page(self, url: str, html_content: str) -> Dict[str, Any]:
        """
        Parse Docker registry page using OpenRouter.
        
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
            
            # Prepare request
            headers = {
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "HTTP-Referer": "https://snapflow.com",
                "X-Title": "SnapFlow Docker Registry Parser"
            }
            
            data = {
                "model": self.model,
                "messages": [
                    {"role": "system", "content": "You are a helpful assistant that parses Docker Hub pages and extracts image information in JSON format."},
                    {"role": "user", "content": prompt}
                ],
                "temperature": 0.1,
                "max_tokens": 1000
            }
            
            # Call OpenRouter API
            timeout = aiohttp.ClientTimeout(total=60)
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.post(
                    f"{self.base_url}/chat/completions",
                    headers=headers,
                    json=data
                ) as response:
                    if response.status != 200:
                        error_text = await response.text()
                        logger.error(f"OpenRouter API error: {response.status} - {error_text}")
                        raise LLMError(f"OpenRouter API error: {response.status}")
                    
                    response_data = await response.json()
                    
                    if "choices" not in response_data or not response_data["choices"]:
                        raise LLMError("Invalid response from OpenRouter API")
                    
                    content = response_data["choices"][0]["message"]["content"]
            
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
                logger.error(f"Failed to parse JSON from OpenRouter response: {e}")
                raise LLMError(f"Failed to parse response: {str(e)}")
                
        except Exception as e:
            logger.error(f"OpenRouter API error: {str(e)}")
            raise LLMError(f"OpenRouter API error: {str(e)}")


class LLMService:
    """
    Service for managing LLM providers and parsing Docker registry pages.
    """
    
    def __init__(self):
        self.providers = {}
        self._initialize_providers()
    
    def _initialize_providers(self):
        """Initialize available LLM providers."""
        # Initialize OpenRouter provider
        if hasattr(settings, 'openrouter_api_key') and settings.openrouter_api_key:
            self.providers["openrouter"] = OpenRouterProvider(
                api_key=settings.openrouter_api_key
            )
            logger.info("OpenRouter provider initialized")
    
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
                provider = "openrouter"  # Default to OpenRouter
            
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