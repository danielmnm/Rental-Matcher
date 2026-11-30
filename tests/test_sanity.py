"""Phase 5 sanity checks: price per room and the form contradicting the text.
Both add a check to the card and never hide a listing."""
from datetime import datetime, timezone

from rental_matcher.sanity import form_text_conflicts, price_per_room_outliers
from rental_matcher.schema import Area, Listing, Price, Signal, SignalStatus, Source
from rental_matcher.scoring import PreferenceSet, rank, score_listing

PULLED = datetime(2026, 11, 29, tzinfo=timezone.utc)


def L(i, price, rooms=None, floor=None, text=None, city="Example City", room_share=None):
    signals = {}
    if room_share is not None:
        signals["roommate_listing"] = Signal(status=SignalStatus.CONFIRMED, value=room_share)
    return Listing(id=f"s:{i}", source=Source.YAD2, source_listing_id=str(i), area=Area(city=city),
                   price=Price(amount=price), rooms=rooms, floor=floor, raw_excerpt=text, pulled_at=PULLED, signals=signals)


def _city(extra):
    base = [L(i, 5200 + 100 * i, rooms=3) for i in range(5)]  # ~1,800 per room
    return base + extra


# ---------- price per room ----------

def test_cheap_whole_place_is_flagged_with_city_median():
    out = price_per_room_outliers(_city([L(9, 2200, rooms=4)]))  # 550 per room
    assert "s:9" in out
    ppr, mid = out["s:9"]
    assert ppr == 550 and 1700 < mid < 1900


def test_honest_cheap_flat_is_not_flagged():
    assert "s:9" not in price_per_room_outliers(_city([L(9, 3900, rooms=3)]))  # 1,300/room, ~72% of median


def test_confirmed_room_share_is_never_flagged():
    assert price_per_room_outliers(_city([L(9, 2200, rooms=4, room_share=True)])) == {}


def test_too_few_comparables_means_no_flag():
    assert price_per_room_outliers([L(1, 5400, rooms=3), L(2, 2200, rooms=4)]) == {}


def test_cities_are_compared_separately():
    other = [L(20 + i, 2400, rooms=3, city="Cheaper City") for i in range(5)]
    assert price_per_room_outliers(_city(other)) == {}


def test_listing_without_rooms_is_skipped():
    assert price_per_room_outliers(_city([L(9, 900)])) == {}


# ---------- the form contradicts the text ----------

def test_rooms_conflict_quotes_the_words():
    [(field, form, said, words)] = form_text_conflicts(L(1, 5000, rooms=4, text="דירת 3 חדרים מוארת"))
    assert (field, form, said) == ("rooms", 4.0, 3.0) and "3 חדרים" in words


def test_half_rooms_and_matching_text_are_fine():
    assert form_text_conflicts(L(1, 5000, rooms=3.5, text="3.5 חדרים, משופצת")) == []


def test_several_room_numbers_are_ambiguous_and_ignored():
    assert form_text_conflicts(L(1, 5000, rooms=4, text="3 חדרים, אפשר להפוך ל-4 חדרים")) == []


def test_bedrooms_and_bathrooms_are_not_the_room_count():
    assert form_text_conflicts(L(1, 5000, rooms=4, text="4 חדרים, 3 חדרי שינה, 2 חדרי רחצה")) == []
    assert form_text_conflicts(L(1, 5000, rooms=4, text="3 חדרי שינה ומרפסת")) == []


def test_half_room_rounding_is_not_a_conflict():
    assert form_text_conflicts(L(1, 5000, rooms=3.5, text="דירת 3 חדרים")) == []


def test_parking_floor_is_not_the_flat_floor():
    assert form_text_conflicts(L(1, 5000, floor=4, text="חניה בקומה -1")) == []


def test_floor_conflict_and_building_height_is_not_the_floor():
    assert form_text_conflicts(L(1, 5000, floor=3, text="קומה 3 מתוך 5")) == []
    [(field, form, said, _)] = form_text_conflicts(L(1, 5000, floor=5, text="בקומה 2, נוף פתוח"))
    assert (field, form, said) == ("floor", 5.0, 2.0)


def test_english_text_is_read_too():
    [(field, _, said, _)] = form_text_conflicts(L(1, 5000, rooms=2, text="Bright 3 rooms flat"))
    assert field == "rooms" and said == 3.0


def test_no_text_no_conflict():
    assert form_text_conflicts(L(1, 5000, rooms=3)) == []


# ---------- on the card: a check, never a hide ----------

from pathlib import Path
PREFS = PreferenceSet.load(Path(__file__).resolve().parent.parent / "preferences" / "example.json")


def test_card_gets_a_check_and_is_not_hidden():
    s = score_listing(L(1, 5000, rooms=4, text="דירת 3 חדרים"), PREFS)
    assert not s.excluded
    assert any(n.name == "sanity:rooms" and n.kind == "check" for n in s.notes)
    assert any("rooms" in c for c in s.checks)


def test_rank_adds_the_price_per_room_check():
    ranked = {s.listing_id: s for s in rank(_city([L(9, 2200, rooms=4)]), PREFS)}
    s = ranked["s:9"]
    assert not s.excluded
    assert any(n.name == "sanity:price_per_room" for n in s.notes)
    assert not any(n.name == "sanity:price_per_room" for n in ranked["s:0"].notes)
