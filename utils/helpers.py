"""
DOKTECH 2.0 - Helper Utilities
Common utility functions used throughout the application
"""

import os
import hashlib
import mimetypes
import re
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any, Tuple
from urllib.parse import urlparse, urljoin
from werkzeug.utils import secure_filename
import magic
import logging

logger = logging.getLogger(__name__)

def allowed_file(filename: str, allowed_extensions: Optional[List[str]] = None) -> bool:
    """
    Check if a filename has an allowed extension
    
    Args:
        filename: The filename to check
        allowed_extensions: List of allowed extensions (default: PDF, images)
    
    Returns:
        True if file extension is allowed
    """
    if allowed_extensions is None:
        allowed_extensions = {'pdf', 'png', 'jpg', 'jpeg', 'gif', 'tiff', 'bmp'}
    
    return '.' in filename and \
           get_file_extension(filename).lower() in allowed_extensions

def get_file_extension(filename: str) -> str:
    """
    Get the file extension from a filename
    
    Args:
        filename: The filename
    
    Returns:
        File extension without the dot
    """
    return filename.rsplit('.', 1)[1] if '.' in filename else ''

def get_file_hash(file_path: str, algorithm: str = 'sha256') -> str:
    """
    Calculate hash of a file
    
    Args:
        file_path: Path to the file
        algorithm: Hash algorithm to use (md5, sha256, etc.)
    
    Returns:
        Hex digest of the file hash
    """
    try:
        hash_algo = hashlib.new(algorithm)
        with open(file_path, 'rb') as f:
            for chunk in iter(lambda: f.read(4096), b''):
                hash_algo.update(chunk)
        return hash_algo.hexdigest()
    except Exception as e:
        logger.error(f"Failed to calculate file hash: {str(e)}")
        return ''

def get_file_mime_type(file_path: str) -> str:
    """
    Get MIME type of a file using both mimetypes and python-magic
    
    Args:
        file_path: Path to the file
    
    Returns:
        MIME type string
    """
    try:
        # First try with mimetypes
        mime_type, _ = mimetypes.guess_type(file_path)
        
        if mime_type:
            return mime_type
        
        # Fallback to python-magic if available
        try:
            mime_type = magic.from_file(file_path, mime=True)
            return mime_type
        except Exception:
            pass
        
        # Final fallback based on extension
        extension = get_file_extension(file_path).lower()
        extension_map = {
            'pdf': 'application/pdf',
            'png': 'image/png',
            'jpg': 'image/jpeg',
            'jpeg': 'image/jpeg',
            'gif': 'image/gif',
            'tiff': 'image/tiff',
            'bmp': 'image/bmp'
        }
        
        return extension_map.get(extension, 'application/octet-stream')
        
    except Exception as e:
        logger.error(f"Failed to determine MIME type: {str(e)}")
        return 'application/octet-stream'

def sanitize_filename(filename: str) -> str:
    """
    Sanitize a filename for safe storage
    
    Args:
        filename: Original filename
    
    Returns:
        Sanitized filename
    """
    # Use werkzeug's secure_filename as base
    filename = secure_filename(filename)
    
    # Additional sanitization
    filename = re.sub(r'[^\w\s.-]', '', filename)  # Remove special chars except dot, dash, underscore
    filename = re.sub(r'[-\s]+', '-', filename)    # Replace spaces and multiple dashes with single dash
    filename = filename.strip('.-')                # Remove leading/trailing dots and dashes
    
    # Ensure filename is not empty
    if not filename:
        filename = f"file_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    
    return filename

def generate_unique_filename(original_filename: str, destination_dir: str) -> str:
    """
    Generate a unique filename that doesn't conflict with existing files
    
    Args:
        original_filename: Original filename
        destination_dir: Directory where file will be stored
    
    Returns:
        Unique filename
    """
    base_name, extension = os.path.splitext(sanitize_filename(original_filename))
    
    # Add timestamp prefix
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    filename = f"{timestamp}_{base_name}{extension}"
    
    # Ensure uniqueness
    counter = 1
    while os.path.exists(os.path.join(destination_dir, filename)):
        filename = f"{timestamp}_{base_name}_{counter}{extension}"
        counter += 1
    
    return filename

def format_file_size(size_bytes: int) -> str:
    """
    Format file size in human readable format
    
    Args:
        size_bytes: Size in bytes
    
    Returns:
        Formatted size string (e.g., "1.2 MB")
    """
    if size_bytes == 0:
        return "0 bytes"
    
    size_names = ["bytes", "KB", "MB", "GB", "TB"]
    i = 0
    
    while size_bytes >= 1024 and i < len(size_names) - 1:
        size_bytes /= 1024.0
        i += 1
    
    if i == 0:
        return f"{int(size_bytes)} {size_names[i]}"
    else:
        return f"{size_bytes:.1f} {size_names[i]}"

def validate_file_safety(file_path: str, max_size: int = 100 * 1024 * 1024) -> Tuple[bool, str]:
    """
    Validate that a file is safe to process
    
    Args:
        file_path: Path to the file
        max_size: Maximum allowed file size in bytes
    
    Returns:
        Tuple of (is_valid, error_message)
    """
    try:
        # Check if file exists
        if not os.path.exists(file_path):
            return False, "File does not exist"
        
        # Check file size
        file_size = os.path.getsize(file_path)
        if file_size > max_size:
            return False, f"File size ({format_file_size(file_size)}) exceeds maximum allowed size ({format_file_size(max_size)})"
        
        if file_size == 0:
            return False, "File is empty"
        
        # Check file extension
        filename = os.path.basename(file_path)
        if not allowed_file(filename):
            return False, f"File type not allowed: {get_file_extension(filename)}"
        
        # Basic MIME type validation
        mime_type = get_file_mime_type(file_path)
        allowed_mime_types = {
            'application/pdf',
            'image/png', 'image/jpeg', 'image/gif', 'image/tiff', 'image/bmp'
        }
        
        if mime_type not in allowed_mime_types:
            return False, f"MIME type not allowed: {mime_type}"
        
        return True, "File is valid"
        
    except Exception as e:
        logger.error(f"File validation error: {str(e)}")
        return False, f"Validation error: {str(e)}"

def safe_join(directory: str, filename: str) -> str:
    """
    Safely join directory and filename, preventing directory traversal
    
    Args:
        directory: Base directory
        filename: Filename to join
    
    Returns:
        Safe file path
    """
    # Sanitize the filename
    filename = sanitize_filename(filename)
    
    # Join and resolve the path
    full_path = os.path.join(directory, filename)
    full_path = os.path.abspath(full_path)
    
    # Ensure the result is within the intended directory
    directory = os.path.abspath(directory)
    if not full_path.startswith(directory + os.sep):
        raise ValueError("Unsafe path detected")
    
    return full_path

def create_directory_if_not_exists(directory: str) -> bool:
    """
    Create directory if it doesn't exist
    
    Args:
        directory: Directory path to create
    
    Returns:
        True if directory exists or was created successfully
    """
    try:
        os.makedirs(directory, exist_ok=True)
        return True
    except Exception as e:
        logger.error(f"Failed to create directory {directory}: {str(e)}")
        return False

def cleanup_old_files(directory: str, max_age_days: int = 30, pattern: str = "*") -> int:
    """
    Clean up old files in a directory
    
    Args:
        directory: Directory to clean up
        max_age_days: Maximum age of files to keep (in days)
        pattern: File pattern to match (glob pattern)
    
    Returns:
        Number of files deleted
    """
    try:
        import glob
        
        if not os.path.exists(directory):
            return 0
        
        cutoff_time = datetime.now() - timedelta(days=max_age_days)
        deleted_count = 0
        
        search_pattern = os.path.join(directory, pattern)
        for file_path in glob.glob(search_pattern):
            try:
                if os.path.isfile(file_path):
                    file_time = datetime.fromtimestamp(os.path.getmtime(file_path))
                    if file_time < cutoff_time:
                        os.remove(file_path)
                        deleted_count += 1
                        logger.info(f"Deleted old file: {file_path}")
            except Exception as e:
                logger.error(f"Failed to delete file {file_path}: {str(e)}")
        
        return deleted_count
        
    except Exception as e:
        logger.error(f"Cleanup failed: {str(e)}")
        return 0

def parse_confidence_score(score: Any) -> float:
    """
    Parse and validate confidence score
    
    Args:
        score: Raw score value
    
    Returns:
        Normalized confidence score between 0.0 and 1.0
    """
    try:
        if score is None:
            return 0.0
        
        # Convert to float
        score = float(score)
        
        # If score is > 1, assume it's a percentage
        if score > 1.0:
            score = score / 100.0
        
        # Clamp between 0 and 1
        return max(0.0, min(1.0, score))
        
    except (ValueError, TypeError):
        return 0.0

def extract_text_preview(text: str, max_length: int = 200) -> str:
    """
    Extract a preview of text content
    
    Args:
        text: Full text content
        max_length: Maximum length of preview
    
    Returns:
        Text preview with ellipsis if truncated
    """
    if not text:
        return ""
    
    # Clean up whitespace
    text = re.sub(r'\s+', ' ', text.strip())
    
    if len(text) <= max_length:
        return text
    
    # Find a good break point (end of sentence or word)
    preview = text[:max_length]
    
    # Try to break at sentence end
    sentence_end = preview.rfind('. ')
    if sentence_end > max_length * 0.6:  # At least 60% of desired length
        return preview[:sentence_end + 1]
    
    # Try to break at word boundary
    word_end = preview.rfind(' ')
    if word_end > max_length * 0.8:  # At least 80% of desired length
        return preview[:word_end] + '...'
    
    # Hard truncate with ellipsis
    return preview + '...'

def calculate_processing_time(start_time: datetime, end_time: Optional[datetime] = None) -> float:
    """
    Calculate processing time in seconds
    
    Args:
        start_time: Processing start time
        end_time: Processing end time (default: now)
    
    Returns:
        Processing time in seconds
    """
    if end_time is None:
        end_time = datetime.utcnow()
    
    delta = end_time - start_time
    return delta.total_seconds()

def is_url_safe(url: str, allowed_hosts: Optional[List[str]] = None) -> bool:
    """
    Check if a URL is safe for redirects
    
    Args:
        url: URL to check
        allowed_hosts: List of allowed hosts (default: same host only)
    
    Returns:
        True if URL is safe
    """
    try:
        parsed = urlparse(url)
        
        # Allow relative URLs
        if not parsed.netloc:
            return True
        
        # Check against allowed hosts
        if allowed_hosts:
            return parsed.netloc in allowed_hosts
        
        # By default, only allow same host
        return False
        
    except Exception:
        return False

def generate_audit_signature(data: Dict[str, Any]) -> str:
    """
    Generate audit signature for data integrity
    
    Args:
        data: Data to sign
    
    Returns:
        Hex digest signature
    """
    try:
        import json
        
        # Sort keys for consistent hashing
        json_str = json.dumps(data, sort_keys=True, separators=(',', ':'))
        
        # Add timestamp for uniqueness
        json_str += str(datetime.utcnow().isoformat())
        
        # Generate hash
        return hashlib.sha256(json_str.encode('utf-8')).hexdigest()
        
    except Exception as e:
        logger.error(f"Failed to generate audit signature: {str(e)}")
        return hashlib.sha256(str(datetime.utcnow()).encode()).hexdigest()

def mask_sensitive_data(data: str, mask_char: str = '*', show_chars: int = 4) -> str:
    """
    Mask sensitive data for logging/display
    
    Args:
        data: Data to mask
        mask_char: Character to use for masking
        show_chars: Number of characters to show at the end
    
    Returns:
        Masked data string
    """
    if not data or len(data) <= show_chars:
        return mask_char * len(data) if data else ''
    
    mask_length = len(data) - show_chars
    return mask_char * mask_length + data[-show_chars:]

def validate_json(json_str: str) -> Tuple[bool, Optional[Dict[str, Any]], Optional[str]]:
    """
    Validate JSON string and parse it
    
    Args:
        json_str: JSON string to validate
    
    Returns:
        Tuple of (is_valid, parsed_data, error_message)
    """
    try:
        import json
        parsed = json.loads(json_str)
        return True, parsed, None
    except json.JSONDecodeError as e:
        return False, None, str(e)
    except Exception as e:
        return False, None, f"Unexpected error: {str(e)}"

def get_system_info() -> Dict[str, Any]:
    """
    Get system information for diagnostics
    
    Returns:
        Dictionary with system information
    """
    import platform
    import sys
    
    return {
        'platform': platform.platform(),
        'python_version': sys.version,
        'python_executable': sys.executable,
        'current_working_directory': os.getcwd(),
        'environment': dict(os.environ),
        'timestamp': datetime.utcnow().isoformat()
    }
