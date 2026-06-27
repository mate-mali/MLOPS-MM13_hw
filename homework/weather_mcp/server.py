
import os
from datetime import datetime

import httpx
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

mcp = FastMCP("WeatherMCP")
# Disable DNS rebinding protection so Docker container hostnames are accepted
mcp.settings.transport_security = TransportSecuritySettings(
    enable_dns_rebinding_protection=False
)

OWM_API_KEY = os.environ.get("OPENWEATHER_API_KEY", "")
OWM_BASE= "https://api.openweathermap.org" # ths one requires money for daily and i wasted a lot of time bypassing that
HISTORY_BASE = "https://history.openweathermap.org"

MONTH_NAMES = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]

#added docstring because otherwise these refuse to launch without separate definitions in json
async def geocode(city):
    """
    Use this function to convert from name of the city.

    If name is insufficient to derive placement of the city, prompt further for details like country.

    Args:
        City name
    """
    if not OWM_API_KEY:
        raise RuntimeError("please provide api ")

    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get(
            f"{OWM_BASE}/geo/1.0/direct",
            params={"q": city, "limit": 1, "appid": OWM_API_KEY},
        )
        resp.raise_for_status()
        data = resp.json()

    if not data:
        raise ValueError(f"'{city}' is not found - try using different syntax otr add name of the country.")

    entry = data[0]
    display = entry.get("name", city)
    if "country" in entry:
        display = f"{display}, {entry['country']}"
    return float(entry["lat"]), float(entry["lon"]), display


@mcp.tool()
async def get_daily_forecast(city: str, days: int = 7) -> dict:
    """
    Get a daily weather forecast for a city for up to 16 days ahead.
    
    Example of usage: api.openweathermap.org/data/2.5/forecast/daily?lat={lat}&lon={lon}&cnt={cnt}&appid={API key}
    Use this tool for trip planning within the next 16 days.
    Returns weather description, temperature (min/max/day in °C),
    humidity (%), precipitation (mm), and wind speed (m/s) for each day.

    Args:
        city: City name, optionally with country code (e.g. "Paris", "Paris,FR", "New York,US").
        days: Number of forecast days, 1–16. Defaults to 7.
    """
    days = max(1, min(16, int(days)))
    lat, lon, display_name = await geocode(city)

    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get(
            f"{OWM_BASE}/data/2.5/forecast/daily",
            params={
                "lat": lat,
                "lon": lon,
                "cnt": days,
                "appid": OWM_API_KEY,
                "units": "metric",
            },
        )
        resp.raise_for_status()
        data = resp.json()

    forecast = []
    for day in data.get("list", []):
        weather = day.get("weather", [{}])[0]
        temp = day.get("temp", {})
        forecast.append(
            {
                "date": datetime.utcfromtimestamp(day["dt"]).strftime("%Y-%m-%d"),
                "description": weather.get("description", ""),
                "temp_min_c": round(temp.get("min", 0), 1),
                "temp_max_c": round(temp.get("max", 0), 1),
                "temp_day_c": round(temp.get("day", 0), 1),
                "humidity_pct": day.get("humidity", 0),
                "precipitation_mm": round(day.get("rain", 0.0), 1),
                "wind_speed_ms": round(day.get("speed", 0.0), 1),
            }
        )

    return {
        "city": display_name,
        "latitude": lat,
        "longitude": lon,
        "days_returned": len(forecast),
        "forecast": forecast,
    }


@mcp.tool()
async def get_monthly_weather(city: str, month: int) -> dict:
    """
    Get average monthly weather statistics for a city.

    Use this tool when planning trips more than 16 days away, or when you need
    general seasonal climate information (e.g. "what is summer like in Tokyo?").
    Returns mean/min/max temperature, precipitation, humidity, and wind speed
    for the requested calendar month.

    example of use history.openweathermap.org/data/2.5/aggregated/month?lat={lat}&lon={lon}&month={number of the month}

    Args:
        city:  City name (e.g. "Tokyo", "Rome,IT", "Sydney,AU").
        month: Month number (1 = January … 12 = December).
    """
    if not 1 <= month <= 12:
        return {"error": "month must be between 1 (January) and 12 (December)."}

    lat, lon, display_name = await geocode(city)

    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get(
            f"{HISTORY_BASE}/data/2.5/aggregated/month",
            params={
                "lat": lat,
                "lon": lon,
                "month": month,
                "appid": OWM_API_KEY,
            },
        )
        resp.raise_for_status()
        data = resp.json()

    result = data.get("result", {})

    def stat(key: str) -> dict:
        s = result.get(key, {})
        return {k: s[k] for k in ("mean", "record_min", "record_max", "average_min", "average_max") if k in s}

    return {
        "city": display_name,
        "month": MONTH_NAMES[month - 1],
        "latitude": lat,
        "longitude": lon,
        "temperature_c": stat("temp"),
        "precipitation_mm": stat("precipitation"),
        "humidity_pct": stat("humidity"),
        "wind_speed_ms": stat("wind"),
        "sunshine_hours": result.get("sunshine_hours"),
    }


if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 8001))
    uvicorn.run(mcp.streamable_http_app(), host="0.0.0.0", port=port)
