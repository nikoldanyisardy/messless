"""
MessLess Pricing Logic for Cleaning Bookings
"""

BASE_PRICES = {
    "STANDARD": 30,
    "DEEP": 50,
    "KITCHEN": 25,
    "BATHROOM": 25,
}

EXTRA_ROOM_PRICE = 5      # per extra room beyond 1
EXTRA_BATHROOM_PRICE = 5  # per extra bathroom beyond 1
EMERGENCY_SURCHARGE = 15


def calculate_price(service_type: str, rooms: int, bathrooms: int, emergency: bool = False) -> float:
    base = BASE_PRICES.get(service_type, 30)
    price = base
    price += max(0, rooms - 1) * EXTRA_ROOM_PRICE
    price += max(0, bathrooms - 1) * EXTRA_BATHROOM_PRICE
    if emergency:
        price += EMERGENCY_SURCHARGE
    return float(price)


def price_breakdown(service_type: str, rooms: int, bathrooms: int, emergency: bool = False) -> dict:
    base = BASE_PRICES.get(service_type, 30)
    extra_rooms = max(0, rooms - 1) * EXTRA_ROOM_PRICE
    extra_baths = max(0, bathrooms - 1) * EXTRA_BATHROOM_PRICE
    emerg = EMERGENCY_SURCHARGE if emergency else 0
    total = base + extra_rooms + extra_baths + emerg

    breakdown = [
        {"label": f"{service_type.capitalize()} clean (base)", "amount": base},
    ]
    if extra_rooms > 0:
        breakdown.append({"label": f"{rooms - 1} extra room(s) × €5", "amount": extra_rooms})
    if extra_baths > 0:
        breakdown.append({"label": f"{bathrooms - 1} extra bathroom(s) × €5", "amount": extra_baths})
    if emerg > 0:
        breakdown.append({"label": "Same-day emergency surcharge", "amount": emerg})

    return {"breakdown": breakdown, "total": total}
