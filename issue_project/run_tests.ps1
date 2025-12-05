# Weather Forecast API - Quick Run Guide

Write-Host "==================================" -ForegroundColor Cyan
Write-Host "Weather Forecast API Bug Reproduction" -ForegroundColor Cyan
Write-Host "==================================" -ForegroundColor Cyan
Write-Host ""

# Check Python
Write-Host "1. Checking Python environment..." -ForegroundColor Yellow
python --version
if ($LASTEXITCODE -ne 0) {
    Write-Host "Error: Python not found, please install Python 3.x first" -ForegroundColor Red
    exit 1
}

Write-Host ""
Write-Host "2. Installing dependencies..." -ForegroundColor Yellow
pip install -r requirements.txt

if ($LASTEXITCODE -ne 0) {
    Write-Host "Error: Dependency installation failed" -ForegroundColor Red
    exit 1
}

Write-Host ""
Write-Host "3. Running tests (expect some failures)..." -ForegroundColor Yellow
Write-Host "   - Note: 1 test should fail (expected, bugs are planted)" -ForegroundColor Magenta
Write-Host "   - Note: 7 tests should pass (verify normal functionality)" -ForegroundColor Magenta
Write-Host ""

python -m pytest tests/ -v --tb=short

Write-Host ""
Write-Host "==================================" -ForegroundColor Cyan
Write-Host "Tests completed!" -ForegroundColor Cyan
Write-Host "==================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "📋 View detailed issue description: KNOWN_ISSUE.md" -ForegroundColor Green
Write-Host "📖 View project documentation: README.md" -ForegroundColor Green
Write-Host ""
Write-Host "🔧 Suggested fix locations:" -ForegroundColor Yellow
Write-Host "   - src/weather_service.py:56 (null check)" -ForegroundColor White
Write-Host "   - src/weather_service.py:54 (array boundary)" -ForegroundColor White
Write-Host ""
