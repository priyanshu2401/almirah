import shutil
import tempfile
from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from PIL import Image
from rest_framework.test import APITestCase

from .models import Item

TEST_MEDIA = tempfile.mkdtemp()


def make_image(name="shirt.png"):
    buf = BytesIO()
    Image.new("RGB", (20, 20), "navy").save(buf, format="PNG")
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/png")


@override_settings(MEDIA_ROOT=TEST_MEDIA)
class ItemApiTests(APITestCase):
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
        res = self.client.get("/api/items/?style=ethnic")
        self.assertEqual(res.json()["count"], 1)
        res = self.client.get("/api/items/?style=western")
        self.assertEqual(res.json()["count"], 0)

    def test_wore_increments(self):
        item = Item.objects.create(image=make_image(), name="Jeans", category="bottom")
        res = self.client.post(f"/api/items/{item.id}/wore/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["times_worn"], 1)
        self.assertIsNotNone(res.json()["last_worn"])

    def test_formality_range(self):
        res = self.client.post(
            "/api/items/", {"image": make_image(), "formality": 9}, format="multipart"
        )
        self.assertEqual(res.status_code, 400)
