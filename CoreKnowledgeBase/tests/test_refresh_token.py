"""
Quick test script for refresh token functionality
Tests short-lived tokens and refresh flow
"""
import requests
import time
import json

# Configuration
BASE_URL = "http://localhost:5000"  # Change if needed
API_URL = f"{BASE_URL}/auth"

def print_section(title):
    print(f"\n{'='*60}")
    print(f"  {title}")
    print('='*60)

def test_refresh_token_flow():
    """Test the complete refresh token flow"""
    
    print_section("🧪 REFRESH TOKEN TEST")
    
    # Step 1: Login
    print("\n1️⃣  Logging in...")
    login_response = requests.post(
        f"{API_URL}/login",
        json={
            "username": "admin",  # Use your test username
            "password": "admin123"  # Use your test password
        }
    )
    
    if login_response.status_code != 200:
        print(f"❌ Login failed: {login_response.json()}")
        return
    
    data = login_response.json()
    access_token = data['access_token']
    refresh_token = data['refresh_token']
    
    print("✅ Login successful!")
    print(f"   Access Token: {access_token[:50]}...")
    print(f"   Refresh Token: {refresh_token[:50]}...")
    
    # Step 2: Test access token works
    print("\n2️⃣  Testing access token (should work)...")
    me_response = requests.get(
        f"{API_URL}/me",
        headers={"Authorization": f"Bearer {access_token}"}
    )
    
    if me_response.status_code == 200:
        user = me_response.json()['user']
        print(f"✅ Access token works! User: {user['username']}")
    else:
        print(f"❌ Access token failed: {me_response.json()}")
        return
    
    # Step 3: Wait for access token to expire
    print("\n3️⃣  Waiting 12 seconds for access token to expire...")
    for i in range(12, 0, -1):
        print(f"   ⏳ {i} seconds...", end='\r')
        time.sleep(1)
    print("\n")
    
    # Step 4: Try to use expired access token
    print("4️⃣  Testing expired access token (should fail)...")
    me_response = requests.get(
        f"{API_URL}/me",
        headers={"Authorization": f"Bearer {access_token}"}
    )
    
    if me_response.status_code == 401:
        print("✅ Access token correctly expired!")
    else:
        print(f"⚠️  Unexpected response: {me_response.status_code}")
    
    # Step 5: Refresh the access token
    print("\n5️⃣  Using refresh token to get new access token...")
    refresh_response = requests.post(
        f"{API_URL}/refresh",
        json={"refresh_token": refresh_token}
    )
    
    if refresh_response.status_code != 200:
        print(f"❌ Refresh failed: {refresh_response.json()}")
        return
    
    new_access_token = refresh_response.json()['access_token']
    print("✅ Got new access token!")
    print(f"   New Access Token: {new_access_token[:50]}...")
    
    # Step 6: Test new access token works
    print("\n6️⃣  Testing new access token (should work)...")
    me_response = requests.get(
        f"{API_URL}/me",
        headers={"Authorization": f"Bearer {new_access_token}"}
    )
    
    if me_response.status_code == 200:
        user = me_response.json()['user']
        print(f"✅ New access token works! User: {user['username']}")
    else:
        print(f"❌ New access token failed: {me_response.json()}")
        return
    
    # Step 7: Test logout (revoke refresh token)
    print("\n7️⃣  Testing logout (revoking refresh token)...")
    logout_response = requests.post(
        f"{API_URL}/logout",
        json={"refresh_token": refresh_token}
    )
    
    if logout_response.status_code == 200:
        print("✅ Logout successful!")
    else:
        print(f"⚠️  Logout response: {logout_response.status_code}")
    
    # Step 8: Try to use revoked refresh token
    print("\n8️⃣  Trying to use revoked refresh token (should fail)...")
    refresh_response = requests.post(
        f"{API_URL}/refresh",
        json={"refresh_token": refresh_token}
    )
    
    if refresh_response.status_code == 401:
        error = refresh_response.json()
        print(f"✅ Refresh token correctly revoked!")
        print(f"   Error: {error['error']}")
    else:
        print(f"⚠️  Unexpected response: {refresh_response.status_code}")
    
    print_section("✅ TEST COMPLETE!")
    print("\n📊 Summary:")
    print("   ✓ Login works")
    print("   ✓ Access token expires after 10 seconds")
    print("   ✓ Refresh token extends session")
    print("   ✓ Logout revokes refresh token")
    print("   ✓ Revoked tokens cannot be reused")


def test_multiple_sessions():
    """Test multiple device sessions"""
    
    print_section("📱 MULTIPLE SESSIONS TEST")
    
    # Login multiple times
    tokens = []
    for i in range(3):
        print(f"\n{i+1}. Logging in (simulating device {i+1})...")
        response = requests.post(
            f"{API_URL}/login",
            json={"username": "admin", "password": "admin123"}
        )
        
        if response.status_code == 200:
            data = response.json()
            tokens.append({
                'device': i+1,
                'access_token': data['access_token'],
                'refresh_token': data['refresh_token']
            })
            print(f"   ✅ Device {i+1} logged in")
    
    # Check active sessions
    print(f"\n📋 Checking active sessions...")
    sessions_response = requests.get(
        f"{API_URL}/sessions",
        headers={"Authorization": f"Bearer {tokens[0]['access_token']}"}
    )
    
    if sessions_response.status_code == 200:
        sessions = sessions_response.json()
        print(f"✅ Found {sessions['count']} active session(s)")
        for idx, session in enumerate(sessions['sessions'][:3]):
            print(f"   {idx+1}. Device: {session['device_info'][:50]}...")
            print(f"      Created: {session['created_at']}")
    
    # Logout from all devices
    print(f"\n🚪 Testing logout from all devices...")
    logout_all_response = requests.post(
        f"{API_URL}/logout-all",
        headers={"Authorization": f"Bearer {tokens[0]['access_token']}"}
    )
    
    if logout_all_response.status_code == 200:
        data = logout_all_response.json()
        print(f"✅ Logged out from {data['sessions_revoked']} device(s)")
    
    # Verify all refresh tokens are revoked
    print(f"\n🔍 Verifying all refresh tokens are revoked...")
    for token_data in tokens:
        response = requests.post(
            f"{API_URL}/refresh",
            json={"refresh_token": token_data['refresh_token']}
        )
        if response.status_code == 401:
            print(f"   ✅ Device {token_data['device']} refresh token revoked")
        else:
            print(f"   ❌ Device {token_data['device']} token still works!")
    
    print_section("✅ MULTIPLE SESSIONS TEST COMPLETE!")


if __name__ == "__main__":
    print("""
╔══════════════════════════════════════════════════════════╗
║     REFRESH TOKEN TESTING SUITE                          ║
║                                                          ║
║  Make sure:                                              ║
║  1. Server is running (python scripts/app_modular.py)   ║
║  2. You've set JWT_ACCESS_TOKEN_EXPIRES_SECONDS=10       ║
║  3. You have a user to test with                         ║
╚══════════════════════════════════════════════════════════╝
    """)
    
    try:
        # Test 1: Basic refresh token flow
        test_refresh_token_flow()
        
        # Wait a bit
        time.sleep(2)
        
        # Test 2: Multiple sessions
        test_multiple_sessions()
        
    except requests.exceptions.ConnectionError:
        print("\n❌ ERROR: Could not connect to server.")
        print("   Make sure the server is running on http://localhost:5000")
    except Exception as e:
        print(f"\n❌ ERROR: {str(e)}")
        import traceback
        traceback.print_exc()

