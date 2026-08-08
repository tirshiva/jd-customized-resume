"""Password hashing and verification utilities."""

import hashlib
import secrets
from typing import Tuple


def hash_password(password: str) -> str:
    """Hash a password using PBKDF2.
    
    Args:
        password: Plain text password
        
    Returns:
        Hashed password with salt (format: algorithm$salt$hash)
    """
    salt = secrets.token_hex(32)
    pwd_hash = hashlib.pbkdf2_hmac(
        'sha256',
        password.encode('utf-8'),
        salt.encode('utf-8'),
        100000,
    )
    return f"pbkdf2_sha256$100000${salt}${pwd_hash.hex()}"


def verify_password(password: str, hashed: str) -> bool:
    """Verify a plain text password against a hash.
    
    Args:
        password: Plain text password to verify
        hashed: Hashed password from database
        
    Returns:
        True if password matches, False otherwise
    """
    try:
        algorithm, iterations, salt, pwd_hash = hashed.split('$', 3)
        
        if algorithm != 'pbkdf2_sha256':
            return False
        
        computed_hash = hashlib.pbkdf2_hmac(
            'sha256',
            password.encode('utf-8'),
            salt.encode('utf-8'),
            int(iterations),
        )
        
        return computed_hash.hex() == pwd_hash
    except (ValueError, AttributeError):
        return False
