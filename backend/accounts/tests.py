import shutil
import tempfile
from io import BytesIO

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from PIL import Image
from rest_framework.test import APIClient, APITestCase

from items.models import Item
from outfits.models import Outfit

User = get_user_model()
TEST_MEDIA = tempfile.mkdtemp()
PASSWORD = "wardrobe-passphrase-42"


def image():
    buf = BytesIO()
    Image.new("RGB", (10, 10), "navy").save(buf, format="PNG")
    return SimpleUploadedFile("x.png", buf.getvalue(), content_type="image/png")


def make_user(email):
    return User.objects.create_user(username=email, email=email, password=PASSWORD)


@override_settings(MEDIA_ROOT=TEST_MEDIA, AI_PROVIDER="none", BG_REMOVAL=False)
class AuthTests(APITestCase):
    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(TEST_MEDIA, ignore_errors=True)
        super().tearDownClass()

    def test_logged_out_cannot_use_the_api(self):
        self.assertEqual(self.client.get("/api/items/").status_code, 403)
        self.assertEqual(self.client.get("/api/outfits/today/").status_code, 403)
        self.assertEqual(self.client.get("/api/auth/me/").json(), {"authenticated": False})
        self.assertEqual(self.client.get("/api/health/").status_code, 200)

    def test_signup_logs_in(self):
        res = self.client.post(
            "/api/auth/signup/",
            {"email": " Priyanshu@Example.com ", "password": PASSWORD, "name": "Priyanshu"},
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.content)
        self.assertEqual(res.json()["email"], "priyanshu@example.com")
        self.assertEqual(res.json()["name"], "Priyanshu")
        self.assertEqual(self.client.get("/api/items/").status_code, 200)

    def test_signup_checks_input(self):
        make_user("taken@example.com")
        bad = self.client.post("/api/auth/signup/", {"email": "nope", "password": "123"}, format="json")
        self.assertEqual(bad.status_code, 400)
        self.assertIn("email", bad.json())
        self.assertIn("password", bad.json())
        dup = self.client.post(
            "/api/auth/signup/", {"email": "taken@example.com", "password": PASSWORD}, format="json"
        )
        self.assertIn("already exists", dup.json()["email"][0])

    def test_login_and_logout(self):
        make_user("me@example.com")
        wrong = self.client.post("/api/auth/login/", {"email": "me@example.com", "password": "x"}, format="json")
        self.assertEqual(wrong.status_code, 400)
        ok = self.client.post(
            "/api/auth/login/", {"email": "ME@example.com", "password": PASSWORD}, format="json"
        )
        self.assertEqual(ok.status_code, 200)
        self.assertTrue(self.client.get("/api/auth/me/").json()["authenticated"])
        self.client.post("/api/auth/logout/")
        self.assertEqual(self.client.get("/api/items/").status_code, 403)

    def test_people_only_see_their_own_almirah(self):
        alice, bob = make_user("alice@example.com"), make_user("bob@example.com")
        coat = Item.objects.create(owner=alice, image=image(), name="Alice's coat", category="outerwear")
        self.client.force_login(bob)
        self.assertEqual(self.client.get("/api/items/").json()["count"], 0)
        self.assertEqual(self.client.get(f"/api/items/{coat.id}/").status_code, 404)
        self.assertEqual(self.client.delete(f"/api/items/{coat.id}/").status_code, 404)
        self.assertEqual(self.client.post(f"/api/items/{coat.id}/wore/").status_code, 404)
        # new uploads belong to the uploader
        self.client.post("/api/items/", {"image": image(), "name": "Bob's tee"}, format="multipart")
        self.assertEqual(Item.objects.get(name="Bob's tee").owner, bob)

    def test_first_account_gets_existing_clothes(self):
        Item.objects.create(image=image(), name="Old shirt", category="top")
        Outfit.objects.create(date="2026-12-07", occasion="casual", combo_key="1")
        res = self.client.post("/api/auth/signup/", {"email": "first@example.com", "password": PASSWORD}, format="json")
        self.assertEqual(res.json()["claimed_items"], 1)
        user = User.objects.get(email="first@example.com")
        self.assertEqual(Item.objects.get(name="Old shirt").owner, user)
        self.assertEqual(Outfit.objects.get().owner, user)

    def test_later_accounts_dont_take_others_clothes(self):
        first = make_user("first@example.com")
        Item.objects.create(owner=first, image=image(), name="Mine", category="top")
        Item.objects.create(image=image(), name="Orphan", category="top")
        res = self.client.post("/api/auth/signup/", {"email": "second@example.com", "password": PASSWORD}, format="json")
        self.assertEqual(res.json()["claimed_items"], 0)
        self.assertIsNone(Item.objects.get(name="Orphan").owner)

    def test_csrf_is_required(self):
        client = APIClient(enforce_csrf_checks=True)
        make_user("me@example.com")
        creds = {"email": "me@example.com", "password": PASSWORD}
        self.assertEqual(client.post("/api/auth/login/", creds, format="json").status_code, 403)
        client.get("/api/auth/me/")  # sets the csrftoken cookie
        token = client.cookies["csrftoken"].value
        res = client.post("/api/auth/login/", creds, format="json", HTTP_X_CSRFTOKEN=token)
        self.assertEqual(res.status_code, 200)
        # changing data while logged in also needs the token
        self.assertEqual(client.post("/api/auth/logout/").status_code, 403)
        token = client.cookies["csrftoken"].value  # rotated at login
        self.assertEqual(client.post("/api/auth/logout/", HTTP_X_CSRFTOKEN=token).status_code, 200)
