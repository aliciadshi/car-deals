from datetime import datetime, timezone
import math

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from charts import depreciation_chart, price_mileage_chart
from depreciation import depreciation_data
from client.api import get_car, get_similar_listings, search_listings
from client.ai import (
    AIUnavailable, InvalidAIResponse, SellerMessageRequest, ai_key,
    generate_seller_message,
)


app = FastAPI(title="Car Deals")
templates = Jinja2Templates(directory="templates")
app.mount(
    "/browse-static",
    StaticFiles(directory="templates/browse"),
    name="browse-static",
)
app.mount(
    "/detail-static",
    StaticFiles(directory="templates/detail"),
    name="detail-static",
)


@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={"title": "Car Deals"},
    )


@app.get("/browse", response_class=HTMLResponse)
async def browse(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="browse/browse.html",
        context={"title": "Browse cars"},
    )


def format_money(value: int | float | None) -> str:
    if value is None:
        return "—"
    return f"${int(value):,}"


def format_miles(value: int | float | None) -> str:
    if value is None:
        return "—"
    return f"{int(value):,} mi"


def car_subtitle(car: dict) -> str:
    if car.get("used") is True:
        condition = "Used listing"
    elif car.get("used") is False:
        condition = "New listing"
    else:
        condition = "Listing"
    parts = [condition]
    if car.get("type"):
        parts.append(str(car["type"]))
    if car.get("location"):
        parts.append(str(car["location"]))
    return "  ·  ".join(parts)


@app.get("/detail", response_class=HTMLResponse)
async def detail(request: Request, vin: str | None = None):
    car = None
    similar: list[dict] = []
    if vin:
        try:
            car = await get_car(vin)
        except httpx.HTTPError:
            car = None
        if not car or not car.get("vin"):
            car = None
        elif car.get("similar_listings_url"):
            try:
                similar = await get_similar_listings(car["similar_listings_url"])
            except httpx.HTTPError:
                similar = []
            similar = [item for item in similar if item.get("vin") != car["vin"]]

    title = "Car"
    depreciation = ""
    price_mileage = ""
    if car:
        title = " ".join(
            str(part)
            for part in (car.get("year"), car.get("make"), car.get("model"))
            if part
        )
        depreciation = depreciation_chart(
            depreciation_data(car, similar, datetime.now(timezone.utc).year)
        )
        if car.get("mileage") is not None and car.get("price") is not None:
            price_mileage = price_mileage_chart(
                int(car["mileage"]),
                int(car["price"]),
                similar,
            )

    return templates.TemplateResponse(
        request=request,
        name="detail/detail.html",
        context={
            "title": title,
            "car": car,
            "similar": similar,
            "subtitle": car_subtitle(car) if car else "",
            "format_money": format_money,
            "format_miles": format_miles,
            "depreciation_chart": depreciation,
            "price_mileage_chart": price_mileage,
        },
    )


@app.get("/health")
async def health_check():
    return {"status": "ok"}


@app.get("/api/cars/{car_id}/similar")
async def similar_cars(car_id: str):
    car = await get_car(car_id)
    similar_url = car.get("similar_listings_url")
    if not similar_url:
        return []
    return await get_similar_listings(similar_url)


@app.get("/api/cars/{car_id}")
async def car_details(car_id: str):
    return await get_car(car_id)


@app.get("/api/cars/{car_id}/depreciation")
async def car_depreciation(car_id: str):
    """Return median comparable asking prices grouped by vehicle age."""
    try:
        car = await get_car(car_id)
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404:
            raise HTTPException(status_code=404, detail="Car not found") from exc
        raise HTTPException(status_code=502, detail="Unable to fetch car data") from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="Unable to fetch car data") from exc

    if not car or not car.get("vin"):
        raise HTTPException(status_code=404, detail="Car not found")

    if not car.get("make") or not car.get("model"):
        raise HTTPException(status_code=422, detail="Make and model are required for comparable listings")
    try:
        listings = await get_similar_listings(car["similar_listings_url"]) if car.get("similar_listings_url") else []
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="Unable to fetch comparable listings") from exc
    return depreciation_data(car, listings, datetime.now(timezone.utc).year)


@app.post("/api/cars/{car_id}/seller-message")
async def seller_message(car_id: str, options: SellerMessageRequest = SellerMessageRequest()):
    """Generate a draft only, using Auto.dev listing evidence."""
    try:
        ai_key()
    except AIUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    try:
        car = await get_car(car_id)
    except httpx.HTTPStatusError as exc:
        status = 404 if exc.response.status_code == 404 else 502
        raise HTTPException(status_code=status, detail="Unable to fetch car listing") from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="Unable to fetch car listing") from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail="Car listing service is not configured") from exc
    if not car or not car.get("vin"):
        raise HTTPException(status_code=404, detail="Car not found")
    try:
        price = float(car.get("price"))
        if not math.isfinite(price) or price <= 0:
            raise ValueError("Invalid asking price")
    except (TypeError, ValueError, OverflowError) as exc:
        raise HTTPException(status_code=422, detail="A positive asking price is required") from exc

    warnings = []
    similar = []
    if car.get("similar_listings_url"):
        try:
            similar = await get_similar_listings(car["similar_listings_url"])
            similar = [item for item in similar if item.get("vin") != car["vin"]][:20]
        except httpx.HTTPError:
            warnings.append("Comparable listings are temporarily unavailable.")

    days_listed = None
    if car.get("listed_at"):
        try:
            listed_at = datetime.fromisoformat(car["listed_at"].replace("Z", "+00:00"))
            if listed_at.tzinfo is None:
                listed_at = listed_at.replace(tzinfo=timezone.utc)
            elapsed = (datetime.now(timezone.utc) - listed_at).days
            if elapsed >= 0:
                days_listed = elapsed
        except (TypeError, ValueError, AttributeError):
            pass
    if days_listed is None:
        warnings.append("Days listed is unavailable because the listing date is missing or invalid.")
    context = {
        "as_of": datetime.now(timezone.utc).date().isoformat(),
        "listing": {key: car.get(key) for key in (
            "vin", "year", "make", "model", "mileage", "price", "location", "type", "used", "link"
        )},
        "comparable_listings": similar,
        "days_since_listing_first_seen": days_listed,
        "buyer_notes": options.notes,
        "web_search_enabled": False,
    }
    try:
        draft = await generate_seller_message(context)
    except AIUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except httpx.TimeoutException as exc:
        raise HTTPException(status_code=504, detail="Message generation timed out; try again") from exc
    except httpx.HTTPStatusError as exc:
        provider_status = exc.response.status_code
        if provider_status == 402:
            raise HTTPException(
                status_code=503,
                detail="Groq rejected the request for billing reasons. Check the account associated with AI_KEY.",
            ) from exc
        if provider_status in (401, 403):
            raise HTTPException(
                status_code=503, detail="Groq rejected access. Check the server's AI_KEY and account permissions.",
            ) from exc
        if provider_status == 429:
            raise HTTPException(status_code=503, detail="Groq is rate-limiting requests; try again later.") from exc
        raise HTTPException(status_code=502, detail="Unable to generate a seller message; try again") from exc
    except (httpx.HTTPError, InvalidAIResponse) as exc:
        raise HTTPException(status_code=502, detail="Unable to generate a seller message; try again") from exc
    return {
        "vin": car["vin"], "currency": "USD", "draft": True,
        **draft, "context": context, "warnings": warnings,
    }


@app.get("/api/cars")
async def search_cars(
    make: str | None = None,
    model: str | None = None,
    max_price: int | None = None,
    zip_code: str | None = None,
    page: int = 1,
    limit: int = 20,
):
    return await search_listings(
        make=make,
        model=model,
        max_price=max_price,
        zip_code=zip_code,
        page=page,
        limit=limit,
    )
