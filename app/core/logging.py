"""
Logging configuration for SnapFlow API service.
"""

import logging
import logging.config
import sys
from typing import Dict, Any
import json
from datetime import datetime, timezone

from app.config import settings


class JSONFormatter(logging.Formatter):
    """
    Custom JSON formatter for structured logging.
    """
    
    def format(self, record: logging.LogRecord) -> str:
        """
        Format log record as JSON.
        
        Args:
            record: Log record to format
            
        Returns:
            JSON formatted log string
        """
        # Create base log entry
        log_entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "module": record.module,
            "function": record.funcName,
            "line": record.lineno
        }
        
        # Add exception info if present
        if record.exc_info:
            log_entry["exception"] = self.formatException(record.exc_info)
        
        # Add extra fields
        for key, value in record.__dict__.items():
            if key not in {
                "name", "msg", "args", "levelname", "levelno", "pathname",
                "filename", "module", "lineno", "funcName", "created",
                "msecs", "relativeCreated", "thread", "threadName",
                "processName", "process", "getMessage", "exc_info",
                "exc_text", "stack_info"
            }:
                log_entry[key] = value
        
        return json.dumps(log_entry)


class ColoredFormatter(logging.Formatter):
    """
    Colored formatter for console output in development.
    """
    
    # ANSI color codes
    COLORS = {
        "DEBUG": "\033[36m",      # Cyan
        "INFO": "\033[32m",       # Green
        "WARNING": "\033[33m",    # Yellow
        "ERROR": "\033[31m",      # Red
        "CRITICAL": "\033[35m",   # Magenta
        "RESET": "\033[0m"        # Reset
    }
    
    def format(self, record: logging.LogRecord) -> str:
        """
        Format log record with colors.
        
        Args:
            record: Log record to format
            
        Returns:
            Colored log string
        """
        # Get color for level
        color = self.COLORS.get(record.levelname, self.COLORS["RESET"])
        reset = self.COLORS["RESET"]
        
        # Format the message
        formatted = super().format(record)
        
        # Add color
        return f"{color}[{record.levelname}]{reset} {formatted}"


def get_logging_config() -> Dict[str, Any]:
    """
    Get logging configuration based on settings.
    
    Returns:
        Logging configuration dictionary
    """
    if settings.debug:
        # Development configuration with colored console output
        return {
            "version": 1,
            "disable_existing_loggers": False,
            "formatters": {
                "default": {
                    "()": ColoredFormatter,
                    "format": "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
                },
                "detailed": {
                    "()": ColoredFormatter,
                    "format": "%(asctime)s - %(name)s - %(levelname)s - %(module)s:%(funcName)s:%(lineno)d - %(message)s"
                }
            },
            "handlers": {
                "console": {
                    "class": "logging.StreamHandler",
                    "level": settings.log_level,
                    "formatter": "default",
                    "stream": sys.stdout
                },
                "console_detailed": {
                    "class": "logging.StreamHandler",
                    "level": "DEBUG",
                    "formatter": "detailed",
                    "stream": sys.stdout
                }
            },
            "loggers": {
                "": {  # Root logger
                    "level": settings.log_level,
                    "handlers": ["console"]
                },
                "app": {
                    "level": "DEBUG",
                    "handlers": ["console_detailed"],
                    "propagate": False
                },
                "uvicorn": {
                    "level": "INFO",
                    "handlers": ["console"],
                    "propagate": False
                },
                "sqlalchemy.engine": {
                    "level": "WARNING",
                    "handlers": ["console"],
                    "propagate": False
                }
            }
        }
    else:
        # Production configuration with JSON formatting
        return {
            "version": 1,
            "disable_existing_loggers": False,
            "formatters": {
                "json": {
                    "()": JSONFormatter
                }
            },
            "handlers": {
                "console": {
                    "class": "logging.StreamHandler",
                    "level": settings.log_level,
                    "formatter": "json",
                    "stream": sys.stdout
                }
            },
            "loggers": {
                "": {  # Root logger
                    "level": settings.log_level,
                    "handlers": ["console"]
                },
                "app": {
                    "level": "DEBUG",
                    "handlers": ["console"],
                    "propagate": False
                },
                "uvicorn": {
                    "level": "INFO",
                    "handlers": ["console"],
                    "propagate": False
                },
                "sqlalchemy.engine": {
                    "level": "WARNING",
                    "handlers": ["console"],
                    "propagate": False
                }
            }
        }


def setup_logging():
    """
    Setup logging configuration.
    """
    config = get_logging_config()
    logging.config.dictConfig(config)
    
    # Log configuration
    logger = logging.getLogger(__name__)
    logger.info(
        "Logging configured",
        extra={
            "log_level": settings.log_level,
            "debug_mode": settings.debug
        }
    )


class LoggerMixin:
    """
    Mixin class to add logging capabilities to other classes.
    """
    
    @property
    def logger(self) -> logging.Logger:
        """
        Get logger for this class.
        
        Returns:
            Logger instance
        """
        return logging.getLogger(self.__class__.__module__ + "." + self.__class__.__name__)


def get_logger(name: str = None) -> logging.Logger:
    """
    Get a logger instance.
    
    Args:
        name: Logger name (defaults to calling module)
        
    Returns:
        Logger instance
    """
    if name is None:
        # Get calling module name
        import inspect
        frame = inspect.currentframe().f_back
        name = frame.f_globals.get("__name__", "unknown")
    
    return logging.getLogger(name)


class RequestLogger:
    """
    Utility class for request logging.
    """
    
    @staticmethod
    def log_request(
        method: str,
        url: str,
        client_ip: str,
        user_id: str = None,
        request_id: str = None
    ):
        """
        Log incoming request.
        
        Args:
            method: HTTP method
            url: Request URL
            client_ip: Client IP address
            user_id: User ID (if authenticated)
            request_id: Request ID
        """
        logger = get_logger("request")
        
        extra = {
            "method": method,
            "url": url,
            "client_ip": client_ip
        }
        
        if user_id:
            extra["user_id"] = user_id
        
        if request_id:
            extra["request_id"] = request_id
        
        logger.info("Request received", extra=extra)
    
    @staticmethod
    def log_response(
        method: str,
        url: str,
        status_code: int,
        process_time: float,
        client_ip: str,
        user_id: str = None,
        request_id: str = None
    ):
        """
        Log response.
        
        Args:
            method: HTTP method
            url: Request URL
            status_code: Response status code
            process_time: Request processing time
            client_ip: Client IP address
            user_id: User ID (if authenticated)
            request_id: Request ID
        """
        logger = get_logger("response")
        
        extra = {
            "method": method,
            "url": url,
            "status_code": status_code,
            "process_time": process_time,
            "client_ip": client_ip
        }
        
        if user_id:
            extra["user_id"] = user_id
        
        if request_id:
            extra["request_id"] = request_id
        
        logger.info("Response sent", extra=extra)


class SecurityLogger:
    """
    Utility class for security-related logging.
    """
    
    @staticmethod
    def log_authentication_attempt(
        email: str,
        success: bool,
        client_ip: str,
        user_agent: str = None,
        request_id: str = None,
        reason: str = None
    ):
        """
        Log authentication attempt.
        
        Args:
            email: User email
            success: Whether authentication was successful
            client_ip: Client IP address
            user_agent: User agent string
            request_id: Request ID
            reason: Reason for authentication failure (optional)
        """
        logger = get_logger("security.auth")
        
        extra = {
            "email": email,
            "success": success,
            "client_ip": client_ip
        }
        
        if user_agent:
            extra["user_agent"] = user_agent
        
        if request_id:
            extra["request_id"] = request_id
        
        if reason:
            extra["reason"] = reason
        
        if success:
            logger.info("Authentication successful", extra=extra)
        else:
            logger.warning("Authentication failed", extra=extra)
    
    @staticmethod
    def log_authorization_check(
        user_id: str,
        resource: str,
        action: str,
        allowed: bool,
        client_ip: str,
        request_id: str = None
    ):
        """
        Log authorization check.
        
        Args:
            user_id: User ID
            resource: Resource being accessed
            action: Action being performed
            allowed: Whether access was allowed
            client_ip: Client IP address
            request_id: Request ID
        """
        logger = get_logger("security.authz")
        
        extra = {
            "user_id": user_id,
            "resource": resource,
            "action": action,
            "allowed": allowed,
            "client_ip": client_ip
        }
        
        if request_id:
            extra["request_id"] = request_id
        
        if allowed:
            logger.debug("Authorization check passed", extra=extra)
        else:
            logger.warning("Authorization check failed", extra=extra)


class AuditLogger:
    """
    Utility class for audit logging.
    """
    
    @staticmethod
    def log_action(
        user_id: str,
        action: str,
        resource_type: str,
        resource_id: str = None,
        details: dict = None,
        client_ip: str = None,
        request_id: str = None
    ):
        """
        Log user action for audit purposes.
        
        Args:
            user_id: User ID
            action: Action performed
            resource_type: Type of resource
            resource_id: Resource ID (if applicable)
            details: Additional details
            client_ip: Client IP address
            request_id: Request ID
        """
        logger = get_logger("audit")
        
        extra = {
            "user_id": user_id,
            "action": action,
            "resource_type": resource_type
        }
        
        if resource_id:
            extra["resource_id"] = resource_id
        
        if details:
            extra["details"] = details
        
        if client_ip:
            extra["client_ip"] = client_ip
        
        if request_id:
            extra["request_id"] = request_id
        
        logger.info("User action", extra=extra)