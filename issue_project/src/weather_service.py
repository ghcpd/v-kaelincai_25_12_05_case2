"""
Weather Service Module
Handles weather data retrieval and processing
"""
import json
from typing import Dict, List, Any


class WeatherService:
    """Service for fetching and processing weather data"""
    
    def __init__(self, api_client):
        """
        Initialize weather service
        
        Args:
            api_client: Client for fetching external weather data
        """
        self.api_client = api_client
    
    def get_forecast(self, city_name: str, days: int = 7) -> Dict[str, Any]:
        """
        Get weather forecast for a city
        
        Args:
            city_name: Name of the city
            days: Number of days to forecast (default: 7)
            
        Returns:
            Dictionary containing forecast data
            
        Raises:
            Exception: If data processing fails
        """
        # Fetch raw data from external API
        raw_data = self.api_client.fetch_weather(city_name)
        
        # Process the forecast data
        forecast = self._process_forecast(raw_data, days)
        
        return {
            "city": city_name,
            "forecast": forecast,
            "status": "success"
        }
    
    def _process_forecast(self, raw_data: Dict[str, Any], days: int) -> List[Dict[str, Any]]:
        """
        Process raw weather data into forecast format
        
        Args:
            raw_data: Raw data from weather API
            days: Number of days requested
            
        Returns:
            List of daily forecast dictionaries
        """
        forecasts = raw_data.get("daily_forecasts", [])
        processed = []
        
        # BUG 1: No null check on temperature field (Line 56)
        # BUG 2: Accessing array without bounds check (Line 63)
        for i in range(days):
            day_data = forecasts[i]  # ArrayIndexOutOfBoundsException if forecasts < days
            
            # Process temperature - NullPointerException if temperature is None
            temp_celsius = day_data["temperature"]  # Line 56 - BUG: No null check!
            temp_fahrenheit = self._celsius_to_fahrenheit(temp_celsius)  # NullPointerException
            
            processed.append({
                "date": day_data.get("date", "unknown"),
                "temperature_c": temp_celsius,
                "temperature_f": temp_fahrenheit,
                "condition": day_data.get("condition", "unknown"),
                "humidity": day_data.get("humidity", 0)
            })
        
        return processed
    
    def _celsius_to_fahrenheit(self, celsius: float) -> float:
        """
        Convert Celsius to Fahrenheit
        
        Args:
            celsius: Temperature in Celsius
            
        Returns:
            Temperature in Fahrenheit
        """
        # This will fail if celsius is None
        return (celsius * 9/5) + 32
