from datetime import timedelta

from django.contrib.auth.models import User
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import CompanyProfile, Customer, Proposal, ProposalItem


class InitialCompanySetupTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_superuser("new-admin", email="")
        self.client.force_login(self.user)

    def test_private_pages_guide_new_admin_to_setup(self):
        for name in ("dashboard", "customer_list", "proposal_list", "asset_list",
                     "maintenance_list", "account_status"):
            with self.subTest(name=name):
                self.assertRedirects(self.client.get(reverse(name)), reverse("company_settings"))
        self.assertEqual(CompanyProfile.objects.count(), 0)

    def test_private_post_before_setup_does_not_write(self):
        response = self.client.post(reverse("customer_create"), {
            "name": "Premature client", "phone": "00000000000",
        })
        self.assertRedirects(response, reverse("company_settings"))
        self.assertEqual(Customer.objects.count(), 0)

    def test_initial_setup_without_email_unlocks_private_pages(self):
        response = self.client.post(reverse("company_settings"), {
            "trade_name": "New Company", "primary_color": "#071A3A", "secondary_color": "#00D4FF",
        })
        self.assertRedirects(response, reverse("dashboard"))
        company = CompanyProfile.objects.get(user=self.user)
        self.assertEqual(company.email, "")
        self.assertEqual(self.client.get(reverse("customer_list")).status_code, 200)


class CommercialAccessTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("pilot", password="test-only-Commercial-910!")
        self.company = CompanyProfile.objects.create(user=self.user, trade_name="Pilot")
        self.customer = Customer.objects.create(company=self.company, name="Client", phone="00000000000")
        self.proposal = Proposal.objects.create(company=self.company, customer=self.customer, service_title="Service")
        ProposalItem.objects.create(proposal=self.proposal, title="Item", quantity=1, unit_price=100)
        self.client.force_login(self.user)

    def test_existing_account_stays_active(self):
        self.assertTrue(self.company.has_active_access)
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 200)

    @override_settings(BKCAPTA_REQUIRE_APPROVAL=True)
    def test_public_signup_cannot_self_activate(self):
        visitor = Client(enforce_csrf_checks=True)
        visitor.get(reverse("signup"))
        response = visitor.post(reverse("signup"), {
            "csrfmiddlewaretoken": visitor.cookies["csrftoken"].value,
            "username": "new-pilot", "trade_name": "New Pilot", "email": "pilot@example.invalid",
            "password1": "Pilot-private-test-823!", "password2": "Pilot-private-test-823!",
            "access_status": "ACTIVE", "is_staff": "true",
        })
        self.assertRedirects(response, reverse("account_status"))
        new = User.objects.get(username="new-pilot")
        self.assertFalse(new.is_staff)
        self.assertEqual(new.company.access_status, CompanyProfile.AccessStatus.PENDING)
        self.assertRedirects(visitor.get(reverse("dashboard")), reverse("account_status"))

    def test_pending_account_cannot_bypass_gate_by_posting(self):
        self.company.access_status = CompanyProfile.AccessStatus.PENDING
        self.company.save()
        for name, args in [("company_settings", []), ("customer_create", []),
                           ("proposal_create", []), ("proposal_duplicate", [self.proposal.pk]),
                           ("proposal_send_whatsapp", [self.proposal.pk])]:
            with self.subTest(name=name):
                self.assertRedirects(self.client.post(reverse(name, args=args), {
                    "access_status": "ACTIVE", "name": "Injected", "phone": "00000000000",
                }), reverse("account_status"))
        self.assertEqual(Customer.objects.count(), 1)
        self.assertEqual(Proposal.objects.count(), 1)
        self.company.refresh_from_db()
        self.assertEqual(self.company.access_status, CompanyProfile.AccessStatus.PENDING)

    def test_access_until_includes_last_day_and_preserves_records(self):
        self.company.access_until = timezone.localdate()
        self.company.save()
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 200)
        self.company.access_until -= timedelta(days=1)
        self.company.save()
        self.assertRedirects(self.client.get(reverse("dashboard")), reverse("account_status"))
        self.assertEqual(Customer.objects.count(), 1)
        self.assertEqual(Proposal.objects.count(), 1)

    def test_reactivation_takes_effect_in_existing_session(self):
        self.company.access_status = CompanyProfile.AccessStatus.SUSPENDED
        self.company.save()
        self.assertRedirects(self.client.get(reverse("dashboard")), reverse("account_status"))
        self.company.access_status = CompanyProfile.AccessStatus.ACTIVE
        self.company.save()
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 200)

    def test_active_customer_cannot_extend_access_through_company_form(self):
        self.company.access_until = timezone.localdate()
        self.company.access_notes = "operator-only"
        self.company.save()
        response = self.client.post(reverse("company_settings"), {
            "trade_name": "Updated name", "primary_color": "#071A3A", "secondary_color": "#00D4FF",
            "access_until": "2099-12-31", "access_notes": "Injected", "access_status": "ACTIVE",
        })
        self.assertRedirects(response, reverse("dashboard"))
        self.company.refresh_from_db()
        self.assertEqual(self.company.trade_name, "Updated name")
        self.assertEqual(self.company.access_until, timezone.localdate())
        self.assertEqual(self.company.access_notes, "operator-only")

    def test_public_proposal_survives_subscription_suspension(self):
        self.company.access_status = CompanyProfile.AccessStatus.SUSPENDED
        self.company.access_notes = "PRIVATE BILLING DETAILS"
        self.company.save()
        visitor = Client()
        for client in (visitor, self.client):
            response = client.get(reverse("public_proposal", args=[self.proposal.public_token]))
            self.assertEqual(response.status_code, 200)
            self.assertNotContains(response, self.company.access_notes)
        self.assertEqual(visitor.post(reverse("public_accept", args=[self.proposal.public_token])).status_code, 302)
        self.proposal.refresh_from_db()
        self.assertEqual(self.proposal.status, Proposal.Status.ACCEPTED)

    def test_account_page_does_not_expose_internal_notes_or_other_company(self):
        self.company.access_notes = "PRIVATE BILLING DETAILS"
        self.company.save()
        other = User.objects.create_user("other-pilot")
        CompanyProfile.objects.create(user=other, trade_name="Other", email="private-other@example.invalid")
        response = self.client.get(reverse("account_status") + f"?company={other.company.pk}")
        self.assertNotContains(response, self.company.access_notes)
        self.assertNotContains(response, "private-other@example.invalid")
        self.assertContains(self.client.get(reverse("getting_started")), "sem disparos automáticos")

    def test_non_staff_cannot_activate_through_admin(self):
        self.assertEqual(self.client.get(reverse("admin:core_companyprofile_change", args=[self.company.pk])).status_code, 302)

    @override_settings(BKCAPTA_CAKTO_CHECKOUT_URL="", BKCAPTA_SUPPORT_WHATSAPP="5538998918047")
    def test_unconfigured_checkout_keeps_support_available_without_payment_button(self):
        self.company.access_status = CompanyProfile.AccessStatus.PENDING
        self.company.save()
        response = self.client.get(reverse("account_status"))
        self.assertContains(response, "R$ 39,90/mês")
        self.assertContains(response, "https://wa.me/5538998918047?")
        self.assertContains(response, "(38) 99891-8047")
        self.assertNotContains(response, "Assinar por")

    @override_settings(BKCAPTA_CAKTO_CHECKOUT_URL="https://pay.cakto.com.br/test-offer")
    def test_checkout_is_only_offered_to_pending_account_and_never_activates_it(self):
        self.assertNotContains(self.client.get(reverse("account_status")), "test-offer")
        self.company.access_status = CompanyProfile.AccessStatus.PENDING
        self.company.save()
        response = self.client.get(reverse("account_status") + "?status=paid&purchase_approved=true")
        self.assertContains(response, 'href="https://pay.cakto.com.br/test-offer"')
        self.assertContains(response, "Se você já pagou")
        self.company.refresh_from_db()
        self.assertEqual(self.company.access_status, CompanyProfile.AccessStatus.PENDING)
        self.assertRedirects(self.client.get(reverse("dashboard")), reverse("account_status"))

    @override_settings(BKCAPTA_CAKTO_CHECKOUT_URL="https://pay.cakto.com.br/test-offer")
    def test_anonymous_signup_explains_plan_without_skipping_account_creation(self):
        response = Client().get(reverse("signup"))
        self.assertContains(response, "R$ 39,90/mês")
        self.assertContains(response, "garantias com QR Code")
        self.assertNotContains(response, "test-offer")
