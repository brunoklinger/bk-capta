from datetime import date, timedelta

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .forms import WarrantyServiceForm, maintenance_due_date
from .models import (
    Asset,
    CompanyProfile,
    Customer,
    MaintenanceSchedule,
    Proposal,
    ProposalTemplate,
    ServiceRecord,
)


class MaintenanceScheduleTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("maintenance_owner", password="Maintenance-123!")
        self.company = CompanyProfile.objects.create(
            user=self.user,
            trade_name="Empresa Manutenção",
        )
        self.customer = Customer.objects.create(
            company=self.company,
            name="Cliente Manutenção",
            phone="38999999999",
        )
        self.proposal = Proposal.objects.create(
            company=self.company,
            customer=self.customer,
            service_title="Manutenção preventiva",
            status=Proposal.Status.ACCEPTED,
        )

    def test_maintenance_due_date_handles_calendar_month_end(self):
        self.assertEqual(maintenance_due_date(date(2028, 1, 31), 1), date(2028, 2, 29))
        self.assertEqual(maintenance_due_date(date(2028, 8, 31), 6), date(2029, 2, 28))
        self.assertIsNone(maintenance_due_date(date(2028, 1, 1), ""))
        self.assertIsNone(maintenance_due_date(date(2028, 1, 1), "invalid"))

    def test_climate_template_default_prefills_six_months(self):
        template = ProposalTemplate.objects.create(
            name="Climatização teste",
            slug="climatizacao-maintenance-test",
            segment="Climatização",
            defaults={"maintenance_interval_months": 6},
        )
        self.company.proposal_template = template
        self.company.save()
        form = WarrantyServiceForm(company=self.company, proposal=self.proposal)
        self.assertEqual(form.fields["maintenance_interval_months"].initial, "6")
        self.assertIsNone(form.fields["maintenance_due_date"].initial)

    def test_warranty_flow_creates_one_schedule_for_created_service(self):
        self.client.force_login(self.user)
        service_date = timezone.localdate()
        response = self.client.post(
            reverse("proposal_warranty_create", args=[self.proposal.pk]),
            {
                "existing_asset": "",
                "asset_name": "Split 9000 BTUs",
                "brand": "LG",
                "model": "Inverter",
                "serial_number": "MAINT-001",
                "location": "Sala",
                "service_date": service_date.isoformat(),
                "service_title": "Instalação",
                "service_description": "",
                "warranty_text": "3 meses",
                "warranty_until": "",
                "maintenance_interval_months": "6",
                "maintenance_due_date": "",
                "notes": "",
            },
        )
        asset = Asset.objects.get(company=self.company)
        record = ServiceRecord.objects.get(asset=asset)
        schedule = MaintenanceSchedule.objects.get(asset=asset)
        self.assertRedirects(response, reverse("asset_detail", args=[asset.pk]))
        self.assertEqual(schedule.source_service_record, record)
        self.assertEqual(schedule.interval_months, 6)
        self.assertEqual(schedule.due_date, maintenance_due_date(service_date, 6))
        self.assertEqual(schedule.status, MaintenanceSchedule.Status.PENDING)

    def test_custom_maintenance_date_overrides_interval_calculation(self):
        self.client.force_login(self.user)
        service_date = timezone.localdate()
        custom = service_date + timedelta(days=100)
        self.client.post(
            reverse("proposal_warranty_create", args=[self.proposal.pk]),
            {
                "existing_asset": "",
                "asset_name": "Ativo custom",
                "brand": "",
                "model": "",
                "serial_number": "",
                "location": "",
                "service_date": service_date.isoformat(),
                "service_title": "Serviço",
                "service_description": "",
                "warranty_text": "",
                "warranty_until": "",
                "maintenance_interval_months": "6",
                "maintenance_due_date": custom.isoformat(),
                "notes": "",
            },
        )
        schedule = MaintenanceSchedule.objects.get()
        self.assertEqual(schedule.due_date, custom)
        self.assertEqual(schedule.interval_months, 6)

    def test_maintenance_before_service_date_is_rejected(self):
        self.client.force_login(self.user)
        service_date = timezone.localdate()
        response = self.client.post(
            reverse("proposal_warranty_create", args=[self.proposal.pk]),
            {
                "existing_asset": "",
                "asset_name": "Ativo inválido",
                "brand": "",
                "model": "",
                "serial_number": "",
                "location": "",
                "service_date": service_date.isoformat(),
                "service_title": "Serviço",
                "service_description": "",
                "warranty_text": "",
                "warranty_until": "",
                "maintenance_interval_months": "",
                "maintenance_due_date": (service_date - timedelta(days=1)).isoformat(),
                "notes": "",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].errors)
        self.assertFalse(MaintenanceSchedule.objects.exists())

    def test_contact_whatsapp_is_tenant_scoped_and_records_contact(self):
        asset = Asset.objects.create(
            company=self.company,
            customer=self.customer,
            name="Ar-condicionado",
        )
        schedule = MaintenanceSchedule.objects.create(
            asset=asset,
            due_date=timezone.localdate(),
        )
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("maintenance_contact_whatsapp", args=[schedule.pk])
        )
        self.assertEqual(response.status_code, 302)
        self.assertIn("https://wa.me/38999999999", response["Location"])
        schedule.refresh_from_db()
        self.assertEqual(schedule.contact_count, 1)
        self.assertIsNotNone(schedule.last_contacted_at)
        self.assertEqual(schedule.status, MaintenanceSchedule.Status.PENDING)

        other_user = User.objects.create_user("maintenance_other", password="Other-123!")
        CompanyProfile.objects.create(user=other_user, trade_name="Outra")
        self.client.force_login(other_user)
        self.assertEqual(
            self.client.post(
                reverse("maintenance_contact_whatsapp", args=[schedule.pk])
            ).status_code,
            404,
        )

    def test_dashboard_only_surfaces_due_within_30_days(self):
        asset = Asset.objects.create(
            company=self.company,
            customer=self.customer,
            name="Equipamento",
        )
        due = MaintenanceSchedule.objects.create(
            asset=asset,
            due_date=timezone.localdate() + timedelta(days=10),
        )
        MaintenanceSchedule.objects.create(
            asset=asset,
            due_date=timezone.localdate() + timedelta(days=60),
        )
        self.client.force_login(self.user)
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Manutenções para retomar")
        self.assertEqual(response.context["maintenance_count"], 1)
        self.assertEqual(
            list(response.context["maintenance_candidates"]),
            [due],
        )

    def test_complete_and_cancel_remove_items_from_pending_list(self):
        asset = Asset.objects.create(
            company=self.company,
            customer=self.customer,
            name="Equipamento",
        )
        completed = MaintenanceSchedule.objects.create(
            asset=asset,
            due_date=timezone.localdate(),
        )
        cancelled = MaintenanceSchedule.objects.create(
            asset=asset,
            due_date=timezone.localdate(),
        )
        self.client.force_login(self.user)

        self.client.post(reverse("maintenance_complete", args=[completed.pk]))
        self.client.post(reverse("maintenance_cancel", args=[cancelled.pk]))
        completed.refresh_from_db()
        cancelled.refresh_from_db()
        self.assertEqual(completed.status, MaintenanceSchedule.Status.COMPLETED)
        self.assertIsNotNone(completed.completed_at)
        self.assertEqual(cancelled.status, MaintenanceSchedule.Status.CANCELLED)
        self.assertIsNotNone(cancelled.cancelled_at)

        response = self.client.get(reverse("maintenance_list"))
        self.assertNotContains(response, completed.asset.name + " — concluída")
        self.assertFalse(
            MaintenanceSchedule.objects.filter(
                status=MaintenanceSchedule.Status.PENDING,
                pk__in=[completed.pk, cancelled.pk],
            ).exists()
        )

    def test_schedule_rejects_service_record_from_another_asset(self):
        other_customer = Customer.objects.create(
            company=self.company,
            name="Outro cliente",
            phone="1",
        )
        asset = Asset.objects.create(
            company=self.company,
            customer=self.customer,
            name="Ativo 1",
        )
        other_asset = Asset.objects.create(
            company=self.company,
            customer=other_customer,
            name="Ativo 2",
        )
        record = ServiceRecord.objects.create(
            asset=other_asset,
            title="Serviço",
        )
        with self.assertRaises(ValidationError):
            MaintenanceSchedule.objects.create(
                asset=asset,
                source_service_record=record,
                due_date=timezone.localdate() + timedelta(days=30),
            )

    def test_warranty_defaults_without_javascript_follow_submitted_choices(self):
        template = ProposalTemplate.objects.create(
            name="Retorno", slug="retorno-test", defaults={"maintenance_interval_months": 6},
        )
        self.company.proposal_template = template
        self.company.save()
        initial_form = WarrantyServiceForm(company=self.company, proposal=self.proposal)
        payload = {
            name: initial_form[name].value() or ""
            for name in initial_form.fields
        }
        payload.update(asset_name="Ativo", service_date="2028-08-31")
        form = WarrantyServiceForm(payload, company=self.company, proposal=self.proposal)
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["maintenance_due_date"], date(2029, 2, 28))
        payload["maintenance_interval_months"] = ""
        form = WarrantyServiceForm(payload, company=self.company, proposal=self.proposal)
        self.assertTrue(form.is_valid(), form.errors)
        record = form.save()
        self.assertFalse(MaintenanceSchedule.objects.filter(asset=record.asset).exists())

    def test_new_service_completes_only_due_schedules_for_its_asset(self):
        asset = Asset.objects.create(company=self.company, customer=self.customer, name="A")
        other = Asset.objects.create(company=self.company, customer=self.customer, name="B")
        today = timezone.localdate()
        due = MaintenanceSchedule.objects.create(asset=asset, due_date=today)
        future = MaintenanceSchedule.objects.create(asset=asset, due_date=today + timedelta(days=1))
        unrelated = MaintenanceSchedule.objects.create(asset=other, due_date=today)
        self.client.force_login(self.user)
        response = self.client.post(reverse("asset_service_create", args=[asset.pk]), {
            "service_date": today.isoformat(), "title": "Revisão", "maintenance_interval_months": "3",
        })
        self.assertEqual(response.status_code, 302)
        for obj in (due, future, unrelated):
            obj.refresh_from_db()
        self.assertEqual(due.status, MaintenanceSchedule.Status.COMPLETED)
        self.assertEqual(future.status, MaintenanceSchedule.Status.PENDING)
        self.assertEqual(unrelated.status, MaintenanceSchedule.Status.PENDING)
        record = ServiceRecord.objects.get(asset=asset)
        self.assertEqual(record.maintenance_schedule.due_date, maintenance_due_date(today, 3))

    def test_service_and_schedule_changes_roll_back_together(self):
        from unittest.mock import patch
        asset = Asset.objects.create(company=self.company, customer=self.customer, name="A")
        schedule = MaintenanceSchedule.objects.create(asset=asset, due_date=timezone.localdate())
        self.client.force_login(self.user)
        with patch("core.forms.MaintenanceSchedule.objects.create", side_effect=RuntimeError("test rollback")):
            with self.assertRaises(RuntimeError):
                self.client.post(reverse("asset_service_create", args=[asset.pk]), {
                    "service_date": timezone.localdate().isoformat(), "title": "Revisão",
                    "maintenance_interval_months": "6",
                })
        schedule.refresh_from_db()
        self.assertEqual(schedule.status, MaintenanceSchedule.Status.PENDING)
        self.assertIsNone(schedule.completed_at)
        self.assertFalse(ServiceRecord.objects.filter(asset=asset).exists())

    def test_maintenance_routes_require_login_post_csrf_and_company_scope(self):
        from django.test import Client
        asset = Asset.objects.create(company=self.company, customer=self.customer, name="Privado")
        schedule = MaintenanceSchedule.objects.create(asset=asset, due_date=timezone.localdate())
        actions = [reverse(name, args=[schedule.pk]) for name in (
            "maintenance_contact_whatsapp", "maintenance_complete", "maintenance_cancel",
        )]
        for url in [reverse("maintenance_list"), *actions]:
            self.assertEqual(self.client.get(url).status_code, 302)
        self.client.force_login(self.user)
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.user)
        for url in actions:
            self.assertEqual(self.client.get(url).status_code, 404)
            self.assertEqual(csrf_client.post(url).status_code, 403)
        other_user = User.objects.create_user("scope_owner")
        CompanyProfile.objects.create(user=other_user, trade_name="Outra empresa")
        self.client.force_login(other_user)
        self.assertNotContains(self.client.get(reverse("maintenance_list")), "Privado")
        self.assertEqual(self.client.get(reverse("dashboard")).context["maintenance_count"], 0)
        for url in actions:
            self.assertEqual(self.client.post(url).status_code, 404)
        schedule.refresh_from_db()
        self.assertEqual(schedule.status, MaintenanceSchedule.Status.PENDING)
        self.assertEqual(schedule.contact_count, 0)
