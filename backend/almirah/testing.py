"""Shared test helpers."""
from django.contrib.auth import get_user_model


class LoggedIn:
    """Mixin for API tests: each test runs as a logged-in user (self.user)."""

    email = "me@example.com"

    def setUp(self):
        super().setUp()
        self.user = get_user_model().objects.create_user(
            username=self.email, email=self.email, password="a-long-passphrase-123"
        )
        self.client.force_login(self.user)
