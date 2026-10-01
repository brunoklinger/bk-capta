import os
import re
import runpy
from io import BytesIO, StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PIL import Image
from django.conf import settings
from django.contrib.auth.models import User
from django.core.exceptions import ImproperlyConfigured
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import OperationalError
from django.test import Client, SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from .models import CompanyProfile, Customer, Proposal, ProposalEvent, ProposalItem


@override_settings(DEBUG=True)
class DemoTests(TestCase):
    def seed(self):
        output = StringIO()
        call_command("seed_demo", stdout=output)
        return output.getvalue()

    def test_demo_is_idempotent_and_preserves_password_and_history(self):
        first = self.seed()
        user = User.objects.get(username="bkcapta_demo")
        password = re.search(r"Senha gerada para uso local: (\S+)", first).group(1)
        self.assertTrue(user.check_password(password))
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        proposal = Proposal.objects.get(status=Proposal.Status.DRAFT)
        proposal.service_title = "Edited demo proposal"
        proposal.save()
        proposal.transition(Proposal.Status.DECLINED)
        snapshot = list(Proposal.objects.order_by("pk").values())
        counts = [model.objects.count() for model in (User, CompanyProfile, Customer, Proposal, ProposalItem, ProposalEvent)]
        second = self.seed()
        self.assertNotIn("Senha gerada", second)
        self.assertEqual(list(Proposal.objects.order_by("pk").values()), snapshot)
        self.assertEqual([model.objects.count() for model in (User, CompanyProfile, Customer, Proposal, ProposalItem, ProposalEvent)], counts)
        self.assertEqual(counts[:5], [1, 1, 1, 3, 3])
        user.refresh_from_db()
        self.assertTrue(user.check_password(password))
        self.assertFalse(user.company.logo)

    def test_demo_route_smoke_and_decisions(self):
        output = self.seed()
        password = re.search(r"Senha gerada para uso local: (\S+)", output).group(1)
        self.assertEqual(self.client.post(reverse("login"), {"username": "bkcapta_demo", "password": password}).status_code, 302)
        for name in ("dashboard", "company_settings", "customer_list", "customer_create", "proposal_list", "proposal_create", "health"):
            with self.subTest(route=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 200)
        public = Client()
        for proposal in Proposal.objects.all():
            for name in ("proposal_detail", "proposal_edit"):
                self.assertEqual(self.client.get(reverse(name, args=[proposal.pk])).status_code, 200)
            response = public.get(reverse("public_proposal", args=[proposal.public_token]))
            self.assertEqual(response.status_code, 200)
            self.assertContains(response, "company-monogram")
        draft = Proposal.objects.get(service_title="Instalacao de ar-condicionado (demo)")
        sent = Proposal.objects.get(service_title="Manutencao preventiva (demo)")
        for proposal, decision, status in ((draft, "decline", Proposal.Status.DECLINED),
                                           (sent, "accept", Proposal.Status.ACCEPTED)):
            self.assertEqual(public.post(reverse("public_" + decision, args=[proposal.public_token])).status_code, 302)
            proposal.refresh_from_db()
            self.assertEqual(proposal.status, status)
        dashboard = self.client.get(reverse("dashboard"))
        self.assertEqual(dashboard.context["total_proposals"], 3)
        self.assertEqual(dashboard.context["accepted_count"], 2)
        self.assertEqual(dashboard.context["open_count"], 0)

    @override_settings(DEBUG=False)
    def test_demo_disabled_in_production(self):
        with self.assertRaises(CommandError):
            self.seed()
        self.assertFalse(User.objects.exists())

    def test_demo_does_not_take_over_existing_account(self):
        user = User.objects.create_user("bkcapta_demo", email="owner@example.invalid")
        with self.assertRaises(CommandError):
            self.seed()
        user.refresh_from_db()
        self.assertEqual(user.email, "owner@example.invalid")
        self.assertFalse(CompanyProfile.objects.exists())


class EndToEndTests(TestCase):
    def csrf_post(self, client, url, data, page):
        self.assertEqual(client.get(page).status_code, 200)
        return client.post(url, {**data, "csrfmiddlewaretoken": client.cookies["csrftoken"].value})

    def run_flow(self, decision, expected):
        seller = Client(enforce_csrf_checks=True)
        buyer = Client(enforce_csrf_checks=True)
        signup = self.csrf_post(seller, reverse("signup"), {
            "username": "e2e_company", "email": "e2e@example.invalid", "trade_name": "E2E Climate",
            "password1": "E2E-test-only-password-739!", "password2": "E2E-test-only-password-739!",
        }, reverse("signup"))
        self.assertRedirects(signup, reverse("company_settings"))
        self.assertEqual(self.csrf_post(seller, reverse("logout"), {}, reverse("dashboard")).status_code, 302)
        self.assertEqual(self.csrf_post(seller, reverse("login"), {
            "username": "e2e_company", "password": "E2E-test-only-password-739!",
        }, reverse("login")).status_code, 302)
        self.assertRedirects(self.csrf_post(seller, reverse("company_settings"), {
            "trade_name": "E2E Climate Updated", "primary_color": "#071A3A", "secondary_color": "#00D4FF",
        }, reverse("company_settings")), reverse("dashboard"))
        self.assertRedirects(self.csrf_post(seller, reverse("customer_create"), {
            "name": "Fictional customer", "phone": "00000000000", "email": "customer@example.invalid",
        }, reverse("customer_create")), reverse("customer_list"))
        customer = Customer.objects.get()
        create = self.csrf_post(seller, reverse("proposal_create"), {
            "customer": customer.pk, "service_title": "E2E installation", "installation_fee": "100.00",
            "discount": "50.00", "items-TOTAL_FORMS": "1", "items-INITIAL_FORMS": "0",
            "items-MIN_NUM_FORMS": "0", "items-MAX_NUM_FORMS": "1000",
            "items-0-title": "Split AC", "items-0-quantity": "2", "items-0-unit_price": "500.00",
            "items-0-sort_order": "0",
        }, reverse("proposal_create"))
        proposal = Proposal.objects.get()
        self.assertRedirects(create, reverse("proposal_detail", args=[proposal.pk]))
        self.assertEqual(proposal.total, 1050)
        detail = seller.get(reverse("proposal_detail", args=[proposal.pk]))
        public_url = reverse("public_proposal", args=[proposal.public_token])
        self.assertTrue(detail.context["public_url"].endswith(public_url))
        send = self.csrf_post(seller, reverse("proposal_send_whatsapp", args=[proposal.pk]), {},
                              reverse("proposal_detail", args=[proposal.pk]))
        self.assertEqual(send.status_code, 302)
        self.assertTrue(send.url.startswith("https://wa.me/"))
        self.assertContains(buyer.get(public_url), "E2E Climate Updated")
        proposal.refresh_from_db()
        self.assertEqual(proposal.status, Proposal.Status.VIEWED)
        response = self.csrf_post(buyer, reverse("public_" + decision, args=[proposal.public_token]), {}, public_url)
        self.assertRedirects(response, public_url)
        proposal.refresh_from_db()
        self.assertEqual(proposal.status, expected)
        self.assertEqual(proposal.events.filter(event=expected).count(), 1)
        dashboard = seller.get(reverse("dashboard"))
        self.assertEqual(dashboard.context["total_proposals"], 1)
        self.assertEqual(dashboard.context["open_count"], 0)
        self.assertEqual(dashboard.context["viewed_count"], 1)
        self.assertEqual(dashboard.context["accepted_count"], int(expected == Proposal.Status.ACCEPTED))

    def test_complete_flow_accept(self):
        self.run_flow("accept", Proposal.Status.ACCEPTED)

    def test_complete_flow_decline(self):
        self.run_flow("decline", Proposal.Status.DECLINED)


class HealthTests(TestCase):
    def test_health_is_public_minimal_and_not_cached(self):
        response = self.client.get(reverse("health"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})
        self.assertEqual(response["Cache-Control"], "no-store")
        self.assertNotIn("sessionid", response.cookies)
        self.assertEqual(self.client.head(reverse("health")).content, b"")
        self.assertEqual(self.client.post(reverse("health")).status_code, 405)

    def test_database_failure_is_generic(self):
        with patch("core.views.connection.cursor", side_effect=OperationalError("sensitive database details")):
            response = self.client.get(reverse("health"))
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"status": "unavailable"})
        self.assertNotContains(response, "sensitive", status_code=503)

    @override_settings(SECURE_SSL_REDIRECT=True, SECURE_REDIRECT_EXEMPT=[r"^health/$"])
    def test_health_allows_platform_http_probe_but_application_redirects(self):
        self.assertEqual(self.client.get(reverse("health")).status_code, 200)
        response = self.client.get(reverse("login"))
        self.assertEqual(response.status_code, 301)
        self.assertTrue(response.url.startswith("https://"))


class LogoTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("logo")
        self.company = CompanyProfile.objects.create(user=self.user, trade_name="Logo company")
        self.customer = Customer.objects.create(company=self.company, name="Customer", phone="0")
        self.proposal = Proposal.objects.create(company=self.company, customer=self.customer, service_title="Logo test")
        self.client.force_login(self.user)
        self.data = {"trade_name": "Logo company", "primary_color": "#071A3A", "secondary_color": "#00D4FF"}

    def image(self):
        stream = BytesIO()
        Image.new("RGB", (2, 2), "blue").save(stream, format="PNG")
        return SimpleUploadedFile("logo.png", stream.getvalue(), content_type="image/png")

    def test_valid_logo_upload_and_clear_keep_public_proposal_working(self):
        temporary_root = Path(settings.BASE_DIR) / ".tmp"
        temporary_root.mkdir(exist_ok=True)
        with TemporaryDirectory(dir=temporary_root) as directory, override_settings(MEDIA_ROOT=directory):
            self.assertTrue(Path(directory).resolve().is_relative_to(temporary_root.resolve()))
            response = self.client.post(reverse("company_settings"), {**self.data, "logo": self.image()})
            self.assertEqual(response.status_code, 302)
            self.company.refresh_from_db()
            self.assertTrue(Path(self.company.logo.path).is_file())
            url = reverse("public_proposal", args=[self.proposal.public_token])
            self.assertContains(Client().get(url), self.company.logo.url)
            self.assertEqual(self.client.post(reverse("company_settings"), {**self.data, "logo-clear": "on"}).status_code, 302)
            self.company.refresh_from_db()
            self.assertFalse(self.company.logo)
            self.assertContains(Client().get(url), "company-monogram")

    def test_invalid_logo_is_rejected(self):
        invalid = SimpleUploadedFile("logo.png", b"not an image", content_type="image/png")
        response = self.client.post(reverse("company_settings"), {**self.data, "logo": invalid})
        self.assertEqual(response.status_code, 200)
        self.assertIn("logo", response.context["form"].errors)
        self.company.refresh_from_db()
        self.assertFalse(self.company.logo)

    def test_oversized_logo_is_rejected(self):
        logo = SimpleUploadedFile("large.png", self.image().read() + b"x" * (2 * 1024 * 1024),
                                  content_type="image/png")
        response = self.client.post(reverse("company_settings"), {**self.data, "logo": logo})
        self.assertEqual(response.status_code, 200)
        self.assertIn("logo", response.context["form"].errors)


class ProductionSettingsTests(SimpleTestCase):
    def load(self, **changes):
        env = {
            "DEBUG": "False", "BKCAPTA_DEBUG": "False", "SECRET_KEY": "test-only-value-" * 5,
            "ALLOWED_HOSTS": "bkcapta.example.com", "CSRF_TRUSTED_ORIGINS": "https://bkcapta.example.com",
            "DATABASE_URL": "postgresql://example:example@localhost:5432/example?sslmode=require",
        }
        env.update(changes)
        with patch.dict(os.environ, env, clear=True), patch("dotenv.load_dotenv"):
            return runpy.run_path(str(Path(settings.BASE_DIR) / "bkcapta" / "settings.py"))

    def test_production_uses_secure_defaults_and_postgresql(self):
        config = self.load()
        self.assertFalse(config["DEBUG"])
        for name in ("SECURE_SSL_REDIRECT", "SESSION_COOKIE_SECURE", "CSRF_COOKIE_SECURE"):
            self.assertTrue(config[name])
        self.assertEqual(config["DATABASES"]["default"]["ENGINE"], "django.db.backends.postgresql")
        self.assertEqual(config["DATABASES"]["default"]["OPTIONS"]["sslmode"], "require")
        self.assertEqual(config["SECURE_HSTS_SECONDS"], 3600)
        self.assertEqual(config["MIDDLEWARE"][1], "whitenoise.middleware.WhiteNoiseMiddleware")
        self.assertEqual(config["STORAGES"]["staticfiles"]["BACKEND"], "whitenoise.storage.CompressedManifestStaticFilesStorage")

    def test_production_rejects_missing_or_weak_secret(self):
        for value in ("", "short", "x" * 80, "django-insecure-" + "test-value-" * 8):
            with self.subTest(value=value), self.assertRaises(ImproperlyConfigured):
                self.load(SECRET_KEY=value)

    def test_production_rejects_missing_or_wildcard_hosts(self):
        for value in ("", "*", "*.example.com"):
            with self.subTest(value=value), self.assertRaises(ImproperlyConfigured):
                self.load(ALLOWED_HOSTS=value)

    def test_production_rejects_invalid_csrf_origins(self):
        for value in ("", "http://example.com", "https://example.com/path", "https://*.example.com"):
            with self.subTest(value=value), self.assertRaises(ImproperlyConfigured):
                self.load(CSRF_TRUSTED_ORIGINS=value)

    def test_production_requires_postgresql_url(self):
        for value in ("", "sqlite:///db.sqlite3"):
            with self.subTest(value=value), self.assertRaises(ImproperlyConfigured):
                self.load(DATABASE_URL=value)

    def test_local_defaults_allow_http_and_sqlite(self):
        config = self.load(DEBUG="True", BKCAPTA_DEBUG="True", SECRET_KEY="", DATABASE_URL="")
        self.assertTrue(config["DEBUG"])
        self.assertFalse(config["SECURE_SSL_REDIRECT"])
        self.assertFalse(config["SESSION_COOKIE_SECURE"])
        self.assertFalse(config["CSRF_COOKIE_SECURE"])
        self.assertEqual(config["DATABASES"]["default"]["ENGINE"], "django.db.backends.sqlite3")
