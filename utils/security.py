"""
DOKTECH 2.0 - Security Utilities
Security decorators, permission checking, and related utilities
"""

import functools
import logging
from typing import Optional, List, Callable, Any
from flask import abort, request, session
from flask_login import login_required, current_user
from werkzeug.exceptions import Forbidden
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)

def require_permission(required_role):
    """
    Decorator to require specific role/permission for route access
    
    Args:
        required_role: Required UserRole enum value
    
    Usage:
        @require_permission(UserRole.ADMIN)
        def admin_only_view():
            pass
    """
    def decorator(f: Callable) -> Callable:
        @functools.wraps(f)
        @login_required
        def decorated_function(*args, **kwargs):
            if not current_user.is_authenticated:
                abort(401)
            
            if not current_user.has_permission(required_role):
                logger.warning(f"Permission denied for user {current_user.id} ({current_user.username}) "
                             f"to access {request.endpoint}. Required: {required_role.value}, "
                             f"User has: {current_user.role.value}")
                abort(403)
            
            return f(*args, **kwargs)
        return decorated_function
    return decorator

def require_active_user(f: Callable) -> Callable:
    """
    Decorator to ensure user account is active
    """
    @functools.wraps(f)
    @login_required
    def decorated_function(*args, **kwargs):
        if not current_user.is_active:
            logger.warning(f"Inactive user {current_user.id} attempted to access {request.endpoint}")
            abort(403, "Account is inactive")
        return f(*args, **kwargs)
    return decorated_function

def rate_limit(max_requests: int = 100, window_minutes: int = 15, per_user: bool = True):
    """
    Simple rate limiting decorator
    
    Args:
        max_requests: Maximum number of requests allowed
        window_minutes: Time window in minutes
        per_user: If True, limit per user; if False, limit per IP
    """
    def decorator(f: Callable) -> Callable:
        @functools.wraps(f)
        def decorated_function(*args, **kwargs):
            # Get identifier for rate limiting
            if per_user and current_user.is_authenticated:
                identifier = f"user_{current_user.id}"
            else:
                identifier = f"ip_{get_client_ip()}"
            
            # Check rate limit
            if is_rate_limited(identifier, max_requests, window_minutes):
                logger.warning(f"Rate limit exceeded for {identifier} on {request.endpoint}")
                abort(429, "Too many requests")
            
            return f(*args, **kwargs)
        return decorated_function
    return decorator

def require_secure_transport(f: Callable) -> Callable:
    """
    Decorator to require HTTPS in production
    """
    @functools.wraps(f)
    def decorated_function(*args, **kwargs):
        if not request.is_secure and not current_app.debug:
            logger.warning(f"Insecure request to {request.endpoint} from {get_client_ip()}")
            abort(400, "HTTPS required")
        return f(*args, **kwargs)
    return decorated_function

def validate_csrf_token(f: Callable) -> Callable:
    """
    Basic CSRF protection decorator
    """
    @functools.wraps(f)
    def decorated_function(*args, **kwargs):
        if request.method in ['POST', 'PUT', 'DELETE', 'PATCH']:
            token = request.form.get('csrf_token') or request.headers.get('X-CSRF-Token')
            expected_token = session.get('csrf_token')
            
            if not token or not expected_token or token != expected_token:
                logger.warning(f"CSRF token validation failed for {request.endpoint} "
                             f"from {get_client_ip()}")
                abort(403, "CSRF token validation failed")
        
        return f(*args, **kwargs)
    return decorated_function

def audit_access(action: str = None):
    """
    Decorator to automatically audit access to sensitive functions
    
    Args:
        action: Custom action name for audit log
    """
    def decorator(f: Callable) -> Callable:
        @functools.wraps(f)
        def decorated_function(*args, **kwargs):
            from services.audit_service import AuditService
            
            # Determine action name
            if action:
                audit_action = action
            else:
                audit_action = f"{f.__module__}.{f.__name__}"
            
            # Log access attempt
            user_id = current_user.id if current_user.is_authenticated else None
            
            try:
                result = f(*args, **kwargs)
                
                # Log successful access
                AuditService.log_action(
                    user_id=user_id,
                    action=f"access_{audit_action}",
                    entity_type="function",
                    entity_id=None,
                    new_values={
                        'endpoint': request.endpoint,
                        'method': request.method,
                        'success': True
                    }
                )
                
                return result
                
            except Exception as e:
                # Log failed access
                AuditService.log_action(
                    user_id=user_id,
                    action=f"access_failed_{audit_action}",
                    entity_type="function",
                    entity_id=None,
                    new_values={
                        'endpoint': request.endpoint,
                        'method': request.method,
                        'error': str(e),
                        'success': False
                    }
                )
                raise
                
        return decorated_function
    return decorator

def sanitize_input(max_length: int = 1000, allowed_chars: Optional[str] = None):
    """
    Decorator to sanitize input parameters
    
    Args:
        max_length: Maximum length for string inputs
        allowed_chars: Regex pattern for allowed characters
    """
    def decorator(f: Callable) -> Callable:
        @functools.wraps(f)
        def decorated_function(*args, **kwargs):
            # Sanitize form data
            if request.form:
                for key, value in request.form.items():
                    if isinstance(value, str):
                        # Length check
                        if len(value) > max_length:
                            abort(400, f"Input too long for field {key}")
                        
                        # Character validation
                        if allowed_chars:
                            import re
                            if not re.match(allowed_chars, value):
                                abort(400, f"Invalid characters in field {key}")
            
            return f(*args, **kwargs)
        return decorated_function
    return decorator

def check_document_access(document_id: int) -> bool:
    """
    Check if current user can access a specific document
    
    Args:
        document_id: ID of the document to check
    
    Returns:
        True if access is allowed
    """
    if not current_user.is_authenticated:
        return False
    
    try:
        from models import Document, UserRole
        
        document = Document.query.get(document_id)
        if not document:
            return False
        
        # Admin and Manager can access all documents
        if current_user.has_permission(UserRole.MANAGER):
            return True
        
        # Regular users can only access their own documents
        return document.uploaded_by == current_user.id
        
    except Exception as e:
        logger.error(f"Error checking document access: {str(e)}")
        return False

def check_validation_task_access(task_id: int) -> bool:
    """
    Check if current user can access a validation task
    
    Args:
        task_id: ID of the validation task
    
    Returns:
        True if access is allowed
    """
    if not current_user.is_authenticated:
        return False
    
    try:
        from models import ValidationTask, UserRole
        
        task = ValidationTask.query.get(task_id)
        if not task:
            return False
        
        # Admin and Manager can access all tasks
        if current_user.has_permission(UserRole.MANAGER):
            return True
        
        # Analysts can access assigned tasks or unassigned tasks
        if current_user.has_permission(UserRole.ANALYST):
            return task.assigned_to is None or task.assigned_to == current_user.id
        
        return False
        
    except Exception as e:
        logger.error(f"Error checking validation task access: {str(e)}")
        return False

def get_client_ip() -> str:
    """
    Get the real client IP address, accounting for proxies
    
    Returns:
        Client IP address
    """
    # Check for forwarded headers (common with load balancers/proxies)
    forwarded_ips = request.headers.get('X-Forwarded-For', '')
    if forwarded_ips:
        # Take the first IP (original client)
        client_ip = forwarded_ips.split(',')[0].strip()
        if client_ip:
            return client_ip
    
    # Check other common proxy headers
    proxy_headers = [
        'X-Real-IP',
        'X-Forwarded',
        'X-Cluster-Client-IP',
        'CF-Connecting-IP',  # Cloudflare
    ]
    
    for header in proxy_headers:
        ip = request.headers.get(header)
        if ip:
            return ip.split(',')[0].strip()
    
    # Fall back to direct connection
    return request.environ.get('REMOTE_ADDR', 'unknown')

def is_safe_redirect_url(url: str) -> bool:
    """
    Check if a redirect URL is safe (prevents open redirect attacks)
    
    Args:
        url: URL to validate
    
    Returns:
        True if URL is safe for redirect
    """
    if not url:
        return False
    
    try:
        from urllib.parse import urlparse, urljoin
        
        # Parse the URL
        parsed = urlparse(url)
        
        # Only allow relative URLs or same-host URLs
        if parsed.netloc:
            # If there's a network location, it must match current host
            return parsed.netloc == request.host
        
        # For relative URLs, ensure they don't contain suspicious patterns
        suspicious_patterns = [
            'javascript:',
            'data:',
            'vbscript:',
            'file://',
            '/\\',  # UNC path attempt
        ]
        
        url_lower = url.lower()
        for pattern in suspicious_patterns:
            if pattern in url_lower:
                return False
        
        return True
        
    except Exception:
        return False

def generate_csrf_token() -> str:
    """
    Generate a CSRF token for the current session
    
    Returns:
        CSRF token string
    """
    import secrets
    
    token = secrets.token_urlsafe(32)
    session['csrf_token'] = token
    return token

def validate_password_strength(password: str) -> tuple[bool, List[str]]:
    """
    Validate password strength
    
    Args:
        password: Password to validate
    
    Returns:
        Tuple of (is_strong, list_of_issues)
    """
    issues = []
    
    if len(password) < 8:
        issues.append("Password must be at least 8 characters long")
    
    if len(password) > 128:
        issues.append("Password must be less than 128 characters long")
    
    if not any(c.islower() for c in password):
        issues.append("Password must contain at least one lowercase letter")
    
    if not any(c.isupper() for c in password):
        issues.append("Password must contain at least one uppercase letter")
    
    if not any(c.isdigit() for c in password):
        issues.append("Password must contain at least one digit")
    
    special_chars = "!@#$%^&*()_+-=[]{}|;:,.<>?"
    if not any(c in special_chars for c in password):
        issues.append("Password must contain at least one special character")
    
    # Check for common weak patterns
    weak_patterns = [
        "password", "123456", "qwerty", "admin", "user",
        "login", "welcome", "guest", "test", "demo"
    ]
    
    password_lower = password.lower()
    for pattern in weak_patterns:
        if pattern in password_lower:
            issues.append(f"Password contains common weak pattern: {pattern}")
            break
    
    return len(issues) == 0, issues

def is_rate_limited(identifier: str, max_requests: int, window_minutes: int) -> bool:
    """
    Check if an identifier is rate limited
    
    Args:
        identifier: Unique identifier (user ID, IP, etc.)
        max_requests: Maximum requests allowed
        window_minutes: Time window in minutes
    
    Returns:
        True if rate limited
    """
    try:
        # Use a simple in-memory store for rate limiting
        # In production, use Redis or similar
        if not hasattr(is_rate_limited, 'store'):
            is_rate_limited.store = {}
        
        now = datetime.utcnow()
        window_start = now - timedelta(minutes=window_minutes)
        
        # Clean old entries
        key = f"rate_limit_{identifier}"
        if key in is_rate_limited.store:
            # Filter out old requests
            is_rate_limited.store[key] = [
                timestamp for timestamp in is_rate_limited.store[key]
                if timestamp > window_start
            ]
        else:
            is_rate_limited.store[key] = []
        
        # Check current request count
        current_requests = len(is_rate_limited.store[key])
        
        if current_requests >= max_requests:
            return True
        
        # Add current request
        is_rate_limited.store[key].append(now)
        return False
        
    except Exception as e:
        logger.error(f"Rate limiting error: {str(e)}")
        # Fail open on errors
        return False

def mask_sensitive_fields(data: dict, sensitive_fields: List[str] = None) -> dict:
    """
    Mask sensitive fields in a dictionary for logging
    
    Args:
        data: Dictionary to mask
        sensitive_fields: List of field names to mask
    
    Returns:
        Dictionary with sensitive fields masked
    """
    if sensitive_fields is None:
        sensitive_fields = [
            'password', 'token', 'secret', 'key', 'api_key',
            'authorization', 'auth', 'session', 'cookie'
        ]
    
    masked_data = data.copy()
    
    for key, value in masked_data.items():
        key_lower = key.lower()
        
        # Check if field should be masked
        should_mask = any(sensitive_field in key_lower for sensitive_field in sensitive_fields)
        
        if should_mask:
            if isinstance(value, str) and value:
                # Show first 2 and last 2 characters for strings
                if len(value) > 4:
                    masked_data[key] = f"{value[:2]}***{value[-2:]}"
                else:
                    masked_data[key] = "***"
            else:
                masked_data[key] = "***"
    
    return masked_data

def log_security_event(event_type: str, details: dict = None, severity: str = 'info'):
    """
    Log security-related events
    
    Args:
        event_type: Type of security event
        details: Additional details about the event
        severity: Event severity (info, warning, error, critical)
    """
    try:
        from services.audit_service import AuditService
        
        if details is None:
            details = {}
        
        # Add request context
        security_details = {
            'event_type': event_type,
            'severity': severity,
            'ip_address': get_client_ip(),
            'user_agent': request.headers.get('User-Agent', 'Unknown'),
            'endpoint': request.endpoint,
            'method': request.method,
            'timestamp': datetime.utcnow().isoformat(),
            **details
        }
        
        # Mask sensitive information
        security_details = mask_sensitive_fields(security_details)
        
        user_id = current_user.id if current_user.is_authenticated else None
        
        AuditService.log_security_event(
            event_type=event_type,
            details=security_details,
            user_id=user_id
        )
        
        # Also log to application logger based on severity
        log_message = f"Security event [{event_type}]: {details.get('message', 'No message')}"
        
        if severity == 'critical':
            logger.critical(log_message)
        elif severity == 'error':
            logger.error(log_message)
        elif severity == 'warning':
            logger.warning(log_message)
        else:
            logger.info(log_message)
            
    except Exception as e:
        logger.error(f"Failed to log security event: {str(e)}")
