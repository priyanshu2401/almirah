import json
import shutil
import tempfile
from datetime import date, timedelta
from io import BytesIO
from unittest import mock

from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
from PIL import Image
from rest_framework.test import APITestCase

from almirah.testing import LoggedIn

from items.models import Item

from . import engine, stylist, weather
from .models import Outfit

TEST_MEDIA = tempfile.mkdtemp()
TODAY = date(2026, 12, 7)

HOT = {"city": "Gurugram", "temp": 34, "feels_like": 36, "high": 37, "low": 26, "rain_chance": 10, "summary": "clear"}
COLD = {"city": "Gurugram", "temp": 9, "feels_like": 7, "high": 18, "low": 6, "rain_chance": 0, "summary": "foggy"}


def image():
    buf = BytesIO()
    Image.new("RGB", (10, 10), "navy").save(buf, format="PNG")
    return SimpleUploadedFile("x.png", buf.getvalue(), content_type="image/png")


def make(name, category, style="western", formality=2, colors=("black",), pattern="solid",
         fabric="cotton", seasons=(), last_worn=None, owner=None):
    return Item.objects.create(
        owner=owner,
        image=image(), name=name, category=category, style=style, formality=formality,
        colors=list(colors), pattern=pattern, fabric=fabric, seasons=list(seasons),
        last_worn=last_worn,
    )


@override_settings(MEDIA_ROOT=TEST_MEDIA)
class EngineTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(TEST_MEDIA, ignore_errors=True)
        super().tearDownClass()

    def build(self, occasion="casual", wx=HOT, exclude=frozenset()):
        climate = engine.climate_from(wx, TODAY)
        return engine.build_candidates(list(Item.objects.all()), occasion, climate, TODAY, exclude)

    def test_climate_bands(self):
        self.assertEqual(engine.climate_from(HOT, TODAY).feel, "hot")
        self.assertEqual(engine.climate_from(COLD, TODAY).feel, "cold")
        self.assertTrue(engine.climate_from({**HOT, "rain_chance": 70}, TODAY).rainy)
        # no weather: December in North India is cold
        self.assertEqual(engine.climate_from(None, TODAY).feel, "cold")

    def test_top_bottom_and_shoes(self):
        make("White shirt", "top", colors=["white"])
        make("Jeans", "bottom", colors=["denim blue"])
        make("Sneakers", "footwear", colors=["white"])
        [cand] = self.build()
        self.assertEqual({p.category for p in cand.pieces}, {"top", "bottom", "footwear"})

    def test_one_piece_outfit(self):
        make("Saree", "one_piece", style="ethnic", formality=5, colors=["maroon"])
        make("Juttis", "footwear", style="ethnic", formality=4, colors=["gold"])
        [cand] = self.build("festive")
        self.assertEqual([p.category for p in cand.pieces], ["one_piece", "footwear"])

    def test_wool_skipped_when_hot(self):
        make("Wool sweater", "top", fabric="wool", seasons=["winter"])
        make("Tee", "top")
        make("Chinos", "bottom", colors=["khaki"])
        names = {p.name for c in self.build() for p in c.pieces}
        self.assertNotIn("Wool sweater", names)

    def test_no_wool_when_warm(self):
        make("Wool sweater", "top", fabric="wool", seasons=["winter"])
        make("Tee", "top")
        make("Chinos", "bottom", colors=["khaki"])
        warm = {**HOT, "temp": 28, "feels_like": 28}
        tops = {c.pieces[0].name for c in self.build(wx=warm)}
        self.assertEqual(tops, {"Tee"})

    def test_no_shorts_when_cool(self):
        make("Tee", "top")
        make("Black shorts", "bottom", seasons=["summer", "monsoon"])
        make("Jeans", "bottom", colors=["denim"])
        mild = {**HOT, "temp": 20, "feels_like": 19, "low": 12}
        bottoms = {c.pieces[1].name for c in self.build(wx=mild)}
        self.assertEqual(bottoms, {"Jeans"})
        bottoms = {c.pieces[1].name for c in self.build(wx=HOT)}
        self.assertIn("Black shorts", bottoms)

    def test_layer_added_when_cold(self):
        make("Tee", "top")
        make("Chinos", "bottom", colors=["khaki"])
        make("Bomber", "outerwear", seasons=["winter"])
        [cand] = self.build(wx=COLD)
        self.assertIn("outerwear", {p.category for p in cand.pieces})
        [cand] = self.build(wx=HOT)
        self.assertNotIn("outerwear", {p.category for p in cand.pieces})

    def test_occasion_formality(self):
        make("Lounge tee", "top", formality=1)
        make("Office shirt", "top", formality=3)
        make("Trousers", "bottom", formality=3, colors=["grey"])
        tops = {c.pieces[0].name for c in self.build("office")}
        self.assertEqual(tops, {"Office shirt"})

    def test_worn_today_excluded_and_fresh_preferred(self):
        make("Worn today", "top", last_worn=TODAY)
        make("Worn yesterday", "top", last_worn=TODAY - timedelta(days=1))
        make("Never worn", "top")
        make("Jeans", "bottom", colors=["denim"])
        ranked = [c.pieces[0].name for c in self.build()]
        self.assertNotIn("Worn today", ranked)
        self.assertEqual(ranked[0], "Never worn")

    def test_colour_and_pattern_rules(self):
        top = make("Red top", "top", colors=["red"])
        green = make("Green pants", "bottom", colors=["green"], pattern="checked")
        black = make("Black pants", "bottom", colors=["black"])
        floral = make("Floral top", "top", colors=["pink"], pattern="floral")
        self.assertGreater(engine.colour_score([top, black]), engine.colour_score([top, green]))
        self.assertLess(engine.pattern_score([floral, green]), engine.pattern_score([floral, black]))

    def test_exclude_and_variety(self):
        t = make("Tee", "top")
        b = make("Jeans", "bottom", colors=["denim"])
        make("Chinos", "bottom", colors=["khaki"])
        exclude = frozenset({frozenset({t.id, b.id})})
        cands = self.build(exclude=exclude)
        self.assertEqual(len(cands), 1)
        self.assertEqual(cands[0].pieces[1].name, "Chinos")

    def test_disliked_combo_is_never_suggested(self):
        t = make("Tee", "top")
        j = make("Jeans", "bottom", colors=["denim"])
        make("Chinos", "bottom", colors=["khaki"])
        taste = engine.Taste.from_feedback([("dislike", [t.id, j.id], [t.id, j.id])])
        climate = engine.climate_from(HOT, TODAY)
        cands = engine.build_candidates(list(Item.objects.all()), "casual", climate, TODAY, taste=taste)
        self.assertEqual([c.pieces[1].name for c in cands], ["Chinos"])

    def test_liked_pairing_ranks_higher(self):
        t = make("Tee", "top")
        make("Jeans", "bottom", colors=["denim"])
        c = make("Chinos", "bottom", colors=["khaki"])
        climate = engine.climate_from(HOT, TODAY)
        liked = engine.Taste.from_feedback([("like", [t.id, c.id], [t.id, c.id])])
        disliked = engine.Taste.from_feedback([("dislike", [t.id, c.id], [])])
        items = list(Item.objects.all())
        top_liked = engine.build_candidates(items, "casual", climate, TODAY, taste=liked)[0]
        top_disliked = engine.build_candidates(items, "casual", climate, TODAY, taste=disliked)[0]
        self.assertEqual(top_liked.pieces[1].name, "Chinos")
        self.assertEqual(top_disliked.pieces[1].name, "Jeans")

    def test_taste_is_capped(self):
        taste = engine.Taste.from_feedback([("like", [1, 2], [1, 2])] * 10)
        self.assertEqual(taste.pairs[frozenset((1, 2))], 1.0)

    def test_missing_pieces(self):
        make("Tee", "top")
        self.assertEqual(engine.missing_pieces(list(Item.objects.all())), ["a bottom"])

    def test_fallback_reason_mentions_weather(self):
        make("Navy kurta", "top", style="ethnic", colors=["navy"])
        make("Jeans", "bottom", colors=["denim"], last_worn=TODAY - timedelta(days=3))
        [cand] = self.build()
        reason = engine.fallback_reason(cand, engine.climate_from(HOT, TODAY), "casual", TODAY)
        self.assertIn("36°", reason)
        self.assertIn("navy kurta", reason)


class WeatherTests(TestCase):
    SAMPLE = {
        "current": {"temperature_2m": 21.6, "apparent_temperature": 20.2, "weather_code": 45},
        "daily": {
            "temperature_2m_max": [24.1],
            "temperature_2m_min": [9.8],
            "precipitation_probability_max": [5],
            "weather_code": [3],
        },
    }

    def setUp(self):
        cache.clear()

    def test_parse(self):
        w = weather.parse(self.SAMPLE)
        self.assertEqual(
            w,
            {"city": "Gurugram", "temp": 22, "feels_like": 20, "high": 24, "low": 10,
             "rain_chance": 5, "summary": "foggy"},
        )

    def test_cached_and_failure_safe(self):
        with mock.patch.object(weather, "_fetch", return_value=self.SAMPLE) as fetch:
            weather.get_today()
            weather.get_today()
        self.assertEqual(fetch.call_count, 1)
        cache.clear()
        with mock.patch.object(weather, "_fetch", side_effect=OSError("offline")):
            self.assertIsNone(weather.get_today())


@override_settings(MEDIA_ROOT=TEST_MEDIA, AI_PROVIDER="gemini", GEMINI_API_KEY="k")
class StylistTests(TestCase):
    def setUp(self):
        for i in range(3):
            make(f"Top {i}", "top", colors=[["black", "white", "red"][i]])
            make(f"Bottom {i}", "bottom", colors=["denim"])
        climate = engine.climate_from(HOT, TODAY)
        self.climate = climate
        self.shortlist = engine.build_candidates(list(Item.objects.all()), "casual", climate, TODAY)

    def choose(self, reply):
        fake = (lambda p: reply) if not callable(reply) else reply
        with mock.patch.dict(stylist.PROVIDERS, {"gemini": fake}):
            return stylist.choose(self.shortlist, weather=HOT, climate=self.climate,
                                  occasion="casual", today=TODAY)

    def test_uses_ai_picks_and_reasons(self):
        reply = json.dumps({"picks": [
            {"option": "C", "reason": "Crisp and cool for 36°."},
            {"option": "A", "reason": "Easy neutrals."},
            {"option": "C", "reason": "duplicate, ignored"},
            {"option": "Z", "reason": "out of range, ignored"},
        ]})
        chosen = self.choose(reply)
        self.assertEqual(chosen[0][0], self.shortlist[2])
        self.assertEqual(chosen[0][1], "Crisp and cool for 36°.")
        self.assertEqual(chosen[1][0], self.shortlist[0])
        self.assertEqual(len(chosen), 3)  # topped up from the ranking

    def test_prompt_mentions_likes_and_dislikes(self):
        seen = {}

        def capture(prompt):
            seen["prompt"] = prompt
            return json.dumps({"picks": [{"option": "A", "reason": "Yes."}]})

        with mock.patch.dict(stylist.PROVIDERS, {"gemini": capture}):
            stylist.choose(self.shortlist, weather=HOT, climate=self.climate, occasion="casual",
                           today=TODAY, taste_notes={"like": ["Tee + Jeans"], "dislike": ["Kurta + Shorts"]})
        self.assertIn("liked: Tee + Jeans", seen["prompt"])
        self.assertIn("not for them: Kurta + Shorts", seen["prompt"])

    def test_falls_back_on_error(self):
        def boom(prompt):
            raise RuntimeError("quota")

        chosen = self.choose(boom)
        self.assertEqual(len(chosen), 3)
        self.assertTrue(all(reason for _, reason in chosen))

    @override_settings(GEMINI_API_KEY="")
    def test_no_ai_key_uses_engine(self):
        chosen = self.choose("never called")
        self.assertEqual(len(chosen), 3)
        cores = [c.core_ids for c, _ in chosen]
        self.assertEqual(len(set().union(*cores)), 6)  # no shared pieces


@override_settings(MEDIA_ROOT=TEST_MEDIA, AI_PROVIDER="none")
class OutfitApiTests(LoggedIn, APITestCase):
    def make(self, *args, **kwargs):
        return make(*args, owner=self.user, **kwargs)

    def setUp(self):
        super().setUp()
        cache.clear()
        patcher = mock.patch.object(weather, "_fetch", side_effect=OSError("offline"))
        patcher.start()
        self.addCleanup(patcher.stop)

    def closet(self):
        for i, c in enumerate(["black", "white", "navy"]):
            self.make(f"Tee {i}", "top", colors=[c])
        self.make("Jeans", "bottom", colors=["denim"])
        self.make("Chinos", "bottom", colors=["khaki"])
        self.make("Sneakers", "footwear", colors=["white"])

    def test_needs_more_clothes(self):
        self.make("Tee", "top")
        data = self.client.get("/api/outfits/today/").json()
        self.assertEqual(data["outfits"], [])
        self.assertEqual(data["message"], "Add a bottom to get outfit ideas.")

    def test_today_is_kept_for_the_day(self):
        self.closet()
        first = self.client.get("/api/outfits/today/?occasion=casual").json()
        self.assertEqual(len(first["outfits"]), 3)
        self.assertEqual(first["occasion"], "casual")
        self.assertIsNone(first["weather"])
        self.assertTrue(all(o["reason"] for o in first["outfits"]))
        again = self.client.get("/api/outfits/today/?occasion=casual").json()
        self.assertEqual([o["id"] for o in again["outfits"]], [o["id"] for o in first["outfits"]])

    def test_items_in_display_order(self):
        self.closet()
        outfit = self.client.get("/api/outfits/today/").json()["outfits"][0]
        self.assertEqual([i["category"] for i in outfit["items"]], ["top", "bottom", "footwear"])

    def test_show_others_avoids_repeats(self):
        self.closet()
        first = self.client.get("/api/outfits/today/").json()["outfits"]
        second = self.client.post("/api/outfits/today/", {"occasion": "casual"}, format="json").json()
        key = lambda o: frozenset(i["id"] for i in o["items"] if i["category"] != "footwear")
        self.assertFalse({key(o) for o in first} & {key(o) for o in second["outfits"]})
        self.assertTrue(second["outfits"])

    def test_wear_logs_every_piece(self):
        self.closet()
        outfit = self.client.get("/api/outfits/today/").json()["outfits"][0]
        res = self.client.post(f"/api/outfits/{outfit['id']}/wear/").json()
        self.assertEqual(res["status"], "worn")
        for item in Item.objects.filter(id__in=[i["id"] for i in outfit["items"]]):
            self.assertEqual(item.times_worn, 1)
            self.assertEqual(item.last_worn, timezone.localdate())
        # wearing again the same day doesn't double count
        self.client.post(f"/api/outfits/{outfit['id']}/wear/")
        self.assertEqual(Item.objects.get(id=outfit["items"][0]["id"]).times_worn, 1)

    def test_feedback_endpoint(self):
        self.closet()
        outfit = self.client.get("/api/outfits/today/").json()["outfits"][0]
        url = f"/api/outfits/{outfit['id']}/feedback/"
        self.assertEqual(self.client.post(url, {"value": "like"}, format="json").json()["feedback"], "like")
        self.assertEqual(self.client.post(url, {"value": ""}, format="json").json()["feedback"], "")
        self.assertEqual(self.client.post(url, {"value": "love"}, format="json").status_code, 400)

    def test_disliked_look_not_suggested_again(self):
        self.closet()
        first = self.client.get("/api/outfits/today/").json()["outfits"][0]
        self.client.post(f"/api/outfits/{first['id']}/feedback/", {"value": "dislike"}, format="json")
        core = lambda o: frozenset(i["id"] for i in o["items"] if i["category"] in ("top", "bottom"))
        disliked = core(first)
        for _ in range(3):  # every later round of ideas skips it
            res = self.client.post("/api/outfits/today/", {"occasion": "casual"}, format="json").json()
            self.assertNotIn(disliked, {core(o) for o in res["outfits"]})

    def test_deleted_item_refreshes_outfits(self):
        self.closet()
        first = self.client.get("/api/outfits/today/").json()["outfits"]
        Item.objects.get(id=first[0]["items"][0]["id"]).delete()
        again = self.client.get("/api/outfits/today/").json()["outfits"]
        self.assertNotEqual({o["id"] for o in again} & {first[0]["id"]}, {first[0]["id"]})
        self.assertTrue(again)
        self.assertEqual(Outfit.objects.filter(id=first[0]["id"]).count(), 1)
