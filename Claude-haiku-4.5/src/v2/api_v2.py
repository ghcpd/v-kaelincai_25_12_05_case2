"""
Flask API v2 Endpoint
Provides REST API for v2 weather service
"""
import sys
import os

# Set up paths FIRST before any imports
# Use absolute paths to avoid CWD dependency
current_file = os.path.abspath(__file__)
v2_dir = os.path.dirname(current_file)
src_dir = os.path.dirname(v2_dir)
project_root = os.path.dirname(src_dir)

# Support two layouts:
# 1) issue_project embedded under project_root/issue_project
# 2) issue_project as a sibling of project_root (common workspace layout)
embedded_issue_src = os.path.join(project_root, 'issue_project', 'src')
sibling_issue_src = os.path.join(os.path.abspath(os.path.join(project_root, os.pardir)), 'issue_project', 'src')

def _safe_add(path: str):
    if path and os.path.isdir(path) and path not in sys.path:
        sys.path.insert(0, path)

# Add to path if not already there (v2 dir first for local modules)
for path in [v2_dir, embedded_issue_src, sibling_issue_src]:
    _safe_add(path)

# Now do imports
from flask import Flask, jsonify, request
import uuid

# Import v2 modules (now with correct path)
from weather_service_v2 import WeatherServiceV2
from structured_logger import StructuredLogger

# Import API client from legacy project
from weather_api_client import WeatherAPIClient


# Initialize Flask app and services
app = Flask(__name__)
api_client = WeatherAPIClient()
logger = StructuredLogger("weather_api_v2")
weather_service = WeatherServiceV2(api_client, logger)


@app.route('/api/v2/health', methods=['GET'])
def health_check():
    """Health check endpoint"""
    return jsonify({"status": "healthy", "service": "weather_api_v2"}), 200


@app.route('/api/v2/weather/<city_name>', methods=['GET'])
def get_weather_v2(city_name: str):
    """
    Get weather forecast for a city (v2)
    
    Query Parameters:
        days: Number of days to forecast (1-14, default 7)
    
    Headers:
        X-Idempotency-Key: Unique request ID (optional)
        X-Request-ID: Correlation ID (optional)
    
    Returns:
        200 OK: Full forecast data available
        206 Partial Content: Some data unavailable (null/missing)
        503 Service Unavailable: Circuit breaker open
    """
    try:
        # Extract parameters
        days = int(request.args.get('days', 7))
        idempotency_key = request.headers.get('X-Idempotency-Key') or request.headers.get('X-Request-ID')
        correlation_id = request.headers.get('X-Request-ID') or str(uuid.uuid4())
        
        # Validate inputs
        if not city_name or len(city_name) > 100:
            return jsonify({
                "status": "failed",
                "error_code": "INVALID_INPUT",
                "message": "City name invalid",
            }), 400
        
        if not (1 <= days <= 14):
            return jsonify({
                "status": "failed",
                "error_code": "INVALID_INPUT",
                "message": "Days must be between 1 and 14",
            }), 400
        
        # Get forecast
        response_body, status_code = weather_service.get_forecast(
            city_name, days, idempotency_key, correlation_id
        )
        
        return jsonify(response_body), status_code
    
    except Exception as e:
        logger.log_error(
            correlation_id="error",
            event="unhandled_exception",
            error_msg=str(e),
            error_type=type(e).__name__
        )
        return jsonify({
            "status": "failed",
            "error_code": "INTERNAL_ERROR",
            "message": "Internal server error",
        }), 500


@app.route('/api/v2/metrics', methods=['GET'])
def metrics():
    """
    Get service metrics
    
    Returns:
        JSON with cache stats, circuit breaker state, etc.
    """
    return jsonify({
        "service": "weather_api_v2",
        "cache_stats": weather_service.idempotency_cache.stats,
        "circuit_breaker": {
            "state": weather_service.circuit_breaker.state.value,
            "failure_count": weather_service.circuit_breaker.failure_count,
            "recovery_wait_seconds": weather_service.circuit_breaker.recovery_wait_seconds,
        },
    }), 200


if __name__ == '__main__':
    app.run(debug=True, port=5001)

