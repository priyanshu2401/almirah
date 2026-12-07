import shutil
import tempfile
from datetime import date, timedelta
from io import BytesIO
from unittest import mock
from urllib.parse import parse_qs, urlparse

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
from PIL import Image
from rest_framework.test import APITestCase

from almirah.testing import LoggedIn
from items.models import Item
from outfits import weather

from . import gaps

TEST_MEDIA = tempfile.mkdtemp()


def image():
    buf = BytesIO()
    Image.new("RGB", (10, 10), "navy").save(buf, format="PNG")
    return SimpleUploadedFile("x.png", buf.getvalue(), content_type="image/png")


def make(owner, name, category, style="western", formality=2, colors=("black",), seasons=(), **extra):
    return Item.objects.create(
        owner=owner, image=image(), name=name, category=category, style=style, formality=formality,
        colors=list(colors), pattern="solid", fabric="cotton", seasons=list(seasons), **extra,
    )


class FakeOpenMeteo:
    """Stands in for Open-Meteo: knows Goa, gives every day the same weather."""

    def __init__(self, high=31, low=24, rain=10):
        self.high, self.low, self.rain = high, low, rain
        self.calls = []

    def __call__(self, url, params):
        self.calls.append((url, params))
        if "geocoding" in url:
            if params["name"].lower() == "goa":
                return {"results": [{"name": "Goa", "admin1": "Goa", "country": "India",
                                     "latitude": 15.3, "longitude": 74.1}]}
            return {}
        start, end = date.fromisoformat(params["start_date"]), date.fromisoformat(params["end_date"])
        days = [(start + timedelta(days=i)).isoformat() for i in range((end - start).days + 1)]
        daily = {"time": days, "temperature_2m_max": [self.high] * len(days),
                 "temperature_2m_min": [self.low] * len(days), "weather_code": [1] * len(days)}
        if "archive" in url:
            daily["precipitation_sum"] = [0] * len(days)
        else:
            daily["precipitation_probability_max"] = [self.rain] * len(days)
        return {"daily": daily}


class DailyWeatherTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_forecast_then_typical(self):
        fake = FakeOpenMeteo()
        today = timezone.localdate()
        place = {"name": "Goa", "lat": 15.3, "lon": 74.1}
        with mock.patch.object(weather, "_get_json", fake):
            days = weather.daily(place, today + timedelta(days=14), today + timedelta(days=17))
        self.assertEqual(len(days), 4)
        sources = [days[(today + timedelta(days=d)).isoformat()]["source"] for d in (14, 15, 16, 17)]
        self.assertEqual(sources, ["forecast", "forecast", "typical", "typical"])
        archive_params = [p for u, p in fake.calls if "archive" in u][0]
        self.assertEqual(archive_params["start_date"], (today + timedelta(days=16)).replace(year=today.year - 1).isoformat()
                         if not ((today + timedelta(days=16)).month == 2 and (today + timedelta(days=16)).day == 29)
                         else archive_params["start_date"])
        one = days[(today + timedelta(days=14)).isoformat()]
        self.assertEqual((one["high"], one["low"], one["temp"]), (31, 24, 29))  # daytime feel

    def test_geocode_label_and_unknown(self):
        with mock.patch.object(weather, "_get_json", FakeOpenMeteo()):
            self.assertEqual(weather.geocode("Goa")["label"], "Goa, India")
            self.assertIsNone(weather.geocode("Atlantis"))


@override_settings(MEDIA_ROOT=TEST_MEDIA, AI_PROVIDER="none", BG_REMOVAL=False)
class PlanApiTests(LoggedIn, APITestCase):
    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(TEST_MEDIA, ignore_errors=True)
        super().tearDownClass()

    def setUp(self):
        super().setUp()
        cache.clear()
        self.fake = FakeOpenMeteo()
        patcher = mock.patch.object(weather, "_get_json", self.fake)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.today = timezone.localdate()

    def closet(self):
        u = self.user
        self.tees = [make(u, f"Tee {c}", "top", colors=[c]) for c in ("black", "white", "grey", "navy")]
        self.jeans = make(u, "Jeans", "bottom", colors=["denim"])
        self.chinos = make(u, "Chinos", "bottom", colors=["khaki"])
        self.sneakers = make(u, "Sneakers", "footwear", colors=["white"])
        self.kurta = make(u, "Silk kurta", "top", style="ethnic", formality=5, colors=["maroon"])
        self.churidar = make(u, "Churidar", "bottom", style="ethnic", formality=4, colors=["white"])
        self.juttis = make(u, "Juttis", "footwear", style="ethnic", formality=4, colors=["gold"])

    # ---------- events ----------

    def new_event(self, **data):
        payload = {"title": "Riya's wedding", "date": (self.today + timedelta(days=3)).isoformat(),
                   "occasion": "festive", **data}
        return self.client.post("/api/events/", payload, format="json")

    def test_event_place_lookup(self):
        home = self.new_event()
        self.assertEqual(home.status_code, 201, home.content)
        self.assertEqual(home.json()["place"], "")
        goa = self.new_event(place="goa")
        self.assertEqual(goa.json()["place"], "Goa, India")
        missing = self.new_event(place="Atlantis")
        self.assertEqual(missing.status_code, 400)
        self.assertIn("Couldn't find", missing.json()["place"][0])

    def test_event_validation(self):
        self.assertEqual(self.new_event(date=(self.today - timedelta(days=1)).isoformat()).status_code, 400)
        self.assertEqual(self.new_event(occasion="party").status_code, 400)
        self.assertEqual(self.new_event(title="  ").status_code, 400)

    def test_event_options_choose_and_wear(self):
        self.closet()
        event = self.new_event().json()
        res = self.client.post(f"/api/events/{event['id']}/options/").json()
        self.assertEqual(res["weather"]["source"], "forecast")
        self.assertTrue(res["options"])
        first = res["options"][0]
        names = {i["name"] for i in first["items"]}
        self.assertIn("Silk kurta", names)  # festive: ethnic and dressy
        self.assertIn("Juttis", names)
        chosen = self.client.post(f"/api/events/{event['id']}/choose/",
                                  {"item_ids": first["item_ids"], "reason": first["reason"]}, format="json").json()
        self.assertEqual({i["name"] for i in chosen["items"]}, names)
        self.client.post(f"/api/events/{event['id']}/wear/")
        self.assertEqual(Item.objects.get(id=self.kurta.id).last_worn, self.today)

    def test_cannot_choose_someone_elses_clothes(self):
        other = get_user_model().objects.create_user("x@example.com", "x@example.com", "pw-123456789")
        theirs = make(other, "Their shirt", "top")
        event = self.new_event().json()
        res = self.client.post(f"/api/events/{event['id']}/choose/", {"item_ids": [theirs.id]}, format="json")
        self.assertEqual(res.status_code, 400)

    def test_upcoming_and_date_filters(self):
        self.new_event(date=self.today.isoformat(), title="Today thing")
        self.new_event()
        self.assertEqual(len(self.client.get("/api/events/?upcoming=1").json()), 2)
        today = self.client.get(f"/api/events/?date={self.today.isoformat()}").json()
        self.assertEqual([e["title"] for e in today], ["Today thing"])

    # ---------- trips ----------

    def new_trip(self, occasions, **data):
        payload = {"place": "Goa", "start_date": (self.today + timedelta(days=2)).isoformat(),
                   "occasions": occasions, **data}
        return self.client.post("/api/trips/", payload, format="json")

    def test_trip_plan_packs_light(self):
        self.closet()
        res = self.new_trip(["casual"] * 4)
        self.assertEqual(res.status_code, 201, res.content)
        trip = res.json()
        self.assertEqual(trip["place"], "Goa, India")
        self.assertEqual(len(trip["days"]), 4)
        tops = [next(i["name"] for i in d["items"] if i["category"] == "top") for d in trip["days"]]
        self.assertEqual(len(set(tops)), 4)  # a different top every day
        packing = trip["packing"]
        shoes = [p for p in packing if p["item"]["category"] == "footwear"]
        self.assertEqual(len(shoes), 1)  # one pair of shoes for the whole trip
        self.assertEqual(shoes[0]["days"], 4)
        bottoms = [p for p in packing if p["item"]["category"] == "bottom"]
        self.assertLessEqual(len(bottoms), 2)
        self.assertEqual(sum(p["days"] for p in packing if p["item"]["category"] == "top"), 4)

    def test_trip_festive_day_and_packing_ticks(self):
        self.closet()
        trip = self.new_trip(["casual", "festive", "casual"]).json()
        festive = trip["days"][1]
        self.assertIn("Silk kurta", {i["name"] for i in festive["items"]})
        ids = [p["item"]["id"] for p in trip["packing"]][:2]
        res = self.client.patch(f"/api/trips/{trip['id']}/", {"packed": ids + [999999]}, format="json").json()
        ticked = [p["item"]["id"] for p in res["packing"] if p["packed"]]
        self.assertEqual(sorted(ticked), sorted(ids))  # unknown ids ignored

    def test_trip_notes_for_cold_and_missing_outfits(self):
        self.fake.high, self.fake.low = 14, 4
        make(self.user, "Tee", "top")
        make(self.user, "Jeans", "bottom", colors=["denim"])
        trip = self.new_trip(["casual", "festive"]).json()
        notes = " ".join(trip["notes"])
        self.assertIn("warm layer", notes)
        self.assertIn("festive", notes)
        self.assertEqual(trip["days"][1]["items"], [])

    def test_trip_validation(self):
        self.assertEqual(self.new_trip([]).status_code, 400)
        self.assertEqual(self.new_trip(["casual"] * 15).status_code, 400)
        self.assertEqual(self.new_trip(["casual"], place="Atlantis").status_code, 400)

    def test_replan_uses_new_clothes(self):
        make(self.user, "Tee", "top")
        make(self.user, "Jeans", "bottom", colors=["denim"])
        trip = self.new_trip(["casual"]).json()
        self.assertNotIn("footwear", {i["category"] for i in trip["days"][0]["items"]})
        make(self.user, "Sneakers", "footwear", colors=["white"])
        again = self.client.post(f"/api/trips/{trip['id']}/replan/").json()
        self.assertIn("footwear", {i["category"] for i in again["days"][0]["items"]})

    def test_plans_are_private(self):
        other = get_user_model().objects.create_user("x@example.com", "x@example.com", "pw-123456789")
        self.new_event()
        self.client.force_login(other)
        self.assertEqual(self.client.get("/api/events/").json(), [])
        self.assertEqual(self.client.get("/api/trips/").json(), [])


@override_settings(MEDIA_ROOT=TEST_MEDIA, AI_PROVIDER="none", BG_REMOVAL=False)
class InsightTests(LoggedIn, APITestCase):
    def test_suggests_the_missing_bottom(self):
        make(self.user, "Black tee", "top")
        make(self.user, "White shirt", "top", formality=3, colors=["white"])
        data = self.client.get("/api/insights/").json()
        self.assertEqual({c["occasion"]: c["outfits"] for c in data["coverage"]}["casual"], 0)
        first = data["suggestions"][0]
        self.assertEqual(first["category"], "bottom")
        self.assertIn("Goes with 2 tops you own", first["why"])

    def test_shoes_gap_for_festive(self):
        make(self.user, "Silk kurta", "top", style="ethnic", formality=5, colors=["maroon"])
        make(self.user, "Churidar", "bottom", style="ethnic", formality=4, colors=["white"])
        make(self.user, "Sneakers", "footwear", colors=["white"])
        data = self.client.get("/api/insights/").json()
        names = [s["name"] for s in data["suggestions"]]
        self.assertIn("Juttis", names)
        juttis = next(s for s in data["suggestions"] if s["name"] == "Juttis")
        self.assertIn("no shoes that suit them", juttis["why"])

    def test_does_not_suggest_what_you_own(self):
        make(self.user, "White shirt", "top", formality=3, colors=["white"], subcategory="shirt")
        make(self.user, "Blue jeans", "bottom", colors=["denim blue"], subcategory="jeans")
        names = [s["name"] for s in self.client.get("/api/insights/").json()["suggestions"]]
        self.assertNotIn("White shirt", names)
        self.assertNotIn("Blue jeans", names)

    def test_layer_makes_outfits_cold_ready(self):
        make(self.user, "Tee", "top")
        make(self.user, "Jeans", "bottom", colors=["denim"])
        suggestions = self.client.get("/api/insights/").json()["suggestions"]
        jacket = next((s for s in suggestions if s["category"] == "outerwear"), None)
        self.assertIsNotNone(jacket)
        self.assertIn("cold days", jacket["why"])

    def test_one_suggestion_per_kind_and_shoes_when_none(self):
        make(self.user, "Tee", "top")
        make(self.user, "Jeans", "bottom", colors=["denim"])
        suggestions = self.client.get("/api/insights/").json()["suggestions"]
        kinds = [s["category"] for s in suggestions]
        self.assertEqual(len(kinds), len(set(kinds)))
        shoes = next(s for s in suggestions if s["category"] == "footwear")
        self.assertIn("no shoes in your almirah yet", shoes["why"])

    def test_forgotten_pieces(self):
        today = timezone.localdate()
        make(self.user, "Old kurta", "top", last_worn=today - timedelta(days=45))
        make(self.user, "Recent tee", "top", last_worn=today - timedelta(days=3))
        make(self.user, "Brand new", "top")  # added today, never worn: not forgotten yet
        data = self.client.get("/api/insights/").json()
        self.assertEqual([f["item"]["name"] for f in data["forgotten"]], ["Old kurta"])
        self.assertEqual(data["forgotten"][0]["days"], 45)

    def test_count_outfits_rules(self):
        u = self.user
        t = make(u, "Floral top", "top", colors=["pink"])
        t.pattern = "floral"
        t.save()
        b = make(u, "Checked pants", "bottom", colors=["green"])
        b.pattern = "checked"
        b.save()
        self.assertEqual(gaps.count_outfits([t, b])["casual"], 0)  # two patterns clash
