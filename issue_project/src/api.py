"""
Flask API Endpoint
Main API for weather forecast service
"""
from flask import Flask, jsonify, request
from src.weather_service import WeatherService
from src.weather_api_client import WeatherAPIClient


app = Flask(__name__)
api_client = WeatherAPIClient()
weather_service = WeatherService(api_client)


@app.route('/weather/<city_name>', methods=['GET'])
def get_weather(city_name: str):
    """
    Get weather forecast for a city
    
    Args:
        city_name: Name of the city
        
    Query Parameters:
        days: Number of days to forecast (default: 7)
        
    Returns:
        JSON response with weather data or error
    """
    try:
        days = int(request.args.get('days', 7))
        result = weather_service.get_forecast(city_name, days)
        return jsonify(result), 200
    except (TypeError, AttributeError) as e:
        # NullPointerException equivalent in Python
        return jsonify({
            "error": "Internal Server Error",
            "message": f"NullPointerException: {str(e)}",
            "status": "error"
        }), 500
    except (IndexError, KeyError) as e:
        # ArrayIndexOutOfBoundsException equivalent
        return jsonify({
            "error": "Internal Server Error", 
            "message": f"ArrayIndexOutOfBoundsException: {str(e)}",
            "status": "error"
        }), 500
    except Exception as e:
        return jsonify({
            "error": "Internal Server Error",
            "message": str(e),
            "status": "error"
        }), 500


@app.route('/health', methods=['GET'])
def health_check():
    """Health check endpoint"""
    return jsonify({"status": "healthy"}), 200


if __name__ == '__main__':
    app.run(debug=True, port=5000)
