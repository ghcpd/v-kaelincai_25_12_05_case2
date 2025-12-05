# 🚀 Quick Start Guide

## One-Command Run (Recommended)

```powershell
# Execute in project root directory
.\run_tests.ps1
```

This will automatically:
1. ✅ Check Python environment
2. ✅ Install dependencies (Flask + pytest)
3. ✅ Run all tests
4. ✅ Display results summary

---

## Manual Run

### Step 1: Install Dependencies
```powershell
pip install -r requirements.txt
```

### Step 2: Run Tests
```powershell
# Using pytest (recommended, cleaner output)
python -m pytest tests/ -v

# Or using unittest
python -m unittest discover tests -v
```

### Step 3: View Results
You should see:
- ✅ **7 tests passed** (verify normal functionality)
- ❌ **1 test failed** (reproduce bug)

---

## Expected Output

```
tests/test_api_integration.py::test_api_newyork_works_fine PASSED
tests/test_api_integration.py::test_api_springfield_error_messages PASSED
tests/test_api_integration.py::test_api_springfield_returns_500_error FAILED ⚠️
tests/test_api_integration.py::test_health_check_endpoint PASSED
tests/test_weather_service.py::test_combined_bugs_springfield PASSED
tests/test_weather_service.py::test_normal_city_should_work PASSED
tests/test_weather_service.py::test_springfield_array_index_out_of_bounds_bug PASSED
tests/test_weather_service.py::test_springfield_null_temperature_bug PASSED

============= 1 failed, 7 passed =================
```

**The failed test is expected!** This is the bug we're reproducing.

---

## Optional: Run API Server

```powershell
python src/api.py
```

Then test in browser or curl:

```powershell
# Will return 500 error (bug reproduction)
curl http://localhost:5000/weather/Springfield?days=7

# Works normally
curl http://localhost:5000/weather/NewYork?days=7

# Health check
curl http://localhost:5000/health
```

---

## Next Steps

### 🔍 Understand the Problem
Read `KNOWN_ISSUE.md` for detailed bug explanation

### 🛠️ Fix the Bugs
Bug locations:
- `src/weather_service.py:56` - Missing null check
- `src/weather_service.py:54` - Missing array boundary check

### ✅ Verify Fix
After fixing, run tests again - all should pass (8 passed)

---

## Documentation Navigation

| Document | Purpose |
|----------|---------|
| `README.md` | Project overview, background, tech stack |
| `KNOWN_ISSUE.md` | Detailed problem analysis and fix solutions |
| `PROJECT_STRUCTURE.md` | Directory structure and file descriptions |
| `DELIVERY_SUMMARY.md` | Project delivery summary |
| `QUICKSTART.md` | This document - quick start |

---

## FAQ

### Q: Are test failures normal?
A: Yes! 1 test failure is **expected behavior** to reproduce the bug.

### Q: How do I fix these bugs?
A: Refer to `KNOWN_ISSUE.md` for fix ideas - add null checks and boundary checks.

### Q: Why do 7 tests pass?
A: These tests verify:
- Normal functionality works correctly
- Error message format is correct
- Use assertRaises to confirm bugs exist

### Q: Can I modify the tests?
A: Absolutely! This is a learning project, you're encouraged to:
- Add more test cases
- Modify existing tests
- Experiment with different scenarios

---

## System Requirements

- ✅ Python 3.7+
- ✅ Windows 11 (or other OS)
- ✅ PowerShell 5.1+ (for Windows users)
- ✅ 10MB disk space

---

## Need Help?

1. Check the "Known Issues" section in `README.md`
2. Read detailed explanations in `KNOWN_ISSUE.md`
3. Check error stack in test output
4. Review `PROJECT_STRUCTURE.md` to understand code structure

---

**Ready? Let's start!** 🎉

```powershell
.\run_tests.ps1
```
