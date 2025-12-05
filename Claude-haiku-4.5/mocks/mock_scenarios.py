"""
Mock API Scenarios for Testing v2
Provides injectable scenarios: success, failure, partial, retry
"""
from typing import Dict, Any, Optional
import random


class MockScenario:
    """Base class for mock scenarios"""
    
    def __init__(self, name: str):
        self.name = name
        self.call_count = 0
    
    def fetch(self, city: str) -> Dict[str, Any]:
        """Fetch weather data for scenario"""
        self.call_count += 1
        raise NotImplementedError


class SuccessScenario(MockScenario):
    """Returns valid 7-day forecast"""
    
    def fetch(self, city: str) -> Dict[str, Any]:
        self.call_count += 1
        return {
            "city": city,
            "daily_forecasts": [
                {
                    "date": f"2025-12-{5+i:02d}",
                    "temperature": 20 + i,
                    "condition": "sunny",
                    "humidity": 50 + i*5
                }
                for i in range(7)
            ]
        }


class PartialDataScenario(MockScenario):
    """Returns only 5 days instead of 7"""
    
    def fetch(self, city: str) -> Dict[str, Any]:
        self.call_count += 1
        return {
            "city": city,
            "daily_forecasts": [
                {
                    "date": f"2025-12-{5+i:02d}",
                    "temperature": 20 + i,
                    "condition": "sunny",
                    "humidity": 50 + i*5
                }
                for i in range(5)  # Only 5 days
            ]
        }


class NullTemperatureScenario(MockScenario):
    """Returns data with null temperatures for first 2 days"""
    
    def fetch(self, city: str) -> Dict[str, Any]:
        self.call_count += 1
        forecasts = []
        for i in range(7):
            forecasts.append({
                "date": f"2025-12-{5+i:02d}",
                "temperature": None if i < 2 else (20 + i),
                "condition": "unknown" if i < 2 else "sunny",
                "humidity": 0 if i < 2 else (50 + i*5)
            })
        
        return {
            "city": city,
            "daily_forecasts": forecasts
        }


class CombinedDegradationScenario(MockScenario):
    """Returns 5 days with first 2 having null temperatures"""
    
    def fetch(self, city: str) -> Dict[str, Any]:
        self.call_count += 1
        forecasts = []
        for i in range(5):
            forecasts.append({
                "date": f"2025-12-{5+i:02d}",
                "temperature": None if i < 2 else (20 + i),
                "condition": "unknown" if i < 2 else "sunny",
                "humidity": 0 if i < 2 else (50 + i*5)
            })
        
        return {
            "city": city,
            "daily_forecasts": forecasts
        }


class TransientFailureScenario(MockScenario):
    """Fails first N attempts, then succeeds"""
    
    def __init__(self, name: str, fail_count: int = 2):
        super().__init__(name)
        self.fail_count = fail_count
    
    def fetch(self, city: str) -> Dict[str, Any]:
        self.call_count += 1
        if self.call_count <= self.fail_count:
            raise ConnectionError("Transient failure (will retry)")
        
        return {
            "city": city,
            "daily_forecasts": [
                {
                    "date": f"2025-12-{5+i:02d}",
                    "temperature": 20 + i,
                    "condition": "sunny",
                    "humidity": 50 + i*5
                }
                for i in range(7)
            ]
        }


class PersistentFailureScenario(MockScenario):
    """Always fails"""
    
    def fetch(self, city: str) -> Dict[str, Any]:
        self.call_count += 1
        raise ConnectionError("Persistent failure (circuit breaker will open)")


class RandomFailureScenario(MockScenario):
    """Fails randomly ~30% of the time"""
    
    def __init__(self, name: str, failure_rate: float = 0.3):
        super().__init__(name)
        self.failure_rate = failure_rate
    
    def fetch(self, city: str) -> Dict[str, Any]:
        self.call_count += 1
        if random.random() < self.failure_rate:
            raise ConnectionError("Random failure")
        
        return {
            "city": city,
            "daily_forecasts": [
                {
                    "date": f"2025-12-{5+i:02d}",
                    "temperature": 20 + i,
                    "condition": "sunny",
                    "humidity": 50 + i*5
                }
                for i in range(7)
            ]
        }


class MockAPIWithScenarios:
    """Mock API client that switches between scenarios"""
    
    def __init__(self):
        self.scenarios: Dict[str, MockScenario] = {}
        self.current_scenario: Optional[MockScenario] = None
    
    def register_scenario(self, city: str, scenario: MockScenario):
        """Register a scenario for a city"""
        self.scenarios[city] = scenario
        if not self.current_scenario:
            self.current_scenario = scenario
    
    def set_scenario(self, city: str, scenario: MockScenario):
        """Switch to a scenario for a city"""
        self.scenarios[city] = scenario
    
    def fetch_weather(self, city: str) -> Dict[str, Any]:
        """Fetch using registered scenario"""
        if city in self.scenarios:
            return self.scenarios[city].fetch(city)
        
        # Default: success scenario
        return SuccessScenario(f"default_{city}").fetch(city)
    
    def get_call_stats(self) -> Dict[str, int]:
        """Get call statistics for all scenarios"""
        return {
            city: scenario.call_count
            for city, scenario in self.scenarios.items()
        }

