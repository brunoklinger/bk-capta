from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image
from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.test import TestCase, override_settings

from .models import CompanyProfile


@override_settings(DEBUG=False)
class PublicLogoTests(TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.override = override_settings(MEDIA_ROOT=self.directory.name)
        self.override.enable()
        self.addCleanup(self.override.disable)
        user = User.objects.create_user("logo_owner")
        self.company = CompanyProfile.objects.create(user=user, trade_name="Logo test")
        image = BytesIO()
        Image.new("RGB", (8, 8), "blue").save(image, "PNG")
        self.image_bytes = image.getvalue()
        self.company.logo.save("public-test.png", ContentFile(self.image_bytes))

    def test_registered_logo_streams_in_production_without_login(self):
        response = self.client.get(self.company.logo.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "image/png")
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")
        self.assertEqual(b"".join(response.streaming_content), self.image_bytes)
        self.assertEqual(self.client.head(self.company.logo.url).status_code, 200)
        self.assertEqual(self.client.post(self.company.logo.url).status_code, 405)

    def test_unregistered_or_removed_files_are_not_public(self):
        orphan = Path(self.directory.name) / "logos" / "orphan.png"
        orphan.write_bytes(self.image_bytes)
        self.assertEqual(self.client.get("/media/logos/orphan.png").status_code, 404)
        url = self.company.logo.url
        self.company.logo = ""
        self.company.save()
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.get("/media/private.txt").status_code, 404)
        self.assertEqual(self.client.get("/media/logos/../private.txt").status_code, 404)

    def test_missing_or_corrupt_image_returns_404(self):
        path = Path(self.company.logo.path)
        path.write_text("not an image")
        self.assertEqual(self.client.get(self.company.logo.url).status_code, 404)
        path.unlink()
        self.assertEqual(self.client.get(self.company.logo.url).status_code, 404)
