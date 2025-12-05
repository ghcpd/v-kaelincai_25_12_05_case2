# Background Reconstruction - Legacy Weather Service

## Inferred Business Context
- Service provides weather forecasts via HTTP API (`/weather/<city>?days=`).
- Clients request daily forecasts; typical consumer may be UI or mobile app.
- Data is aggregated from an external weather data provider (mocked by `WeatherAPIClient`).
- The system should support partial data and return best-effort responses.

## Core Flows
1. Client -> HTTP API `/weather/<city>?days=N`
2. API calls `WeatherService.get_forecast(city, days)`
3. WeatherService calls `WeatherAPIClient.fetch_weather(city)`
4. Raw response processed and returned as JSON

## Boundaries
- Upstream: external weather data provider (3rd party)
- Downstream: clients consuming JSON
- Stateful components: none in current repo; all state is per-request

## Dependencies
- Flask web server
- Mock data file or in-memory mock responses
- Tests rely on pytest

## Key Observations
- The system is intentionally minimal and synchronous
- No retries/backoff or idempotency for repeat requests
- No observable tracing or request IDs present in logs
- Error handling is incomplete: returns 500 for common data issues

## Uncertainties / Questions
- How is this service deployed in production? Containers or serverless?
- Are there rate limits with the 3rd-party provider?
- Do clients expect strict contract for days field and temperature units?


