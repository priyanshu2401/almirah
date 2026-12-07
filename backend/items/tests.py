import json
import shutil
import tempfile
from io import BytesIO
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, override_settings
from PIL import Image
from rest_framework.test import APITestCase

from almirah.testing import LoggedIn

from . import cutout, tagging
from .models import Item

TEST_MEDIA = tempfile.mkdtemp()

KURTA_TAGS = {
    "is_clothing": True,
    "name": "Navy cotton kurta",
    "category": "top",
    "subcategory": "Kurta",
    "style": "ethnic",
    "colors": ["Navy", "white", "gold", "red"],
    "pattern": "Solid",
    "fabric": "cotton",
    "formality": 2,
    "seasons": ["summer", "monsoon", "summer"],
}


def make_image(name="shirt.png", size=(20, 20)):
    buf = BytesIO()
    Image.new("RGB", size, "navy").save(buf, format="PNG")
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/png")


def fake_provider(payload):
    return lambda image, mime: json.dumps(payload)


@override_settings(MEDIA_ROOT=TEST_MEDIA, AI_PROVIDER="none", BG_REMOVAL=False)
class ItemApiTests(LoggedIn, APITestCase):
    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(TEST_MEDIA, ignore_errors=True)
        super().tearDownClass()

    def test_health(self):
        res = self.client.get("/api/health/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["status"], "ok")

    def test_upload_and_list(self):
        res = self.client.post(
            "/api/items/",
            {"image": make_image(), "name": "Navy kurta", "category": "top", "style": "ethnic"},
            format="multipart",
        )
        self.assertEqual(res.status_code, 201, res.content)
        self.assertEqual(res.json()["ai_status"], "off")
        self.assertTrue(res.json()["image"].startswith("/media/items/"))
        res = self.client.get("/api/items/?style=ethnic")
        self.assertEqual(res.json()["count"], 1)
        res = self.client.get("/api/items/?style=western")
        self.assertEqual(res.json()["count"], 0)

    def test_wore_increments(self):
        item = Item.objects.create(image=make_image(), name="Jeans", category="bottom", owner=self.user)
        res = self.client.post(f"/api/items/{item.id}/wore/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["times_worn"], 1)
        self.assertIsNotNone(res.json()["last_worn"])

    def test_formality_range(self):
        res = self.client.post(
            "/api/items/", {"image": make_image(), "formality": 9}, format="multipart"
        )
        self.assertEqual(res.status_code, 400)


@override_settings(
    MEDIA_ROOT=TEST_MEDIA, AI_PROVIDER="gemini", GEMINI_API_KEY="test-key", BG_REMOVAL=False
)
class TaggingApiTests(LoggedIn, APITestCase):
    def upload(self, **fields):
        return self.client.post(
            "/api/items/", {"image": make_image(), **fields}, format="multipart"
        )

    def test_upload_fills_tags(self):
        with mock.patch.dict(tagging.PROVIDERS, {"gemini": fake_provider(KURTA_TAGS)}):
            res = self.upload()
        self.assertEqual(res.status_code, 201, res.content)
        data = res.json()
        self.assertEqual(data["ai_status"], "done")
        self.assertEqual(data["name"], "Navy cotton kurta")
        self.assertEqual(data["subcategory"], "kurta")
        self.assertEqual(data["style"], "ethnic")
        self.assertEqual(data["colors"], ["navy", "white", "gold"])  # max 3, lowercase
        self.assertEqual(data["seasons"], ["summer", "monsoon"])  # de-duplicated
        self.assertEqual(data["formality"], 2)

    def test_user_choices_win(self):
        with mock.patch.dict(tagging.PROVIDERS, {"gemini": fake_provider(KURTA_TAGS)}):
            res = self.upload(name="Diwali kurta", style="fusion")
        data = res.json()
        self.assertEqual(data["name"], "Diwali kurta")
        self.assertEqual(data["style"], "fusion")
        self.assertEqual(data["category"], "top")

    def test_retag_overwrite(self):
        with mock.patch.dict(tagging.PROVIDERS, {"gemini": fake_provider(KURTA_TAGS)}):
            item_id = self.upload(style="fusion").json()["id"]
            res = self.client.post(f"/api/items/{item_id}/retag/", {"overwrite": True}, format="json")
        self.assertEqual(res.json()["style"], "ethnic")

    def test_failure_keeps_item(self):
        def boom(image, mime):
            raise RuntimeError("quota exceeded")

        with mock.patch.dict(tagging.PROVIDERS, {"gemini": boom}):
            res = self.upload(name="Mystery top")
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.json()["ai_status"], "failed")
        self.assertIn("quota exceeded", res.json()["ai_error"])
        self.assertEqual(Item.objects.count(), 1)

    def test_bad_json_is_failure(self):
        with mock.patch.dict(tagging.PROVIDERS, {"gemini": lambda i, m: '{"oops": 1}'}):
            res = self.upload()
        self.assertEqual(res.json()["ai_status"], "failed")

    def test_not_clothing(self):
        payload = {**KURTA_TAGS, "is_clothing": False}
        with mock.patch.dict(tagging.PROVIDERS, {"gemini": fake_provider(payload)}):
            res = self.upload()
        self.assertEqual(res.json()["ai_status"], "not_clothing")
        self.assertEqual(res.json()["name"], "")

    @override_settings(GEMINI_API_KEY="")
    def test_no_key_means_off(self):
        res = self.upload()
        self.assertEqual(res.json()["ai_status"], "off")


class PrepareImageTests(SimpleTestCase):
    def test_resizes_large_photos(self):
        data, mime = tagging.prepare_image(make_image(size=(4000, 3000)))
        self.assertEqual(mime, "image/jpeg")
        self.assertEqual(max(Image.open(BytesIO(data)).size), tagging.MAX_SIDE)

    def test_rejects_non_images(self):
        with self.assertRaises(tagging.TaggingError):
            tagging.prepare_image(BytesIO(b"not an image"))


def fake_remove(img):
    """Stand-in for the rembg model: keeps a centred rectangle, clears the rest."""
    out = img.convert("RGBA")
    w, h = out.size
    mask = Image.new("L", out.size, 0)
    mask.paste(255, (w // 4, h // 4, 3 * w // 4, 3 * h // 4))
    out.putalpha(mask)
    return out


@override_settings(MEDIA_ROOT=TEST_MEDIA, AI_PROVIDER="none", BG_REMOVAL=True)
class CutoutTests(LoggedIn, APITestCase):
    def upload(self):
        return self.client.post(
            "/api/items/", {"image": make_image(size=(400, 600))}, format="multipart"
        )

    def test_upload_makes_cropped_transparent_cutout(self):
        with mock.patch.object(cutout, "_remove", fake_remove):
            data = self.upload().json()
        self.assertEqual(data["bg_status"], "done")
        self.assertTrue(data["image"].endswith(".webp"))  # display = cut-out
        self.assertTrue(data["original_image"].endswith(".png"))
        item = Item.objects.get()
        with item.cutout.open("rb") as f:
            img = Image.open(f)
            img.load()
        self.assertEqual(img.mode, "RGBA")
        # cropped to the 200x300 garment plus 4% padding
        self.assertEqual(img.size, (216, 324))

    def test_show_original_switch(self):
        with mock.patch.object(cutout, "_remove", fake_remove):
            item_id = self.upload().json()["id"]
        res = self.client.patch(f"/api/items/{item_id}/", {"show_original": True}, format="json")
        self.assertTrue(res.json()["image"].endswith(".png"))

    def test_empty_mask_is_failure(self):
        def nothing(img):
            out = img.convert("RGBA")
            out.putalpha(0)
            return out

        with mock.patch.object(cutout, "_remove", nothing):
            data = self.upload().json()
        self.assertEqual(data["bg_status"], "failed")
        self.assertTrue(data["image"].endswith(".png"))  # falls back to the original
        self.assertIsNone(data["cutout_image"])

    def test_model_crash_keeps_item(self):
        def crash(img):
            raise RuntimeError("model file missing")

        with mock.patch.object(cutout, "_remove", crash):
            res = self.upload()
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.json()["bg_status"], "failed")

    def test_remove_background_endpoint_for_old_items(self):
        with override_settings(BG_REMOVAL=False):
            item_id = self.upload().json()["id"]
        with mock.patch.object(cutout, "_remove", fake_remove):
            res = self.client.post(f"/api/items/{item_id}/remove-background/")
        self.assertEqual(res.json()["bg_status"], "done")

    def test_tagging_sees_cutout_on_white(self):
        seen = {}

        def capture(image, mime):
            seen["img"] = Image.open(BytesIO(image))
            return json.dumps(KURTA_TAGS)

        with override_settings(AI_PROVIDER="gemini", GEMINI_API_KEY="k"), mock.patch.object(
            cutout, "_remove", fake_remove
        ), mock.patch.dict(tagging.PROVIDERS, {"gemini": capture}):
            self.upload()
        # transparent corners become white (allowing for JPEG rounding)
        self.assertTrue(all(c >= 248 for c in seen["img"].getpixel((0, 0))))

    def test_delete_removes_files(self):
        with mock.patch.object(cutout, "_remove", fake_remove):
            item_id = self.upload().json()["id"]
        item = Item.objects.get(pk=item_id)
        paths = [item.image.path, item.cutout.path]
        self.client.delete(f"/api/items/{item_id}/")
        import os

        self.assertFalse(any(os.path.exists(p) for p in paths))


class RetryTests(SimpleTestCase):
    def flaky(self, failures, error="503 UNAVAILABLE: high demand"):
        calls = {"n": 0}

        def fn(*args):
            calls["n"] += 1
            if calls["n"] <= failures:
                raise RuntimeError(error)
            return "ok"

        return fn, calls

    def test_retries_busy_provider(self):
        fn, calls = self.flaky(2)
        slept = []
        self.assertEqual(tagging.call_with_retry(fn, sleep=slept.append), "ok")
        self.assertEqual(calls["n"], 3)
        self.assertEqual(slept, [2, 5])

    def test_gives_up_after_three_tries(self):
        fn, calls = self.flaky(5)
        with self.assertRaises(RuntimeError):
            tagging.call_with_retry(fn, sleep=lambda s: None)
        self.assertEqual(calls["n"], 3)

    def test_no_retry_for_real_errors(self):
        fn, calls = self.flaky(1, error="400 API key not valid")
        with self.assertRaises(RuntimeError):
            tagging.call_with_retry(fn, sleep=lambda s: None)
        self.assertEqual(calls["n"], 1)

    @override_settings(AI_PROVIDER="gemini", GEMINI_API_KEY="k")
    def test_tagging_survives_a_busy_moment(self):
        fn, calls = self.flaky(1)
        ok = lambda image, mime: json.dumps(KURTA_TAGS) if fn() else None
        with mock.patch.dict(tagging.PROVIDERS, {"gemini": ok}), mock.patch.object(tagging.time, "sleep"):
            tags = tagging.tag_image(make_image())
        self.assertEqual(tags.subcategory, "kurta")
        self.assertEqual(calls["n"], 2)

    def test_inline_schema_has_no_refs(self):
        from outfits.stylist import Picks

        text = json.dumps(tagging.inline_schema(Picks))
        self.assertNotIn("$ref", text)
        self.assertNotIn("$defs", text)
        self.assertIn('"reason"', text)


@override_settings(MEDIA_ROOT=TEST_MEDIA, AI_PROVIDER="none", BG_REMOVAL=False)
class EditItemTests(LoggedIn, APITestCase):
    def setUp(self):
        super().setUp()
        self.item = Item.objects.create(image=make_image(), name="Shirt", category="top", owner=self.user)

    def patch(self, **fields):
        return self.client.patch(f"/api/items/{self.item.id}/", fields, format="json")

    def test_edit_all_tag_fields(self):
        res = self.patch(
            name="  Navy linen kurta ",
            category="top",
            subcategory="Kurta",
            style="ethnic",
            colors=["Navy", " white ", "navy", ""],
            pattern="Solid",
            fabric="Linen",
            formality=3,
            seasons=["winter", "summer"],
        )
        self.assertEqual(res.status_code, 200, res.content)
        data = res.json()
        self.assertEqual(data["name"], "Navy linen kurta")
        self.assertEqual(data["subcategory"], "kurta")
        self.assertEqual(data["colors"], ["navy", "white"])
        self.assertEqual(data["fabric"], "linen")
        self.assertEqual(data["seasons"], ["summer", "winter"])

    def test_rejects_bad_values(self):
        self.assertEqual(self.patch(seasons=["spring"]).status_code, 400)
        self.assertEqual(self.patch(colors="navy").status_code, 400)
        self.assertEqual(self.patch(colors=["a", "b", "c", "d", "e", "f"]).status_code, 400)
        self.assertEqual(self.patch(category="hat").status_code, 400)
        self.assertEqual(self.patch(formality=0).status_code, 400)

    def test_clearing_fields(self):
        res = self.patch(style="", colors=[], seasons=[], formality=None)
        self.assertEqual(res.status_code, 200, res.content)
        self.assertEqual(res.json()["style"], "")
        self.assertIsNone(res.json()["formality"])
