from datetime import timedelta
from concurrent.futures import ThreadPoolExecutor
from time import sleep
from django.core.exceptions import ValidationError
from django.db import IntegrityError, OperationalError, close_old_connections, connection, transaction
from django.test import TransactionTestCase
from django.utils import timezone
from .models import ProposalEvent

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import CompanyProfile, Customer, Proposal, ProposalItem


class InitialReviewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user("empresa_a", password="Review-password-123!")
        cls.company = CompanyProfile.objects.create(user=cls.user, trade_name="Empresa A")
        other_user = User.objects.create_user("empresa_b")
        cls.other = CompanyProfile.objects.create(user=other_user, trade_name="Empresa B")
        cls.customer = Customer.objects.create(company=cls.company, name="Cliente A", phone="11999999999")
        cls.other_customer = Customer.objects.create(company=cls.other, name="Cliente B", phone="11888888888")
        cls.proposal = Proposal.objects.create(company=cls.company, customer=cls.customer, service_title="Instalacao A")
        cls.other_proposal = Proposal.objects.create(company=cls.other, customer=cls.other_customer, service_title="Instalacao B")
        ProposalItem.objects.create(proposal=cls.proposal, title="Equipamento", unit_price=100, quantity=2)

    def test_anonymous_pages_and_authentication(self):
        self.assertRedirects(self.client.get("/"), "/entrar/?next=/")
        self.assertEqual(self.client.get("/cadastro/").status_code, 200)
        self.assertTrue(self.client.login(username="empresa_a", password="Review-password-123!"))
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertEqual(self.client.post("/sair/").status_code, 302)
        self.assertEqual(self.client.get("/").status_code, 302)

    def test_signup_creates_company(self):
        response = self.client.post("/cadastro/", {
            "username": "nova_empresa", "email": "teste@example.com", "trade_name": "Nova empresa",
            "password1": "Review-password-987!", "password2": "Review-password-987!",
        })
        self.assertRedirects(response, "/empresa/")
        self.assertTrue(CompanyProfile.objects.filter(user__username="nova_empresa").exists())

    def test_private_templates_and_tenant_isolation(self):
        self.client.force_login(self.user)
        for path in ("/", "/empresa/", "/clientes/", "/clientes/novo/", "/propostas/", "/propostas/nova/",
                     f"/propostas/{self.proposal.pk}/", f"/propostas/{self.proposal.pk}/editar/"):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 200)
        self.assertNotContains(self.client.get("/clientes/"), "Cliente B")
        self.assertNotContains(self.client.get("/propostas/"), "Instalacao B")
        for name in ("proposal_detail", "proposal_edit", "proposal_duplicate", "proposal_send_whatsapp"):
            url = reverse(name, args=[self.other_proposal.pk])
            with self.subTest(name=name):
                self.assertEqual(self.client.post(url).status_code, 404)
        response = self.client.post("/propostas/nova/", {"customer": self.other_customer.pk, "service_title": "Ataque"})
        self.assertIn("customer", response.context["form"].errors)
        self.assertFalse(Proposal.objects.filter(service_title="Ataque").exists())

    def test_customer_redirect_stays_on_site(self):
        self.client.force_login(self.user)
        for destination in ("https://example.org/phishing", "//example.org/phishing"):
            response = self.client.post("/clientes/novo/", {"name": "Novo cliente", "phone": "11999999999"},
                                        QUERY_STRING="next=" + destination)
            self.assertRedirects(response, "/clientes/")
        response = self.client.post("/clientes/novo/?next=/propostas/nova/", {"name": "Outro", "phone": "11999999999"})
        self.assertRedirects(response, "/propostas/nova/")

    def test_public_proposal_and_csrf(self):
        url = reverse("public_proposal", args=[self.proposal.public_token])
        self.assertEqual(self.client.get(url).status_code, 200)
        self.proposal.refresh_from_db()
        self.assertEqual(self.proposal.status, Proposal.Status.VIEWED)
        self.assertEqual(self.proposal.total, 200)
        accept = reverse("public_accept", args=[self.proposal.public_token])
        self.assertEqual(self.client.get(accept).status_code, 404)
        from django.test import Client
        self.assertEqual(Client(enforce_csrf_checks=True).post(accept).status_code, 403)
        self.assertRedirects(self.client.post(accept), url)
        self.proposal.refresh_from_db()
        self.assertEqual(self.proposal.status, Proposal.Status.ACCEPTED)


class CommercialFlowTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("flow")
        self.company = CompanyProfile.objects.create(user=self.user, trade_name="Flow")
        self.customer = Customer.objects.create(company=self.company, name="Customer", phone="11999999999")
        self.proposal = self.create_proposal()

    def create_proposal(self, **kwargs):
        return Proposal.objects.create(company=self.company, customer=self.customer,
                                       service_title="Service", **kwargs)

    def post_decision(self, decision, proposal=None):
        proposal = proposal or self.proposal
        return self.client.post(reverse("public_" + decision, args=[proposal.public_token]))

    def test_decisions_are_idempotent(self):
        for decision, status, timestamp in (("accept", Proposal.Status.ACCEPTED, "accepted_at"),
                                             ("decline", Proposal.Status.DECLINED, "declined_at")):
            with self.subTest(decision=decision):
                proposal = self.create_proposal()
                self.assertEqual(self.post_decision(decision, proposal).status_code, 302)
                proposal.refresh_from_db()
                original = (getattr(proposal, timestamp), proposal.updated_at)
                self.post_decision(decision, proposal)
                proposal.refresh_from_db()
                self.assertEqual(proposal.status, status)
                self.assertEqual((getattr(proposal, timestamp), proposal.updated_at), original)
                self.assertEqual(proposal.events.filter(event=status).count(), 1)

    def test_terminal_states_cannot_transition(self):
        for status in Proposal.TERMINAL_STATUSES:
            with self.subTest(status=status):
                proposal = self.create_proposal(status=status)
                self.post_decision("accept", proposal)
                self.post_decision("decline", proposal)
                proposal.transition(Proposal.Status.SENT)
                proposal.refresh_from_db()
                self.assertEqual(proposal.status, status)
                self.assertFalse(proposal.events.exists())
                proposal.status = Proposal.Status.DRAFT
                with self.assertRaises(ValidationError):
                    proposal.save()

    def test_expiration_blocks_direct_posts(self):
        for decision in ("accept", "decline"):
            proposal = self.create_proposal()
            Proposal.objects.filter(pk=proposal.pk).update(valid_until=timezone.localdate() - timedelta(days=1))
            self.post_decision(decision, proposal)
            proposal.refresh_from_db()
            self.assertEqual(proposal.status, Proposal.Status.EXPIRED)
            self.assertIsNone(proposal.accepted_at)
            self.assertIsNone(proposal.declined_at)
            self.assertFalse(proposal.events.exists())

    def test_expiration_on_public_view_and_save(self):
        self.proposal.valid_until = timezone.localdate() - timedelta(days=1)
        self.proposal.save()
        self.assertEqual(self.proposal.status, Proposal.Status.EXPIRED)
        response = self.client.get(reverse("public_proposal", args=[self.proposal.public_token]))
        self.assertContains(response, "expirada. Entre em contato")
        self.assertNotContains(response, "Aceitar proposta")

    def test_expiration_on_private_pages_and_status_filter(self):
        self.client.force_login(self.user)
        for path in ("/", "/propostas/?status=EXPIRED", f"/propostas/{self.proposal.pk}/"):
            Proposal.objects.filter(pk=self.proposal.pk).update(status=Proposal.Status.SENT,
                valid_until=timezone.localdate() - timedelta(days=1))
            self.assertEqual(self.client.get(path).status_code, 200)
            self.proposal.refresh_from_db()
            self.assertEqual(self.proposal.status, Proposal.Status.EXPIRED)
        self.assertEqual(self.client.get("/").context["open_count"], 0)
        self.assertContains(self.client.get("/propostas/?status=EXPIRED"), "Service")

    def test_validity_includes_today_and_allows_no_deadline(self):
        for deadline in (None, timezone.localdate(), timezone.localdate() + timedelta(days=1)):
            proposal = self.create_proposal(valid_until=deadline)
            self.post_decision("accept", proposal)
            proposal.refresh_from_db()
            self.assertEqual(proposal.status, Proposal.Status.ACCEPTED)

    def test_expiration_preserves_completed_decisions(self):
        for status in (Proposal.Status.ACCEPTED, Proposal.Status.DECLINED):
            proposal = self.create_proposal(status=status, valid_until=timezone.localdate() - timedelta(days=1))
            proposal.mark_viewed()
            proposal.refresh_from_db()
            self.assertEqual(proposal.status, status)

    def test_views_count_every_opening_with_one_history_event(self):
        url = reverse("public_proposal", args=[self.proposal.public_token])
        self.client.get(url)
        self.proposal.refresh_from_db()
        first = self.proposal.first_viewed_at
        self.client.get(url)
        self.proposal.refresh_from_db()
        self.assertEqual(self.proposal.view_count, 2)
        self.assertEqual(self.proposal.first_viewed_at, first)
        self.assertGreaterEqual(self.proposal.last_viewed_at, first)
        self.assertEqual(self.proposal.status, Proposal.Status.VIEWED)
        self.assertEqual(self.proposal.events.filter(event="VIEWED").count(), 1)
        self.post_decision("accept")
        self.client.get(url)
        self.proposal.refresh_from_db()
        self.assertEqual(self.proposal.view_count, 3)
        self.assertEqual(self.proposal.status, Proposal.Status.ACCEPTED)
        self.assertEqual(self.proposal.events.filter(event="VIEWED").count(), 1)

    def test_stale_instances_do_not_duplicate_events_or_overwrite_decisions(self):
        stale = Proposal.objects.get(pk=self.proposal.pk)
        self.proposal.transition(Proposal.Status.ACCEPTED)
        self.assertFalse(stale.transition(Proposal.Status.DECLINED))
        stale.mark_viewed()
        self.assertEqual(stale.status, Proposal.Status.ACCEPTED)
        self.assertEqual(stale.events.filter(event="ACCEPTED").count(), 1)
        self.assertFalse(stale.events.filter(event="DECLINED").exists())

    def test_send_is_idempotent_and_expiration_aware(self):
        self.client.force_login(self.user)
        url = reverse("proposal_send_whatsapp", args=[self.proposal.pk])
        self.assertEqual(self.client.post(url).status_code, 302)
        self.proposal.refresh_from_db()
        first = self.proposal.sent_at
        self.client.post(url)
        self.proposal.refresh_from_db()
        self.assertEqual(self.proposal.sent_at, first)
        self.assertEqual(self.proposal.events.filter(event="SENT").count(), 1)
        expired = self.create_proposal(valid_until=timezone.localdate() - timedelta(days=1))
        self.client.post(reverse("proposal_send_whatsapp", args=[expired.pk]))
        expired.refresh_from_db()
        self.assertEqual(expired.status, Proposal.Status.EXPIRED)
        self.assertIsNone(expired.sent_at)
        self.assertFalse(expired.events.exists())

    def test_customer_company_validation_outside_forms(self):
        other = CompanyProfile.objects.create(user=User.objects.create_user("other"), trade_name="Other")
        customer = Customer.objects.create(company=other, name="Other", phone="1")
        with self.assertRaises(ValidationError):
            Proposal.objects.create(company=self.company, customer=customer, service_title="Invalid")
        self.proposal.customer = customer
        with self.assertRaises(ValidationError):
            self.proposal.clean()
        with self.assertRaises(ValidationError):
            self.proposal.save()
        self.assertEqual(Proposal.objects.count(), 1)

    def test_tenant_cannot_edit_or_duplicate_foreign_proposal(self):
        other_user = User.objects.create_user("other")
        self.client.force_login(other_user)
        CompanyProfile.objects.create(user=other_user, trade_name="Other")
        for route in ("proposal_detail", "proposal_edit", "proposal_duplicate", "proposal_send_whatsapp"):
            url = reverse(route, args=[self.proposal.pk])
            self.assertEqual(self.client.get(url).status_code, 404)
            self.assertEqual(self.client.post(url).status_code, 404)
        self.proposal.refresh_from_db()
        self.assertEqual(self.proposal.status, Proposal.Status.DRAFT)
        self.assertEqual(Proposal.objects.count(), 1)

    def test_numbers_are_per_company_and_never_reused_after_deletion(self):
        second = self.create_proposal()
        self.assertEqual(second.number, 2)
        second.delete()
        self.assertEqual(self.create_proposal().number, 3)
        other = CompanyProfile.objects.create(user=User.objects.create_user("other"), trade_name="Other")
        customer = Customer.objects.create(company=other, name="Other", phone="1")
        self.assertEqual(Proposal.objects.create(company=other, customer=customer, service_title="Other").number, 1)

    def test_explicit_numbers_advance_counter_and_constraint_is_preserved(self):
        self.create_proposal(number=50)
        self.assertEqual(self.create_proposal().number, 51)
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.create_proposal(number=50)

    def test_number_reservation_rolls_back_with_transaction(self):
        with self.assertRaises(RuntimeError):
            with transaction.atomic():
                self.create_proposal()
                raise RuntimeError("rollback")
        self.assertEqual(self.create_proposal().number, 2)


    def test_profile_save_does_not_reset_number_counter(self):
        stale_company = CompanyProfile.objects.get(pk=self.company.pk)
        self.create_proposal()
        stale_company.trade_name = "Renamed"
        stale_company.save()
        self.assertEqual(self.create_proposal().number, 3)
        self.company.refresh_from_db()
        self.assertEqual(self.company.trade_name, "Renamed")


class ConcurrentNumberTests(TransactionTestCase):
    def test_parallel_creations_have_unique_numbers(self):
        company = CompanyProfile.objects.create(user=User.objects.create_user("parallel"), trade_name="Parallel")
        customer = Customer.objects.create(company=company, name="Customer", phone="1")

        def create(_):
            close_old_connections()
            try:
                for attempt in range(100):
                    try:
                        return Proposal.objects.create(company_id=company.pk, customer_id=customer.pk,
                                                       service_title="Parallel").number
                    except OperationalError as exc:
                        # SQLite's shared in-memory test DB reports SQLITE_LOCKED immediately.
                        # Retry the whole transaction; PostgreSQL waits on the company row.
                        if connection.vendor != "sqlite" or "locked" not in str(exc).lower():
                            raise
                        sleep(0.01)
                raise AssertionError("Concurrent allocation did not complete")
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=4) as pool:
            numbers = list(pool.map(create, range(8)))
        self.assertEqual(sorted(numbers), list(range(1, 9)))
        self.assertEqual(Proposal.objects.filter(company=company).count(), 8)


    def test_parallel_decisions_record_one_winner(self):
        company = CompanyProfile.objects.create(user=User.objects.create_user("decisions"), trade_name="Decisions")
        customer = Customer.objects.create(company=company, name="Customer", phone="1")
        proposal = Proposal.objects.create(company=company, customer=customer, service_title="Service")

        def decide(status):
            close_old_connections()
            try:
                for attempt in range(100):
                    try:
                        return Proposal.objects.get(pk=proposal.pk).transition(status)
                    except OperationalError as exc:
                        if connection.vendor != "sqlite" or "locked" not in str(exc).lower():
                            raise
                        sleep(0.01)
                raise AssertionError("Concurrent decision did not complete")
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(decide, [Proposal.Status.ACCEPTED, Proposal.Status.DECLINED] * 4))
        proposal.refresh_from_db()
        self.assertEqual(sum(results), 1)
        self.assertEqual(proposal.events.count(), 1)
        self.assertEqual(proposal.events.get().event, proposal.status)
        self.assertNotEqual(proposal.accepted_at is None, proposal.declined_at is None)


class NumberMigrationTests(TransactionTestCase):
    def test_existing_numbers_initialize_company_counters(self):
        from django.db.migrations.executor import MigrationExecutor
        before = [("core", "0001_initial")]
        counter_migration = [("core", "0002_companyprofile_last_proposal_number")]
        latest = [("core", "0003_generic_proposal_engine")]
        executor = MigrationExecutor(connection)
        executor.migrate(before)
        try:
            apps = executor.loader.project_state(before).apps
            UserModel = apps.get_model("auth", "User")
            Company = apps.get_model("core", "CompanyProfile")
            CustomerModel = apps.get_model("core", "Customer")
            ProposalModel = apps.get_model("core", "Proposal")
            company = Company.objects.create(user=UserModel.objects.create(username="legacy"), trade_name="Legacy")
            customer = CustomerModel.objects.create(company=company, name="Legacy", phone="1")
            ProposalModel.objects.create(company=company, customer=customer, number=12, service_title="Legacy")
            empty = Company.objects.create(user=UserModel.objects.create(username="empty"), trade_name="Empty")
            executor = MigrationExecutor(connection)
            executor.migrate(counter_migration)
            migrated_apps = executor.loader.project_state(counter_migration).apps
            MigratedCompany = migrated_apps.get_model("core", "CompanyProfile")
            self.assertEqual(MigratedCompany.objects.get(pk=company.pk).last_proposal_number, 12)
            self.assertEqual(MigratedCompany.objects.get(pk=empty.pk).last_proposal_number, 0)
            executor = MigrationExecutor(connection)
            executor.migrate(latest)
            self.assertEqual(Proposal.objects.create(company_id=company.pk, customer_id=customer.pk,
                                                   service_title="Next").number, 13)
        finally:
            MigrationExecutor(connection).migrate(latest)
