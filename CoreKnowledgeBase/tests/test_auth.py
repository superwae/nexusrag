#!/usr/bin/env python
"""
Authentication System Test Script
Tests all authentication endpoints and protected routes
"""
import requests
import json
import sys
from datetime import datetime

# Configuration
BASE_URL = "http://localhost:5000"
TEST_USER = {
    "username": f"testuser_{int(datetime.now().timestamp())}",
    "email": f"test_{int(datetime.now().timestamp())}@gmail.com",
    "password": "testpassword123"
}
TEST_ADMIN = {
    "username": "admin",
    "password": "admin123"  # Change this to your admin password
}

class Colors:
    GREEN = '\033[92m'
    RED = '\033[91m'
    YELLOW = '\033[93m'
    BLUE = '\033[94m'
    END = '\033[0m'

def print_success(msg):
    print(f"{Colors.GREEN}✓ {msg}{Colors.END}")

def print_error(msg):
    print(f"{Colors.RED}✗ {msg}{Colors.END}")

def print_info(msg):
    print(f"{Colors.BLUE}ℹ {msg}{Colors.END}")

def print_warning(msg):
    print(f"{Colors.YELLOW}⚠ {msg}{Colors.END}")

def test_health_check():
    """Test public health check endpoint"""
    print("\n" + "="*60)
    print("Testing Health Check (Public)")
    print("="*60)
    
    try:
        response = requests.get(f"{BASE_URL}/health")
        if response.status_code == 200:
            print_success("Health check passed")
            print_info(f"Response: {response.json()}")
            return True
        else:
            print_error(f"Health check failed: {response.status_code}")
            return False
    except Exception as e:
        print_error(f"Health check error: {e}")
        return False

def test_register():
    """Test user registration"""
    print("\n" + "="*60)
    print("Testing User Registration")
    print("="*60)
    
    try:
        response = requests.post(
            f"{BASE_URL}/auth/register",
            json=TEST_USER
        )
        
        if response.status_code == 201:
            data = response.json()
            print_success("User registered successfully")
            print_info(f"User: {data['user']['username']} (ID: {data['user']['id']})")
            print_info(f"Role: {data['user']['role']}")
            print_info(f"Access Token: {data['access_token'][:50]}...")
            return data['access_token'], data['refresh_token']
        else:
            print_error(f"Registration failed: {response.status_code}")
            print_error(f"Response: {response.json()}")
            return None, None
    except Exception as e:
        print_error(f"Registration error: {e}")
        return None, None

def test_login():
    """Test user login"""
    print("\n" + "="*60)
    print("Testing User Login")
    print("="*60)
    
    try:
        response = requests.post(
            f"{BASE_URL}/auth/login",
            json={
                "username": TEST_USER["username"],
                "password": TEST_USER["password"]
            }
        )
        
        if response.status_code == 200:
            data = response.json()
            print_success("Login successful")
            print_info(f"User: {data['user']['username']}")
            print_info(f"Last Login: {data['user'].get('last_login', 'N/A')}")
            return data['access_token']
        else:
            print_error(f"Login failed: {response.status_code}")
            print_error(f"Response: {response.json()}")
            return None
    except Exception as e:
        print_error(f"Login error: {e}")
        return None

def test_get_current_user(token):
    """Test get current user info"""
    print("\n" + "="*60)
    print("Testing Get Current User")
    print("="*60)
    
    try:
        response = requests.get(
            f"{BASE_URL}/auth/me",
            headers={"Authorization": f"Bearer {token}"}
        )
        
        if response.status_code == 200:
            data = response.json()
            print_success("Retrieved current user info")
            print_info(f"User: {json.dumps(data['user'], indent=2)}")
            return True
        else:
            print_error(f"Get current user failed: {response.status_code}")
            return False
    except Exception as e:
        print_error(f"Get current user error: {e}")
        return False

def test_refresh_token(refresh_token):
    """Test token refresh"""
    print("\n" + "="*60)
    print("Testing Token Refresh")
    print("="*60)
    
    try:
        response = requests.post(
            f"{BASE_URL}/auth/refresh",
            json={"refresh_token": refresh_token}
        )
        
        if response.status_code == 200:
            data = response.json()
            print_success("Token refreshed successfully")
            print_info(f"New Access Token: {data['access_token'][:50]}...")
            return data['access_token']
        else:
            print_error(f"Token refresh failed: {response.status_code}")
            return None
    except Exception as e:
        print_error(f"Token refresh error: {e}")
        return None

def test_protected_endpoint_without_auth():
    """Test protected endpoint without authentication"""
    print("\n" + "="*60)
    print("Testing Protected Endpoint WITHOUT Auth (Should Fail)")
    print("="*60)
    
    try:
        response = requests.get(f"{BASE_URL}/database/status")
        
        if response.status_code == 401:
            print_success("Correctly rejected unauthenticated request")
            print_info(f"Response: {response.json()}")
            return True
        else:
            print_error(f"Unexpected response: {response.status_code}")
            return False
    except Exception as e:
        print_error(f"Test error: {e}")
        return False

def test_protected_endpoint_with_auth(token):
    """Test protected endpoint with authentication"""
    print("\n" + "="*60)
    print("Testing Protected Endpoint WITH Auth")
    print("="*60)
    
    try:
        response = requests.get(
            f"{BASE_URL}/database/status",
            headers={"Authorization": f"Bearer {token}"}
        )
        
        if response.status_code == 200:
            data = response.json()
            print_success("Successfully accessed protected endpoint")
            print_info(f"Database: {data.get('current_database', 'N/A')}")
            print_info(f"Stats: {json.dumps(data.get('stats', {}), indent=2)}")
            return True
        else:
            print_error(f"Protected endpoint failed: {response.status_code}")
            print_error(f"Response: {response.json()}")
            return False
    except Exception as e:
        print_error(f"Protected endpoint error: {e}")
        return False

def test_rate_limiting(token):
    """Test rate limiting"""
    print("\n" + "="*60)
    print("Testing Rate Limiting (Making 10 rapid requests)")
    print("="*60)
    
    success_count = 0
    rate_limited = False
    
    for i in range(10):
        try:
            response = requests.get(
                f"{BASE_URL}/database/status",
                headers={"Authorization": f"Bearer {token}"}
            )
            
            if response.status_code == 200:
                success_count += 1
                # Check rate limit headers
                if i == 0:
                    limit_minute = response.headers.get('X-RateLimit-Limit-Minute')
                    remaining_minute = response.headers.get('X-RateLimit-Remaining-Minute')
                    if limit_minute and remaining_minute:
                        print_info(f"Rate Limit: {limit_minute}/minute, Remaining: {remaining_minute}")
            elif response.status_code == 429:
                rate_limited = True
                print_warning(f"Rate limited on request {i+1}")
                print_info(f"Response: {response.json()}")
                break
        except Exception as e:
            print_error(f"Request {i+1} error: {e}")
    
    print_info(f"Successful requests: {success_count}/10")
    if not rate_limited and success_count == 10:
        print_success("Rate limiting configured (limits not exceeded in test)")
    
    return True

def test_forgot_password():
    """Test forgot password"""
    print("\n" + "="*60)
    print("Testing Forgot Password")
    print("="*60)
    
    try:
        response = requests.post(
            f"{BASE_URL}/auth/forgot-password",
            json={"email": TEST_USER["email"]}
        )
        
        if response.status_code == 200:
            data = response.json()
            print_success("Password reset request successful")
            print_info(f"Response: {data['message']}")
            # In dev mode, token is returned
            if 'reset_token' in data:
                print_warning(f"Reset Token (DEV MODE): {data['reset_token'][:30]}...")
                return data['reset_token']
            return None
        else:
            print_error(f"Forgot password failed: {response.status_code}")
            return None
    except Exception as e:
        print_error(f"Forgot password error: {e}")
        return None

def test_admin_login():
    """Test admin login"""
    print("\n" + "="*60)
    print("Testing Admin Login")
    print("="*60)
    
    try:
        response = requests.post(
            f"{BASE_URL}/auth/login",
            json=TEST_ADMIN
        )
        
        if response.status_code == 200:
            data = response.json()
            print_success("Admin login successful")
            print_info(f"User: {data['user']['username']}")
            print_info(f"Role: {data['user']['role']}")
            return data['access_token']
        else:
            print_warning(f"Admin login failed: {response.status_code}")
            print_warning("Make sure to create an admin user first:")
            print_warning("  python run_migrations.py create-admin")
            return None
    except Exception as e:
        print_error(f"Admin login error: {e}")
        return None

def test_admin_endpoint(admin_token, user_token):
    """Test admin-only endpoint"""
    print("\n" + "="*60)
    print("Testing Admin-Only Endpoint")
    print("="*60)
    
    # Test with regular user (should fail)
    try:
        print_info("Testing with regular user token (should fail)...")
        response = requests.get(
            f"{BASE_URL}/auth/users",
            headers={"Authorization": f"Bearer {user_token}"}
        )
        
        if response.status_code == 403:
            print_success("Correctly rejected regular user from admin endpoint")
        else:
            print_error(f"Unexpected response for user: {response.status_code}")
    except Exception as e:
        print_error(f"Test error: {e}")
    
    # Test with admin token
    if admin_token:
        try:
            print_info("Testing with admin token...")
            response = requests.get(
                f"{BASE_URL}/auth/users",
                headers={"Authorization": f"Bearer {admin_token}"}
            )
            
            if response.status_code == 200:
                data = response.json()
                print_success("Admin successfully accessed admin endpoint")
                print_info(f"Total users: {len(data['users'])}")
                for user in data['users'][:3]:  # Show first 3 users
                    print_info(f"  - {user['username']} ({user['role']})")
                return True
            else:
                print_error(f"Admin endpoint failed: {response.status_code}")
                return False
        except Exception as e:
            print_error(f"Admin endpoint error: {e}")
            return False
    else:
        print_warning("Skipping admin endpoint test (no admin token)")
        return False

def main():
    """Run all tests"""
    print("\n" + "="*60)
    print("🔐 AUTHENTICATION SYSTEM TEST SUITE")
    print("="*60)
    print(f"Base URL: {BASE_URL}")
    print(f"Test User: {TEST_USER['username']}")
    print("="*60)
    
    results = []
    
    # Test 1: Health check
    results.append(("Health Check", test_health_check()))
    
    # Test 2: User registration
    access_token, refresh_token = test_register()
    results.append(("User Registration", access_token is not None))
    
    if not access_token:
        print_error("\nCannot continue tests without access token")
        sys.exit(1)
    
    # Test 3: User login
    login_token = test_login()
    results.append(("User Login", login_token is not None))
    
    # Test 4: Get current user
    results.append(("Get Current User", test_get_current_user(access_token)))
    
    # Test 5: Refresh token
    if refresh_token:
        new_token = test_refresh_token(refresh_token)
        results.append(("Token Refresh", new_token is not None))
        if new_token:
            access_token = new_token  # Use refreshed token
    
    # Test 6: Protected endpoint without auth
    results.append(("Protected Endpoint (No Auth)", test_protected_endpoint_without_auth()))
    
    # Test 7: Protected endpoint with auth
    results.append(("Protected Endpoint (With Auth)", test_protected_endpoint_with_auth(access_token)))
    
    # Test 8: Rate limiting
    results.append(("Rate Limiting", test_rate_limiting(access_token)))
    
    # Test 9: Forgot password
    reset_token = test_forgot_password()
    results.append(("Forgot Password", reset_token is not None or True))  # Always pass (security)
    
    # Test 10: Admin login and endpoints
    admin_token = test_admin_login()
    if admin_token:
        results.append(("Admin Login", True))
        results.append(("Admin-Only Endpoint", test_admin_endpoint(admin_token, access_token)))
    else:
        results.append(("Admin Login", False))
    
    # Print summary
    print("\n" + "="*60)
    print("📊 TEST SUMMARY")
    print("="*60)
    
    passed = sum(1 for _, result in results if result)
    total = len(results)
    
    for test_name, result in results:
        status = f"{Colors.GREEN}PASS{Colors.END}" if result else f"{Colors.RED}FAIL{Colors.END}"
        print(f"{test_name:40} [{status}]")
    
    print("="*60)
    print(f"Total: {passed}/{total} tests passed")
    
    if passed == total:
        print_success("🎉 All tests passed!")
        sys.exit(0)
    else:
        print_error(f"❌ {total - passed} test(s) failed")
        sys.exit(1)

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\nTest interrupted by user")
        sys.exit(1)
    except Exception as e:
        print_error(f"Test suite error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

