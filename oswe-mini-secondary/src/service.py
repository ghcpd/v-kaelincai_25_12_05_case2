"""Robust WeatherService v2

Key features:
- Defensive processing (null checks / bounds)
- Supports idempotency via IdempotencyStore
- Appends domain events to Outbox for downstream durability
- Structured logging via structured_logging
"""
from typing import Dict, Any, List, Optional
from .idempotency import IdempotencyStore
from .outbox import Outbox
from .structured_logging import info, warn, error


class ProcessingError(Exception):
    pass


class WeatherServiceV2:
    def __init__(self, client, idempotency_store: Optional[IdempotencyStore] = None, outbox: Optional[Outbox] = None):
        self.client = client
        self.idemp = idempotency_store or IdempotencyStore()
        self.outbox = outbox or Outbox()

    def get_forecast(self, city: str, days: int = 7, request_id: Optional[str] = None, idempotency_key: Optional[str] = None) -> Dict[str, Any]:
        # request_id used for logs/tracing
        request_id = request_id or 'local-' + city

        # idempotency logic: if a key is provided, return cached result
        key = idempotency_key or request_id
        if self.idemp.has(key):
            info(request_id, 'idempotent cache hit', idempotency_key=key)
            return self.idemp.get(key)

        info(request_id, 'fetching raw data', city=city, days=days)
        try:
            raw = self.client.fetch_weather(city)
        except Exception as e:
            error(request_id, 'fetch failed', error=str(e))
            raise ProcessingError('upstream error') from e

        # Validate shape
        forecasts = raw.get('daily_forecasts', []) if isinstance(raw, dict) else []
        if not isinstance(forecasts, list):
            warn(request_id, 'unexpected forecasts payload type, normalizing to empty list')
            forecasts = []

        processed: List[Dict[str, Any]] = []
        for day in forecasts[:days]:
            # Defensive extraction
            temp_c = day.get('temperature')
            if temp_c is None:
                # map to None for Fahrenheit as well, mark as unavailable
                temp_f = None
                warn(request_id, 'null temperature encountered, marking unavailable', day=day.get('date'))
            else:
                try:
                    temp_f = (temp_c * 9/5) + 32
                except Exception as e:
                    warn(request_id, 'temperature conversion failed', date=day.get('date'), reason=str(e))
                    temp_f = None

            processed.append({
                'date': day.get('date', 'unknown'),
                'temperature_c': temp_c,
                'temperature_f': temp_f,
                'condition': day.get('condition', 'unknown'),
                'humidity': day.get('humidity', 0)
            })

        result = {
            'request_id': request_id,
            'city': city,
            'forecast': processed,
            'status': 'success' if processed else 'partial',
            'available_days': len(processed),
            'requested_days': days
        }

        # persist idempotent result
        self.idemp.set(key, result)

        # example domain event sent to outbox
        self.outbox.append({'type': 'forecast.generated', 'request_id': request_id, 'city': city, 'days': len(processed)})

        info(request_id, 'processed forecast', city=city, available_days=len(processed))

        return result
