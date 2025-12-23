#!/usr/bin/env python3
"""
Test script for Notion webhook functionality

This script helps test the webhook endpoints and verify the setup.
"""
import os
import sys
import json
import hmac
import hashlib
import requests
from pathlib import Path

# Add project root to Python path
project_root = Path(__file__).parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

# Load environment variables
from dotenv import load_dotenv
load_dotenv()

def test_webhook_status(base_url: str, auth_token: str = None):
    """Test the webhook status endpoint"""
    print("Testing webhook status...")
    
    url = f"{base_url}/webhook/notion/status"
    headers = {}
    
    if auth_token:
        headers["Authorization"] = f"Bearer {auth_token}"
    
    try:
        response = requests.get(url, headers=headers, timeout=10)
        print(f"Status Code: {response.status_code}")
        
        if response.status_code == 200:
            data = response.json()
            print("OK Webhook Status:")
            for key, value in data.items():
                if isinstance(value, bool):
                    status = "OK" if value else "ERROR"
                    print(f"  {status} {key}: {value}")
                elif isinstance(value, dict):
                    print(f"  {key}:")
                    for k, v in value.items():
                        print(f"    - {k}: {v}")
                elif isinstance(value, list):
                    print(f"  {key}: {', '.join(value)}")
                else:
                    print(f"  {key}: {value}")
        else:
            print(f"ERROR: {response.text}")
            
    except requests.exceptions.RequestException as e:
        print(f"ERROR Request failed: {e}")

def test_webhook_verification(base_url: str):
    """Test the webhook verification endpoint"""
    print("\nTesting webhook verification...")
    
    url = f"{base_url}/webhook/notion/verify"
    
    # Test GET request
    try:
        response = requests.get(f"{url}?verification_token=test123", timeout=10)
        print(f"GET Status Code: {response.status_code}")
        if response.status_code == 200:
            print("OK GET verification works")
        else:
            print(f"ERROR GET verification failed: {response.text}")
    except requests.exceptions.RequestException as e:
        print(f"ERROR GET request failed: {e}")
    
    # Test POST request
    try:
        data = {"verification_token": "test456"}
        response = requests.post(url, json=data, timeout=10)
        print(f"POST Status Code: {response.status_code}")
        if response.status_code == 200:
            print("OK POST verification works")
        else:
            print(f"ERROR POST verification failed: {response.text}")
    except requests.exceptions.RequestException as e:
        print(f"ERROR POST request failed: {e}")

def test_webhook_event(base_url: str, webhook_secret: str = None):
    """Test the webhook event processing"""
    print("\nTesting webhook event processing...")
    
    url = f"{base_url}/webhook/notion"
    
    # Sample webhook payload with correct event types
    payload = {
        "type": "page.content_updated",
        "object": "page",
        "id": "test-page-123",
        "created_time": "2024-01-01T00:00:00.000Z",
        "last_edited_time": "2024-01-01T00:00:00.000Z"
    }
    
    payload_bytes = json.dumps(payload).encode('utf-8')
    headers = {"Content-Type": "application/json"}
    
    # Add signature if secret is provided
    if webhook_secret:
        signature = hmac.new(
            webhook_secret.encode('utf-8'),
            payload_bytes,
            hashlib.sha256
        ).hexdigest()
        headers["X-Notion-Signature"] = signature
        print(f"Using signature: {signature[:16]}...")
    else:
        print("WARNING: No webhook secret provided - signature verification will be skipped")
    
    try:
        response = requests.post(url, data=payload_bytes, headers=headers, timeout=30)
        print(f"Status Code: {response.status_code}")
        
        if response.status_code == 200:
            data = response.json()
            print("OK Webhook event processed successfully:")
            print(f"  Status: {data.get('status', 'unknown')}")
            print(f"  Message: {data.get('message', 'no message')}")
        else:
            print(f"ERROR Webhook processing failed: {response.text}")
            
    except requests.exceptions.RequestException as e:
        print(f"ERROR Request failed: {e}")

def main():
    """Main test function"""
    print("Notion Webhook Test Script")
    print("=" * 50)
    
    # Get configuration
    base_url = os.getenv("WEBHOOK_BASE_URL", "http://localhost:5000")
    auth_token = os.getenv("AUTH_TOKEN")
    webhook_secret = os.getenv("NOTION_WEBHOOK_SECRET")
    
    print(f"Base URL: {base_url}")
    print(f"Auth Token: {'OK Set' if auth_token else 'ERROR Not set'}")
    print(f"Webhook Secret: {'OK Set' if webhook_secret else 'ERROR Not set'}")
    print()
    
    # Run tests
    test_webhook_status(base_url, auth_token)
    test_webhook_verification(base_url)
    test_webhook_event(base_url, webhook_secret)
    
    print("\n" + "=" * 50)
    print("Test completed!")
    
    if not webhook_secret:
        print("\nTo test with signature verification:")
        print("   export NOTION_WEBHOOK_SECRET='your_secret_here'")
        print("   python tests/test_notion_webhook.py")

if __name__ == "__main__":
    main()
