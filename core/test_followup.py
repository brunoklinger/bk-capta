from datetime import timedelta

from django.contrib.auth.models import User
from django.test import TestCase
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
        self.assertNotContains(response, "Ainda cedo")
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
