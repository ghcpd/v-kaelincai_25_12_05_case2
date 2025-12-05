from fastapi import FastAPI, HTTPException, Header, Request
from starlette.responses import JSONResponse
from .adapter import UpstreamAdapter
from .service_v2 import ForecastServiceV2

app = FastAPI()

adapter = UpstreamAdapter()
service = ForecastServiceV2(adapter)


@app.get('/v2/weather/{city}')
async def get_weather(city: str, days: int = 7, request: Request = None, x_request_id: str | None = Header(default=None), idempotency_key: str | None = Header(default=None)):
    try:
        req_id = x_request_id or idempotency_key or None
        result = service.get_forecast(city, days, request_id=req_id)
        return JSONResponse(content=result)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
