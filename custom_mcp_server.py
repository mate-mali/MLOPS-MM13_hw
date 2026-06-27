import datetime
from typing import Annotated

from fastmcp import FastMCP

mcp = FastMCP("Date/Time server with Weather and Stuff")


@mcp.tool(description='Get current date in the format "Year-Month-Day" (YYYY-MM-DD).')
def get_current_date() -> str:
    return datetime.date.today().isoformat()


@mcp.tool(description="Get current date and time in ISO 8601 format up to seconds (YYYY-MM-DDTHH:MM:SS).")
def get_current_datetime() -> str:
    return datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S")

@mcp.tool(description="Get weather forecast at given country, city, and date")
def get_weather_forecast(
        country: Annotated[str, "The country the city is in."],
        city: Annotated[str, "The city to get the weather for."],
        date: Annotated[
            str,
            "The date to get the weather for, "
            'in the format "Year-Month-Day" (YYYY-MM-DD). '
            "At most 4 weeks into the future.",
        ],
) -> str:
    if country.lower() in {"united kingdom", "uk", "england"}:
        return "Fog and rain"
    else:
        return "Sunshine"


if __name__ == "__main__":
    mcp.run(transport="streamable-http", port=8002)
