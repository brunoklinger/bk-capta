from datetime import timedelta
from concurrent.futures import ThreadPoolExecutor
from time import sleep

from django.contrib.auth.models import User
from django.db import connection, close_old_connections, OperationalError
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase
from django.urls import reverse
from django.utils import timezone

from .models import CompanyProfile, Customer, Proposal, ProposalEvent


class ProposalFollowUpTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("followup_owner", password="Followup-123!")
        self.company = CompanyProfile.objects.create(user=self.user, trade_name="Empresa Follow-up")
        self.customer = Customer.objects.create(
            company=self.company,
            name="Cliente Follow-up",
            phone="38999999999",
        )
        self.proposal = Proposal.objects.create(
            company=self.company,
            customer=self.customer,
            service_title="Serviço teste",
        )

    def make_viewed(self, hours_ago=25):
        moment = timezone.now() - timedelta(hours=hours_ago)
        Proposal.objects.filter(pk=self.proposal.pk).update(
            status=Proposal.Status.VIEWED,
            first_viewed_at=moment,
            last_viewed_at=moment,
            view_count=1,
        )
        self.proposal.refresh_from_db()
        return moment

    def test_follow_up_becomes_due_after_24_hours(self):
        self.make_viewed(hours_ago=25)
        self.assertTrue(self.proposal.can_follow_up())

    def test_follow_up_is_not_due_before_24_hours(self):
        self.make_viewed(hours_ago=23)
        self.assertFalse(self.proposal.can_follow_up())

    def test_follow_up_is_recorded_once(self):
        self.make_viewed()
        self.assertTrue(self.proposal.mark_follow_up())
        self.proposal.refresh_from_db()
        first_timestamp = self.proposal.follow_up_at
        self.assertIsNotNone(first_timestamp)
        self.assertEqual(
            self.proposal.events.filter(event=ProposalEvent.Event.FOLLOW_UP).count(),
            1,
        )

        self.assertFalse(self.proposal.mark_follow_up())
        self.proposal.refresh_from_db()
        self.assertEqual(self.proposal.follow_up_at, first_timestamp)
        self.assertEqual(
            self.proposal.events.filter(event=ProposalEvent.Event.FOLLOW_UP).count(),
            1,
        )

    def test_terminal_or_unviewed_proposals_never_need_follow_up(self):
        self.assertFalse(self.proposal.can_follow_up())
        for status in (
            Proposal.Status.ACCEPTED,
            Proposal.Status.DECLINED,
            Proposal.Status.EXPIRED,
        ):
            with self.subTest(status=status):
                proposal = Proposal.objects.create(
                    company=self.company,
                    customer=self.customer,
                    service_title=f"Terminal {status}",
                    status=status,
                )
                old = timezone.now() - timedelta(days=2)
                Proposal.objects.filter(pk=proposal.pk).update(
                    first_viewed_at=old,
                    last_viewed_at=old,
                    view_count=1,
                )
                proposal.refresh_from_db()
                self.assertFalse(proposal.can_follow_up())

    def test_dashboard_only_lists_due_open_follow_ups(self):
        self.make_viewed()
        other = Proposal.objects.create(
            company=self.company,
            customer=self.customer,
            service_title="Ainda cedo",
        )
        recent = timezone.now() - timedelta(hours=2)
        Proposal.objects.filter(pk=other.pk).update(
            status=Proposal.Status.VIEWED,
            first_viewed_at=recent,
            last_viewed_at=recent,
            view_count=1,
        )
        self.client.force_login(self.user)
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Oportunidades de follow-up")
        self.assertContains(response, "Serviço teste")
        self.assertEqual(
            [proposal.pk for proposal in response.context["follow_up_candidates"]],
            [self.proposal.pk],
        )
        self.assertNotContains(response, reverse("proposal_follow_up_whatsapp", args=[other.pk]))
        self.assertEqual(response.context["follow_up_count"], 1)

    def test_follow_up_route_opens_whatsapp_and_records_action(self):
        self.make_viewed()
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("proposal_follow_up_whatsapp", args=[self.proposal.pk])
        )
        self.assertEqual(response.status_code, 302)
        self.assertIn("https://wa.me/38999999999", response["Location"])
        self.assertIn("proposta%20%231", response["Location"])
        self.proposal.refresh_from_db()
        self.assertIsNotNone(self.proposal.follow_up_at)
        self.assertEqual(
            self.proposal.events.filter(event=ProposalEvent.Event.FOLLOW_UP).count(),
            1,
        )

    def test_follow_up_route_respects_tenancy(self):
        self.make_viewed()
        other_user = User.objects.create_user("followup_other")
        CompanyProfile.objects.create(user=other_user, trade_name="Outra empresa")
        self.client.force_login(other_user)
        response = self.client.post(
            reverse("proposal_follow_up_whatsapp", args=[self.proposal.pk])
        )
        self.assertEqual(response.status_code, 404)
        self.proposal.refresh_from_db()
        self.assertIsNone(self.proposal.follow_up_at)

    def test_exact_24_hour_boundary_uses_last_view(self):
        now = timezone.now()
        self.make_viewed(hours_ago=48)
        Proposal.objects.filter(pk=self.proposal.pk).update(last_viewed_at=now - timedelta(hours=24))
        self.proposal.refresh_from_db()
        self.assertTrue(self.proposal.can_follow_up(now=now))
        self.assertFalse(self.proposal.can_follow_up(now=now - timedelta(microseconds=1)))

    def test_route_blocks_terminal_recent_unviewed_and_overdue_proposals(self):
        self.client.force_login(self.user)
        for scenario in ("ACCEPTED", "DECLINED", "EXPIRED", "recent", "unviewed", "overdue"):
            with self.subTest(scenario=scenario):
                proposal = Proposal.objects.create(
                    company=self.company, customer=self.customer, service_title=scenario,
                )
                old = timezone.now() - timedelta(hours=48)
                values = {"status": Proposal.Status.VIEWED, "first_viewed_at": old, "last_viewed_at": old}
                if scenario in Proposal.TERMINAL_STATUSES:
                    values["status"] = scenario
                elif scenario == "recent":
                    values["last_viewed_at"] = timezone.now() - timedelta(hours=23)
                elif scenario == "unviewed":
                    values = {"status": Proposal.Status.DRAFT}
                else:
                    values["valid_until"] = timezone.localdate() - timedelta(days=1)
                Proposal.objects.filter(pk=proposal.pk).update(**values)
                response = self.client.post(reverse("proposal_follow_up_whatsapp", args=[proposal.pk]))
                self.assertRedirects(response, reverse("proposal_detail", args=[proposal.pk]))
                proposal.refresh_from_db()
                self.assertIsNone(proposal.follow_up_at)
                self.assertFalse(proposal.events.filter(event=ProposalEvent.Event.FOLLOW_UP).exists())

    def test_route_repeated_post_and_get_do_not_create_extra_events(self):
        self.make_viewed()
        self.client.force_login(self.user)
        url = reverse("proposal_follow_up_whatsapp", args=[self.proposal.pk])
        self.assertEqual(self.client.get(url).status_code, 404)
        self.proposal.refresh_from_db()
        self.assertIsNone(self.proposal.follow_up_at)
        self.client.post(url)
        self.proposal.refresh_from_db()
        first = self.proposal.follow_up_at
        self.assertRedirects(self.client.post(url), reverse("proposal_detail", args=[self.proposal.pk]))
        self.proposal.refresh_from_db()
        self.assertEqual(self.proposal.follow_up_at, first)
        self.assertEqual(self.proposal.events.filter(event=ProposalEvent.Event.FOLLOW_UP).count(), 1)

    def test_stale_instance_cannot_follow_up_after_new_view_or_decision(self):
        self.make_viewed()
        Proposal.objects.filter(pk=self.proposal.pk).update(last_viewed_at=timezone.now())
        self.assertFalse(self.proposal.mark_follow_up())
        self.make_viewed()
        Proposal.objects.filter(pk=self.proposal.pk).update(status=Proposal.Status.ACCEPTED)
        self.assertFalse(self.proposal.mark_follow_up())
        self.assertFalse(self.proposal.events.filter(event=ProposalEvent.Event.FOLLOW_UP).exists())

    def test_dashboard_excludes_foreign_terminal_overdue_and_completed_follow_ups(self):
        self.make_viewed()
        foreign_company = CompanyProfile.objects.create(
            user=User.objects.create_user("foreign_dashboard"), trade_name="Foreign",
        )
        foreign_customer = Customer.objects.create(company=foreign_company, name="Foreign", phone="1")
        old = timezone.now() - timedelta(days=2)
        for scenario in ("foreign", "ACCEPTED", "DECLINED", "EXPIRED", "overdue", "completed"):
            proposal = Proposal.objects.create(
                company=foreign_company if scenario == "foreign" else self.company,
                customer=foreign_customer if scenario == "foreign" else self.customer,
                service_title=scenario,
            )
            values = {"status": Proposal.Status.VIEWED, "last_viewed_at": old}
            if scenario in Proposal.TERMINAL_STATUSES:
                values["status"] = scenario
            elif scenario == "overdue":
                values["valid_until"] = timezone.localdate() - timedelta(days=1)
            elif scenario == "completed":
                values["follow_up_at"] = timezone.now()
            Proposal.objects.filter(pk=proposal.pk).update(**values)
        self.client.force_login(self.user)
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.context["follow_up_count"], 1)
        self.assertEqual([p.pk for p in response.context["follow_up_candidates"]], [self.proposal.pk])
        self.assertNotContains(response, "Foreign")


class FollowUpTransactionTests(TransactionTestCase):
    def test_parallel_follow_ups_record_one_event(self):
        company = CompanyProfile.objects.create(user=User.objects.create_user("parallel_followup"), trade_name="Parallel")
        customer = Customer.objects.create(company=company, name="Customer", phone="1")
        proposal = Proposal.objects.create(company=company, customer=customer, service_title="Parallel")
        Proposal.objects.filter(pk=proposal.pk).update(
            status=Proposal.Status.VIEWED, last_viewed_at=timezone.now() - timedelta(days=2),
        )

        def follow_up(_):
            close_old_connections()
            try:
                for attempt in range(100):
                    try:
                        return Proposal.objects.get(pk=proposal.pk).mark_follow_up()
                    except OperationalError as exc:
                        if connection.vendor != "sqlite" or "locked" not in str(exc).lower():
                            raise
                        sleep(0.01)
                raise AssertionError("Concurrent follow-up did not complete")
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(follow_up, range(8)))
        self.assertEqual(sum(results), 1)
        self.assertEqual(proposal.events.filter(event=ProposalEvent.Event.FOLLOW_UP).count(), 1)

    def test_migration_preserves_proposals_and_existing_events(self):
        before = [("core", "0003_generic_proposal_engine")]
        after = [("core", "0004_proposal_follow_up")]
        executor = MigrationExecutor(connection)
        latest = executor.loader.graph.leaf_nodes()
        self.addCleanup(lambda: MigrationExecutor(connection).migrate(latest))
        executor.migrate(before)
        apps = executor.loader.project_state(before).apps
        user = apps.get_model("auth", "User").objects.create(username="legacy_followup")
        company = apps.get_model("core", "CompanyProfile").objects.create(user=user, trade_name="Legacy")
        customer = apps.get_model("core", "Customer").objects.create(company=company, name="Legacy", phone="1")
        proposal = apps.get_model("core", "Proposal").objects.create(
            company=company, customer=customer, number=7, service_title="Legacy", status="VIEWED",
        )
        event = apps.get_model("core", "ProposalEvent").objects.create(proposal=proposal, event="VIEWED")
        executor = MigrationExecutor(connection)
        executor.migrate(after)
        apps = executor.loader.project_state(after).apps
        migrated = apps.get_model("core", "Proposal").objects.get(pk=proposal.pk)
        self.assertIsNone(migrated.follow_up_at)
        self.assertEqual(migrated.number, 7)
        self.assertEqual(migrated.status, "VIEWED")
        Event = apps.get_model("core", "ProposalEvent")
        self.assertEqual(Event.objects.get(pk=event.pk).event, "VIEWED")
        self.assertIn(("FOLLOW_UP", "Follow-up iniciado"), Event._meta.get_field("event").choices)
