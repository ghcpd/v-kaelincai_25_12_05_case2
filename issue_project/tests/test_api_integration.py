"""
Integration Tests for Weather API
Tests the full API endpoint with Flask test client
"""
import unittest
import sys
import os
import json

# Add parent directory to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from src.api import app, api_client


class TestWeatherAPIIntegration(unittest.TestCase):
    """Integration tests for Weather API endpoints"""
    
    def setUp(self):
        """Set up test fixtures"""
        self.app = app
        self.app.config['TESTING'] = True
        self.client = self.app.test_client()
        
        # Load mock data from file
        mock_data_path = os.path.join(
            os.path.dirname(__file__), 
            '..', 
            'data', 
            'mock_weather_data.json'
        )
        with open(mock_data_path, 'r', encoding='utf-8') as f:
            self.mock_data = json.load(f)
    
    def test_api_springfield_returns_500_error(self):
        """
        Test that Springfield API call returns 500 error
        
        Expected: Should return 200 with valid data
        Actual: Returns 500 Internal Server Error due to bugs
        
        This test SHOULD FAIL
        """
        # Set mock data for Springfield (has null temperature and only 5 days)
        api_client.set_mock_response("Springfield", self.mock_data["Springfield"])
        
        # Make API request
        response = self.client.get('/weather/Springfield?days=7')
        
        # This assertion will FAIL - we get 500 instead of 200
        self.assertEqual(response.status_code, 200, 
                        f"Expected 200 but got {response.status_code}. "
                        f"Response: {response.get_json()}")
        
        data = response.get_json()
        self.assertEqual(data["status"], "success")
    
    def test_api_springfield_error_messages(self):
        """
        Test that Springfield returns proper error messages
        
        This test verifies the 500 error contains expected error info
        This test SHOULD PASS (confirms the bug exists)
        """
        # Set mock data for Springfield
        api_client.set_mock_response("Springfield", self.mock_data["Springfield"])
        
        # Make API request
        response = self.client.get('/weather/Springfield?days=7')
        
        # Should be 500 error
        self.assertEqual(response.status_code, 500)
        
        data = response.get_json()
        self.assertEqual(data["status"], "error")
        self.assertIn("error", data)
        
        # Check error message mentions the bugs
        error_msg = data["message"]
        # Should mention either NullPointerException or ArrayIndexOutOfBounds
        self.assertTrue(
            "NoneType" in error_msg or "list index" in error_msg,
            f"Error message should mention null or index error: {error_msg}"
        )
    
    def test_api_newyork_works_fine(self):
        """
        Test that NewYork API call works correctly (sanity check)
        
        This test SHOULD PASS showing normal cities work
        """
        # Set mock data for NewYork (has valid data for 7 days)
        api_client.set_mock_response("NewYork", self.mock_data["NewYork"])
        
        # Make API request
        response = self.client.get('/weather/NewYork?days=7')
        
        self.assertEqual(response.status_code, 200)
        
        data = response.get_json()
        self.assertEqual(data["status"], "success")
        self.assertEqual(data["city"], "NewYork")
        self.assertEqual(len(data["forecast"]), 7)
    
    def test_health_check_endpoint(self):
        """Test health check endpoint works"""
        response = self.client.get('/health')
        
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data["status"], "healthy")


if __name__ == '__main__':
    unittest.main(verbosity=2)
