"""
Mock Weather API Client
Simulates external weather API calls
"""
import json
from typing import Dict, Any


class WeatherAPIClient:
    """Mock client for external weather API"""
    
    def __init__(self, mock_data_path: str = None):
        """
        Initialize API client
        
        Args:
            mock_data_path: Path to mock data file (for testing)
        """
        self.mock_data_path = mock_data_path
        self.mock_responses = {}
    
    def set_mock_response(self, city_name: str, response_data: Dict[str, Any]):
        """
        Set mock response for testing
        
        Args:
            city_name: City name to mock
            response_data: Mock response data
        """
        self.mock_responses[city_name] = response_data
    
    def fetch_weather(self, city_name: str) -> Dict[str, Any]:
        """
        Fetch weather data for a city
        
        Args:
            city_name: Name of the city
            
        Returns:
            Weather data dictionary
        """
        # Use mock response if available
        if city_name in self.mock_responses:
            return self.mock_responses[city_name]
        
        # Load from mock data file if provided
        if self.mock_data_path:
            with open(self.mock_data_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
                return data.get(city_name, self._default_response(city_name))
        
        # Default response
        return self._default_response(city_name)
    
    def _default_response(self, city_name: str) -> Dict[str, Any]:
        """Generate default response"""
        return {
            "city": city_name,
            "daily_forecasts": [
                {
                    "date": f"2025-12-{5+i:02d}",
                    "temperature": 20 + i,
                    "condition": "sunny",
                    "humidity": 50
                }
                for i in range(7)
            ]
        }
