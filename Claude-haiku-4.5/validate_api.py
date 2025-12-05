#!/usr/bin/env python3
"""
Validation script to test v2 API endpoints
Tests:
1. Health endpoint
2. Happy path forecast
3. Partial data forecast
4. Metrics endpoint
"""
import sys
import os
import time
from threading import Thread
import requests
from flask import Flask

# Setup path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src', 'v2'))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from api_v2 import app

def run_flask():
    """Run Flask app in background"""
    app.run(port=5001, debug=False, use_reloader=False)

def test_api():
    """Test API endpoints"""
    time.sleep(2)  # Wait for Flask to start
    
    BASE_URL = "http://localhost:5001"
    print("\n" + "="*70)
    print("VALIDATING V2 API ENDPOINTS")
    print("="*70)
    
    # Test 1: Health
    print("\n[1] Testing /api/v2/health")
    try:
        resp = requests.get(f"{BASE_URL}/api/v2/health", timeout=5)
        print(f"    Status: {resp.status_code}")
        print(f"    Response: {resp.json()}")
        assert resp.status_code == 200, "Health check failed"
        print("    ✓ PASSED")
    except Exception as e:
        print(f"    ✗ FAILED: {e}")
        return False
    
    # Test 2: Happy path
    print("\n[2] Testing /api/v2/weather/NewYork (happy path)")
    try:
        resp = requests.get(f"{BASE_URL}/api/v2/weather/NewYork?days=3", timeout=5)
        print(f"    Status: {resp.status_code}")
        data = resp.json()
        print(f"    Response status: {data.get('status')}")
        print(f"    City: {data.get('city')}")
        print(f"    Forecast days: {len(data.get('forecast', []))}")
        assert resp.status_code == 200, f"Expected 200, got {resp.status_code}"
        print("    ✓ PASSED")
    except Exception as e:
        print(f"    ✗ FAILED: {e}")
        return False
    
    # Test 3: Partial data (Springfield with null temps)
    print("\n[3] Testing /api/v2/weather/Springfield (partial data)")
    try:
        resp = requests.get(f"{BASE_URL}/api/v2/weather/Springfield?days=3", timeout=5)
        print(f"    Status: {resp.status_code}")
        data = resp.json()
        print(f"    Response status: {data.get('status')}")
        print(f"    Null values: {data.get('data_quality', {}).get('null_values')}")
        print(f"    Warnings: {len(data.get('data_quality', {}).get('warnings', []))}")
        assert resp.status_code == 206, f"Expected 206 (Partial), got {resp.status_code}"
        print("    ✓ PASSED")
    except Exception as e:
        print(f"    ✗ FAILED: {e}")
        return False
    
    # Test 4: Metrics endpoint
    print("\n[4] Testing /api/v2/metrics")
    try:
        resp = requests.get(f"{BASE_URL}/api/v2/metrics", timeout=5)
        print(f"    Status: {resp.status_code}")
        data = resp.json()
        print(f"    Cache hits: {data.get('cache', {}).get('hits', 0)}")
        print(f"    Cache misses: {data.get('cache', {}).get('misses', 0)}")
        print(f"    Circuit state: {data.get('circuit_breaker', {}).get('state')}")
        assert resp.status_code == 200, f"Expected 200, got {resp.status_code}"
        print("    ✓ PASSED")
    except Exception as e:
        print(f"    ✗ FAILED: {e}")
        return False
    
    print("\n" + "="*70)
    print("ALL API TESTS PASSED ✓")
    print("="*70)
    return True

if __name__ == '__main__':
    # Start Flask in background thread
    flask_thread = Thread(target=run_flask, daemon=True)
    flask_thread.start()
    
    # Run tests
    success = test_api()
    
    # Exit
    sys.exit(0 if success else 1)
