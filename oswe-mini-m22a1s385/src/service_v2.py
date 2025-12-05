"""
Forecast v2 service: validation, normalization, idempotency, and structured logging.
"""
from typing import Dict, Any, List
import uuid
import logging

logger = logging.getLogger("forecast.v2")
logging.basicConfig(level=logging.INFO)


def c_to_f(celsius):
    if celsius is None:
        return None
    return (celsius * 9/5) + 32


class ForecastServiceV2:
    def __init__(self, adapter):
        self.adapter = adapter

    def get_forecast(self, city: str, days: int, request_id: str = None) -> Dict[str, Any]:
        request_id = request_id or str(uuid.uuid4())
        if days < 1 or days > 14:
            raise ValueError("days must be between 1 and 14")

        raw = self.adapter.fetch_weather(city)
        forecasts = raw.get("daily_forecasts", [])

        available = min(len(forecasts), days)
        warnings: List[str] = []
        if len(forecasts) < days:
            warnings.append(f"only {len(forecasts)} days available, requested {days}")

        processed = []
        for day_data in forecasts[:days]:
            temp_c = day_data.get("temperature")
            if temp_c is not None and not isinstance(temp_c, (int, float)):
                # sanitize strings or invalid types
                try:
                    temp_c = float(temp_c)
                except Exception:
                    temp_c = None

            processed.append({
                "date": day_data.get("date"),
                "temperature_c": temp_c,
                "temperature_f": c_to_f(temp_c),
                "condition": day_data.get("condition"),
                "humidity": day_data.get("humidity")
            })

        status = "success" if len(processed) == days and all(p["temperature_c"] is not None for p in processed) else "partial"

        logger.info("forecast_generated", extra={"request_id": request_id, "city": city, "requested_days": days, "available_days": len(processed)})

        return {
            "request_id": request_id,
            "city": city,
            "requested_days": days,
            "available_days": len(processed),
            "forecast": processed,
            "status": status,
            "warnings": warnings
        }
