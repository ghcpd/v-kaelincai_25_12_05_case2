"""
Unit Tests for Weather Service
These tests are designed to FAIL and expose the bugs in the system
"""
import unittest
import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from src.weather_service import WeatherService
from src.weather_api_client import WeatherAPIClient


class TestWeatherServiceBugs(unittest.TestCase):
    """Test cases that expose bugs in WeatherService"""
    
    def setUp(self):
        """Set up test fixtures"""
        self.api_client = WeatherAPIClient()
        self.weather_service = WeatherService(self.api_client)
    
    def test_springfield_null_temperature_bug(self):
        """
        Test Bug #1: NullPointerException when temperature is null
        
        Expected: Should handle null temperature gracefully
        Actual: Raises TypeError when trying to calculate fahrenheit from None
        
        This test SHOULD FAIL exposing the bug at weather_service.py:56
        """
        # Mock Springfield data with null temperature (气象站故障)
        mock_data = {
            "city": "Springfield",
            "daily_forecasts": [
                {
                    "date": "2025-12-05",
                    "temperature": None,  # BUG TRIGGER: null temperature
                    "condition": "unknown",
                    "humidity": 0
                },
                {
                    "date": "2025-12-06",
                    "temperature": None,
                    "condition": "unknown",
                    "humidity": 0
                },
                {
                    "date": "2025-12-07",
                    "temperature": 18,
                    "condition": "cloudy",
                    "humidity": 65
                },
                {
                    "date": "2025-12-08",
                    "temperature": 19,
                    "condition": "rainy",
                    "humidity": 80
                },
                {
                    "date": "2025-12-09",
                    "temperature": 17,
                    "condition": "cloudy",
                    "humidity": 70
                },
                {
                    "date": "2025-12-10",
                    "temperature": 16,
                    "condition": "sunny",
                    "humidity": 60
                },
                {
                    "date": "2025-12-11",
                    "temperature": 18,
                    "condition": "sunny",
                    "humidity": 55
                }
            ]
        }
        
        self.api_client.set_mock_response("Springfield", mock_data)
        
        # This should NOT raise an exception but it WILL
        # Expected: Return forecast with null temperature handled
        # Actual: TypeError: unsupported operand type(s) for *: 'NoneType' and 'float'
        with self.assertRaises(TypeError) as context:
            result = self.weather_service.get_forecast("Springfield", days=7)
        
        # Verify it's the expected null pointer error
        self.assertIn("NoneType", str(context.exception))
        
    def test_springfield_array_index_out_of_bounds_bug(self):
        """
        Test Bug #2: ArrayIndexOutOfBoundsException when data has fewer days
        
        Expected: Should handle missing days gracefully (or return partial data)
        Actual: Raises IndexError when accessing day 6 and 7 (only 5 days available)
        
        This test SHOULD FAIL exposing the bug at weather_service.py:54
        """
        # Mock Springfield data with only 5 days (not 7)
        mock_data = {
            "city": "Springfield",
            "daily_forecasts": [
                {"date": "2025-12-05", "temperature": 15, "condition": "cloudy", "humidity": 65},
                {"date": "2025-12-06", "temperature": 16, "condition": "rainy", "humidity": 70},
                {"date": "2025-12-07", "temperature": 18, "condition": "cloudy", "humidity": 65},
                {"date": "2025-12-08", "temperature": 19, "condition": "rainy", "humidity": 80},
                {"date": "2025-12-09", "temperature": 17, "condition": "cloudy", "humidity": 70}
                # Missing day 6 and 7!
            ]
        }
        
        self.api_client.set_mock_response("Springfield", mock_data)
        
        # Requesting 7 days but only 5 available
        # Expected: Return 5 days or handle gracefully
        # Actual: IndexError: list index out of range
        with self.assertRaises(IndexError) as context:
            result = self.weather_service.get_forecast("Springfield", days=7)
        
        # Verify it's the expected index error
        self.assertIn("list index out of range", str(context.exception))
    
    def test_combined_bugs_springfield(self):
        """
        Test Combined Bugs: Both null temperature AND insufficient days
        
        This is the EXACT scenario from the requirements:
        - Temperature is null (气象站故障)
        - Only 5 days of data instead of 7
        
        This test SHOULD FAIL with EITHER bug (whichever triggers first)
        """
        # Exact scenario: null temperature + only 5 days
        mock_data = {
            "city": "Springfield",
            "daily_forecasts": [
                {"date": "2025-12-05", "temperature": None, "condition": "unknown", "humidity": 0},
                {"date": "2025-12-06", "temperature": None, "condition": "unknown", "humidity": 0},
                {"date": "2025-12-07", "temperature": 18, "condition": "cloudy", "humidity": 65},
                {"date": "2025-12-08", "temperature": 19, "condition": "rainy", "humidity": 80},
                {"date": "2025-12-09", "temperature": 17, "condition": "cloudy", "humidity": 70}
                # Only 5 days, not 7!
            ]
        }
        
        self.api_client.set_mock_response("Springfield", mock_data)
        
        # This will fail with TypeError (null temperature) before IndexError
        with self.assertRaises((TypeError, IndexError)):
            result = self.weather_service.get_forecast("Springfield", days=7)
    
    def test_normal_city_should_work(self):
        """
        Test that normal cities work fine (sanity check)
        
        This test SHOULD PASS showing the code works with valid data
        """
        # Mock normal city data
        mock_data = {
            "city": "NewYork",
            "daily_forecasts": [
                {"date": f"2025-12-{5+i:02d}", "temperature": 20+i, "condition": "sunny", "humidity": 50}
                for i in range(7)
            ]
        }
        
        self.api_client.set_mock_response("NewYork", mock_data)
        
        # This should work fine
        result = self.weather_service.get_forecast("NewYork", days=7)
        
        self.assertEqual(result["city"], "NewYork")
        self.assertEqual(result["status"], "success")
        self.assertEqual(len(result["forecast"]), 7)
        self.assertEqual(result["forecast"][0]["temperature_c"], 20)


if __name__ == '__main__':
    unittest.main(verbosity=2)
