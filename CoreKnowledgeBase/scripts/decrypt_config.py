#!/usr/bin/env python3
"""
Utility script to decrypt configuration values from the admin config API.
This script helps admins decrypt sensitive configuration values for debugging.
"""

import base64
import hashlib
import sys
import os
from cryptography.fernet import Fernet

def decrypt_value(encrypted_value, secret_key=None):
    """
    Decrypt a value that was encrypted by the admin config API.
    
    Args:
        encrypted_value: The encrypted value in format "ENCRYPTED:base64_encrypted_data"
        secret_key: The secret key used for encryption (defaults to ADMIN_CONFIG_SECRET env var)
    
    Returns:
        The decrypted value or None if decryption fails
    """
    if not encrypted_value or not encrypted_value.startswith("ENCRYPTED:"):
        return encrypted_value
    
    try:
        # Remove the "ENCRYPTED:" prefix
        encrypted_data = encrypted_value[10:]
        
        # Get secret key
        if not secret_key:
            secret_key = os.getenv('ADMIN_CONFIG_SECRET', 'default-admin-secret-key')
        
        # Create Fernet key
        key = hashlib.sha256(secret_key.encode()).digest()
        fernet = Fernet(base64.urlsafe_b64encode(key))
        
        # Decode and decrypt
        encrypted_bytes = base64.urlsafe_b64decode(encrypted_data)
        decrypted = fernet.decrypt(encrypted_bytes)
        
        return decrypted.decode('utf-8')
        
    except Exception as e:
        print(f"❌ Decryption failed: {e}")
        return None

def main():
    """Main function to decrypt configuration values"""
    if len(sys.argv) < 2:
        print("Usage: python decrypt_config.py <encrypted_value> [secret_key]")
        print("Example: python decrypt_config.py 'ENCRYPTED:gAAAAABh...'")
        print("Or set ADMIN_CONFIG_SECRET environment variable for the secret key")
        sys.exit(1)
    
    encrypted_value = sys.argv[1]
    secret_key = sys.argv[2] if len(sys.argv) > 2 else None
    
    decrypted = decrypt_value(encrypted_value, secret_key)
    
    if decrypted is not None:
        print(f"✅ Decrypted value: {decrypted}")
    else:
        print("❌ Failed to decrypt value")

if __name__ == "__main__":
    main()
