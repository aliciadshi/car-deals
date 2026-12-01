"""Cross-sectional asking-price estimates, not a forecast of a car's resale value."""

import math
from statistics import median


def depreciation_data(car: dict, listings: list[dict], current_year: int) -> dict:
    groups: dict[int, list[float]] = {}
    seen = {car.get("vin")}
    for item in listings:
        vin = item.get("vin")
        if not vin or vin in seen:
            continue
        if any(str(item.get(key) or "").strip().casefold() !=
               str(car.get(key) or "").strip().casefold() for key in ("make", "model")):
            continue
        if car.get("trim") and str(item.get("trim") or "").strip().casefold() != str(car["trim"]).strip().casefold():
            continue
        try:
            year = float(item.get("year"))
            price = float(item.get("price"))
            if not year.is_integer() or not 1900 <= year <= current_year:
                continue
            if not math.isfinite(price) or price <= 0:
                continue
        except (ValueError, TypeError, OverflowError):
            continue
        seen.add(vin)
        groups.setdefault(current_year - int(year), []).append(price)

    warnings = [
        "Based on sampled asking prices, not completed sales or a resale forecast; "
        "mileage, condition and model-generation differences are not adjusted."
    ]
    if not groups:
        warnings.append("No usable comparable listings were found.")
    elif len(groups) < 2:
        warnings.append("Only one vehicle age is represented; an age trend cannot be inferred.")
    return {
        "vin": car["vin"], "currency": "USD", "estimated": True,
        "method": "median_comparable_asking_price", "as_of_year": current_year,
        "sample_size": sum(map(len, groups.values())),
        "points": [
            {"age": age, "value": round(median(groups[age]), 2) if age in groups else None,
             "sample_size": len(groups.get(age, []))}
            for age in range(max(5, max(groups, default=0)) + 1)
        ],
        "warnings": warnings,
    }
