"""Phase 5 sanity checks: two ways a listing can quietly mislead the card.

1. Price per room. Shared flats are sometimes posted with the flat's room
   count and the price of ONE room ("4 rooms, 2,200"). The bedroom-count
   rule is right 342 of 347 times, so instead of more phrasing rules
   (decision of 2026-11-23) the card gets a check when a listing's price per
   room is far below the other listings in the same city: it may be a room in
   a shared flat. A check never hides a listing.

2. The form contradicts the text. Sites have a form (rooms, floor) and a free
   text. When the text clearly states a different room count or floor than the
   form, the card gets a check that quotes the words, so the user can see which
   one is right. Again a check, never a hide.

Both are deterministic: no AI, no network, no new data stored.
"""
from __future__ import annotations

import re
from statistics import median
from typing import Iterable, Optional

from .schema import Listing, SignalStatus

# A listing is flagged when its price per room is below this share of the
# city's median price per room. 0.55 is deliberately loose: a 4-room flat at
# 2,200 (550/room) against a city median of ~1,900/room is flagged; an honest
# cheap flat at 70% of the median is not.
PRICE_PER_ROOM_RATIO = 0.55
# Below this many comparable listings in a city there is no fair median.
MIN_COMPARABLES = 5

# "חדר" only as a whole word: "3 חדרי שינה" (bedrooms) and "2 חדרי רחצה"
# (bathrooms) are not the flat's room count, which includes the living room.
_ROOMS_RE = re.compile(r"(?<![\d.])(\d{1,2}(?:\.5)?)\s*(?:חדרים|חדר(?![א-ת])|חד['׳]|rooms?\b)", re.IGNORECASE)
_FLOOR_RE = re.compile(r"קומה\s*(-?\d{1,2})(?!\d)|(?<![\d.])(\d{1,2})(?:st|nd|rd|th)?\s+floor\b", re.IGNORECASE)


def _is_room_share(listing: Listing) -> bool:
    sig = listing.signals.get("roommate_listing")
    return bool(sig and sig.status == SignalStatus.CONFIRMED and sig.value is True)


def _price_per_room(listing: Listing) -> Optional[float]:
    if not listing.rooms or listing.rooms <= 0 or _is_room_share(listing):
        return None
    if listing.price.currency != "ILS":
        return None
    return listing.price.amount / listing.rooms


def price_per_room_outliers(listings: Iterable[Listing]) -> dict[str, tuple[float, float]]:
    """{listing id: (its price per room, the city's median)} for whole-place
    listings priced far below the others in their city.

    Needs the whole batch (a city median), so scoring.rank() adds this check;
    score_listing() on a single listing cannot."""
    by_city: dict[str, list[tuple[Listing, float]]] = {}
    for listing in listings:
        ppr = _price_per_room(listing)
        if ppr is not None:
            by_city.setdefault(listing.area.city.strip(), []).append((listing, ppr))
    out: dict[str, tuple[float, float]] = {}
    for rows in by_city.values():
        if len(rows) < MIN_COMPARABLES:
            continue
        mid = median(p for _, p in rows)
        for listing, ppr in rows:
            if ppr < PRICE_PER_ROOM_RATIO * mid:
                out[listing.id] = (round(ppr), round(mid))
    return out


def _distinct_numbers(pattern: re.Pattern, text: str) -> set[float]:
    """Every distinct number the pattern finds ("קומה 3 מתוך 5" yields 3: the
    building's height after מתוך/of is not matched by the floor pattern)."""
    return {float(next(g for g in m.groups() if g is not None)) for m in pattern.finditer(text)}


def form_text_conflicts(listing: Listing) -> list[tuple[str, float, float, str]]:
    """[(field, form value, text value, the words)] where the free text
    states exactly one value for rooms or floor and it differs from the
    form. Several different numbers in the text are ambiguous and ignored."""
    text = listing.raw_excerpt or ""
    if not text.strip():
        return []
    out: list[tuple[str, float, float, str]] = []
    if listing.rooms:
        rooms = _distinct_numbers(_ROOMS_RE, text)
        if len(rooms) == 1:
            said = next(iter(rooms))
            # 3 vs 3.5 is normal rounding in listings, not a contradiction.
            if abs(said - listing.rooms) > 0.5:
                m = _ROOMS_RE.search(text)
                out.append(("rooms", float(listing.rooms), said, m.group(0) if m else ""))
    if listing.floor is not None:
        # Negative floors in the text are parking or storage ("חניה בקומה -1"), not the flat.
        floors = {f for f in _distinct_numbers(_FLOOR_RE, text) if f >= 0}
        if len(floors) == 1:
            said = next(iter(floors))
            if said != listing.floor:
                m = _FLOOR_RE.search(text)
                out.append(("floor", float(listing.floor), said, m.group(0) if m else ""))
    return out
