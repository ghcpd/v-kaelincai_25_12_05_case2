# Weather Forecast API - Bug Reproduction Project

## 📋 Project Overview

This is a **deliberately buggy** Weather Forecast API project designed to reproduce and demonstrate real-world error handling issues.

### Scenario Background
A weather forecast app calls the backend API to query weather for "Springfield" city, but suddenly starts returning **500 Internal Server Error**.

### Trigger Conditions
1. User queries weather forecast for "Springfield" for the next 7 days
2. The third-party weather data source returns data with:
   - `temperature` field is `null` (due to weather station malfunction)
   - Only returns **5 days** of data instead of the expected **7 days**

### Error Manifestation
- API returns **500 Internal Server Error**
- Error logs show two types of exceptions:
  - `TypeError` (Python equivalent of Java's NullPointerException) at `weather_service.py:56`
  - `IndexError` (Python equivalent of Java's ArrayIndexOutOfBoundsException) at `weather_service.py:54`

---

## 📁 Project Structure

```
issue_project/
├── src/
│   ├── __init__.py
│   ├── weather_service.py       # Core service (contains BUGS)
│   ├── weather_api_client.py    # Mock API client
│   └── api.py                   # Flask API endpoint
├── tests/
│   ├── __init__.py
│   ├── test_weather_service.py  # Unit tests (will fail)
│   └── test_api_integration.py  # Integration tests (will fail)
├── data/
│   └── mock_weather_data.json   # Mock data (contains problematic data)
├── requirements.txt             # Python dependencies
├── README.md                    # This file
└── KNOWN_ISSUE.md              # Detailed known issues
```

---

## 🚀 Quick Start

### 1. Install Dependencies

```powershell
pip install -r requirements.txt
```

### 2. Run Tests (Will Fail)

```powershell
# Run all tests
python -m pytest tests/ -v

# Or use unittest
python -m unittest discover tests -v
```

### 3. Run API Server (Optional)

```powershell
python src/api.py
```

Then access:
```
http://localhost:5000/weather/Springfield?days=7  # Will return 500 error
http://localhost:5000/weather/NewYork?days=7      # Works normally
```

---

## 🐛 Known Issues

### Bug #1: Missing Null Value Handling (NullPointerException)
- **Location**: `src/weather_service.py:56`
- **Issue**: Does not check if `temperature` is `None`
- **Trigger**: When weather station data is missing, `temperature` is `null`

### Bug #2: Array Index Out of Bounds (ArrayIndexOutOfBoundsException)
- **Location**: `src/weather_service.py:54`
- **Issue**: Loops through `range(days)` without checking array length
- **Trigger**: When requesting 7 days of data but only 5 days are available

See `KNOWN_ISSUE.md` for detailed explanation

---

## 🧪 Test Description

### Unit Tests (`test_weather_service.py`)
- ✅ `test_normal_city_should_work` - Normal city should pass
- ❌ `test_springfield_null_temperature_bug` - Null temperature bug (will fail)
- ❌ `test_springfield_array_index_out_of_bounds_bug` - Array out of bounds bug (will fail)
- ❌ `test_combined_bugs_springfield` - Combined bugs (will fail)

### Integration Tests (`test_api_integration.py`)
- ✅ `test_api_newyork_works_fine` - Normal API call
- ✅ `test_api_springfield_error_messages` - Verify error messages
- ❌ `test_api_springfield_returns_500_error` - Springfield returns 500 (will fail)
- ✅ `test_health_check_endpoint` - Health check

---

## 📊 Expected Test Results

When running tests, you should see:
- **3 failed tests** (exposing bugs)
- **4 passed tests** (confirming normal functionality)

```
FAILED test_weather_service.py::test_springfield_null_temperature_bug
FAILED test_weather_service.py::test_springfield_array_index_out_of_bounds_bug
FAILED test_weather_service.py::test_combined_bugs_springfield
FAILED test_api_integration.py::test_api_springfield_returns_500_error
```

---

## 🔧 Tech Stack

- **Python 3.x**
- **Flask 3.0.0** - Web framework
- **pytest 7.4.3** - Testing framework
- **unittest** - Built-in testing framework

---

## 📝 Notes

1. This is a **teaching/demo project**, bugs are **intentionally planted**
2. Code is simple and readable, suitable for bug fixing exercises
3. Do not use this code in production
4. See `KNOWN_ISSUE.md` for fix solutions

---

## 📖 Learning Objectives

Through this project, you can learn:
1. How to handle exceptional data from external APIs
2. Importance of null value checking
3. Array/list boundary checking
4. Writing tests to reproduce and verify bugs
5. Best practices for error handling and exception catching

---

## 👤 Author

Senior Engineer - Bug Reproduction Project

## 📄 License

Educational Purpose Project
