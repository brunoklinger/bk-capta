from datetime import date, timedelta
import uuid
from xml.etree import ElementTree

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase
from django.urls import reverse
from django.utils import timezone

from .forms import warranty_end_date
from .models import (
    Asset,
    CompanyProfile,
    Customer,
    Proposal,
    ProposalItem,
    ProposalTemplate,
    ServiceRecord,
)


class DigitalWarrantyTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("warranty_owner", password="Warranty-123!")
        self.company = CompanyProfile.objects.create(
            user=self.user,
            trade_name="Empresa Técnica",
            whatsapp="38999999999",
        )
        self.customer = Customer.objects.create(
            company=self.company,
            name="Cliente Privado",
            phone="38111111111",
            email="privado@example.com",
            document="123.456.789-00",
            address="Rua Secreta, 10",
        )
        self.proposal = Proposal.objects.create(
            company=self.company,
            customer=self.customer,
            service_title="Manutenção preventiva",
            description="Limpeza técnica e revisão geral",
            warranty="90 dias",
            status=Proposal.Status.ACCEPTED,
        )

    def warranty_payload(self, **overrides):
        payload = {
            "existing_asset": "",
            "asset_name": "Equipamento teste",
            "brand": "Marca X",
            "model": "Modelo Y",
            "serial_number": "SN-001",
            "location": "Sala técnica",
            "service_date": timezone.localdate().isoformat(),
            "service_title": "Manutenção preventiva",
            "service_description": "Limpeza e revisão",
            "warranty_text": "90 dias",
            "warranty_until": (timezone.localdate() + timedelta(days=90)).isoformat(),
            "notes": "Teste final aprovado",
        }
        payload.update(overrides)
        return payload

    def test_accepted_proposal_creates_asset_and_service_record(self):
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("proposal_warranty_create", args=[self.proposal.pk]),
            self.warranty_payload(),
        )
        asset = Asset.objects.get(company=self.company)
        record = ServiceRecord.objects.get(asset=asset)
        self.assertRedirects(response, reverse("asset_detail", args=[asset.pk]))
        self.assertEqual(asset.customer, self.customer)
        self.assertEqual(asset.serial_number, "SN-001")
        self.assertEqual(record.proposal, self.proposal)
        self.assertEqual(record.warranty_text, "90 dias")
        self.assertTrue(record.warranty_is_active)

    def test_existing_asset_can_receive_another_service(self):
        asset = Asset.objects.create(
            company=self.company,
            customer=self.customer,
            name="Ativo existente",
        )
        self.client.force_login(self.user)
        payload = self.warranty_payload(existing_asset=str(asset.pk), asset_name="")
        response = self.client.post(
            reverse("proposal_warranty_create", args=[self.proposal.pk]),
            payload,
        )
        self.assertRedirects(response, reverse("asset_detail", args=[asset.pk]))
        self.assertEqual(Asset.objects.filter(company=self.company).count(), 1)
        self.assertEqual(asset.service_records.count(), 1)

    def test_non_accepted_proposal_cannot_generate_warranty(self):
        proposal = Proposal.objects.create(
            company=self.company,
            customer=self.customer,
            service_title="Ainda aberta",
            status=Proposal.Status.VIEWED,
        )
        self.client.force_login(self.user)
        url = reverse("proposal_warranty_create", args=[proposal.pk])
        response = self.client.post(url, self.warranty_payload())
        self.assertRedirects(response, reverse("proposal_detail", args=[proposal.pk]))
        self.assertFalse(Asset.objects.exists())
        self.assertFalse(ServiceRecord.objects.exists())


    def test_warranty_form_prefills_date_asset_and_validity(self):
        ProposalItem.objects.create(
            proposal=self.proposal,
            title="AR CONDICIONADO",
            description="9000 BTU",
            quantity=1,
            unit_price=100,
        )
        self.proposal.warranty = "3 MESES"
        self.proposal.save(update_fields=["warranty"])
        self.client.force_login(self.user)

        response = self.client.get(
            reverse("proposal_warranty_create", args=[self.proposal.pk])
        )
        self.assertEqual(response.status_code, 200)
        form = response.context["form"]
        today = timezone.localdate()
        self.assertEqual(form.fields["service_date"].initial, today)
        self.assertEqual(form.fields["asset_name"].initial, "AR CONDICIONADO 9000 BTU")
        self.assertEqual(form.fields["warranty_text"].initial, "3 MESES")
        self.assertEqual(
            form.fields["warranty_until"].initial,
            warranty_end_date(today, "3 MESES"),
        )
        self.assertContains(response, today.isoformat())
        self.assertContains(response, warranty_end_date(today, "3 MESES").isoformat())

    def test_missing_warranty_until_is_calculated_on_submit(self):
        service_date = timezone.localdate()
        payload = self.warranty_payload(
            service_date=service_date.isoformat(),
            warranty_text="3 MESES",
            warranty_until="",
        )
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("proposal_warranty_create", args=[self.proposal.pk]),
            payload,
        )
        self.assertEqual(response.status_code, 302)
        record = ServiceRecord.objects.get()
        self.assertEqual(
            record.warranty_until,
            warranty_end_date(service_date, "3 MESES"),
        )

    def test_warranty_date_parser_handles_days_months_years_and_unknown_text(self):
        base = date(2028, 1, 31)
        self.assertEqual(warranty_end_date(base, "90 dias"), base + timedelta(days=90))
        self.assertEqual(
            warranty_end_date(base, "3 meses"),
            date(2028, 4, 30),
        )
        leap = date(2028, 2, 29)
        self.assertEqual(
            warranty_end_date(leap, "1 ano"),
            date(2029, 2, 28),
        )
        self.assertIsNone(warranty_end_date(base, "consulte as condições"))

    def test_template_controls_asset_terminology_without_segment_rule(self):
        template = ProposalTemplate.objects.create(
            name="Climatização",
            slug="climatizacao-test",
            segment="Climatização",
            labels={
                "asset_label": "Equipamento",
                "asset_plural_label": "Equipamentos",
                "asset_location_label": "Local de instalação",
            },
        )
        self.company.proposal_template = template
        self.company.save()
        self.client.force_login(self.user)

        response = self.client.get(
            reverse("proposal_warranty_create", args=[self.proposal.pk])
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "EQUIPAMENTO")
        self.assertNotContains(response, "EQUIPAMENTO / ATIVO")
        self.assertEqual(response.context["form"].fields["asset_name"].label, "Equipamento")
        self.assertEqual(
            response.context["form"].fields["location"].label,
            "Local de instalação",
        )

    def test_public_history_exposes_technical_history_but_not_customer_private_data(self):
        asset = Asset.objects.create(
            company=self.company,
            customer=self.customer,
            name="Split 9000 BTUs",
            brand="Marca X",
            model="Inverter",
            serial_number="SERIE-ABC",
        )
        ServiceRecord.objects.create(
            asset=asset,
            proposal=self.proposal,
            title="Higienização",
            description="Limpeza completa",
            warranty_text="90 dias",
            warranty_until=timezone.localdate() + timedelta(days=90),
        )
        response = self.client.get(reverse("public_asset_history", args=[asset.public_token]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Split 9000 BTUs")
        self.assertContains(response, "Higienização")
        self.assertContains(response, "SERIE-ABC")
        self.assertNotContains(response, self.customer.phone)
        self.assertNotContains(response, self.customer.email)
        self.assertNotContains(response, self.customer.document)
        self.assertNotContains(response, self.customer.address)
        self.assertNotContains(response, self.customer.name)


    def test_public_certificate_is_verifiable_and_private(self):
        asset = Asset.objects.create(
            company=self.company,
            customer=self.customer,
            name="Equipamento certificado",
            serial_number="CERT-001",
        )
        record = ServiceRecord.objects.create(
            asset=asset,
            proposal=self.proposal,
            title="Serviço certificado",
            description="Serviço documentado",
            warranty_text="90 dias",
            warranty_until=timezone.localdate() + timedelta(days=90),
        )
        response = self.client.get(
            reverse("public_service_certificate", args=[record.certificate_token])
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "CERTIFICADO DIGITAL DE GARANTIA")
        self.assertContains(response, "Serviço certificado")
        self.assertContains(response, str(record.certificate_token))
        self.assertContains(response, "CERT-001")
        self.assertNotContains(response, self.customer.name)
        self.assertNotContains(response, self.customer.phone)
        self.assertNotContains(response, self.customer.document)


    def test_printable_label_is_private_tenant_scoped_and_hides_customer_data(self):
        asset = Asset.objects.create(
            company=self.company,
            customer=self.customer,
            name="Split Etiqueta",
            serial_number="EQ-QR-001",
        )
        url = reverse("asset_label_print", args=[asset.pk])

        anonymous = self.client.get(url)
        self.assertEqual(anonymous.status_code, 302)

        self.client.force_login(self.user)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Etiqueta 60 × 40 mm")
        self.assertContains(response, "Split Etiqueta")
        self.assertContains(response, "EQ-QR-001")
        self.assertContains(response, reverse("asset_qr", args=[asset.public_token]))
        self.assertContains(response, "Imprimir etiqueta")
        for value in (
            self.customer.name,
            self.customer.phone,
            self.customer.email,
            self.customer.document,
            self.customer.address,
        ):
            self.assertNotContains(response, value)

        other_user = User.objects.create_user("label_other", password="Other-123!")
        CompanyProfile.objects.create(user=other_user, trade_name="Outra empresa")
        self.client.force_login(other_user)
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_qr_endpoint_returns_svg_for_public_history(self):
        asset = Asset.objects.create(
            company=self.company,
            customer=self.customer,
            name="Equipamento QR",
        )
        response = self.client.get(reverse("asset_qr", args=[asset.public_token]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "image/svg+xml")
        self.assertIn(b"<svg", response.content)
        root = ElementTree.fromstring(response.content)
        self.assertEqual(root.tag, "{http://www.w3.org/2000/svg}svg")
        self.assertTrue(root.findall(".//{http://www.w3.org/2000/svg}path"))

    def test_asset_private_pages_are_tenant_isolated(self):
        asset = Asset.objects.create(
            company=self.company,
            customer=self.customer,
            name="Ativo protegido",
        )
        other_user = User.objects.create_user("warranty_other", password="Other-123!")
        other_company = CompanyProfile.objects.create(user=other_user, trade_name="Outra empresa")
        self.client.force_login(other_user)

        self.assertEqual(self.client.get(reverse("asset_detail", args=[asset.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("asset_service_create", args=[asset.pk])).status_code, 404)
        response = self.client.get(reverse("asset_list"))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Ativo protegido")
        self.assertEqual(Asset.objects.filter(company=other_company).count(), 0)

    def test_service_record_rejects_cross_company_proposal(self):
        asset = Asset.objects.create(
            company=self.company,
            customer=self.customer,
            name="Ativo",
        )
        other_user = User.objects.create_user("cross_company")
        other_company = CompanyProfile.objects.create(user=other_user, trade_name="Outra")
        other_customer = Customer.objects.create(company=other_company, name="Outro cliente", phone="1")
        other_proposal = Proposal.objects.create(
            company=other_company,
            customer=other_customer,
            service_title="Outro serviço",
        )
        with self.assertRaises(ValidationError):
            ServiceRecord.objects.create(
                asset=asset,
                proposal=other_proposal,
                title="Inválido",
            )

    def test_asset_rejects_customer_from_another_company(self):
        other_company = CompanyProfile.objects.create(
            user=User.objects.create_user("asset_cross"),
            trade_name="Outra",
        )
        other_customer = Customer.objects.create(company=other_company, name="Outro", phone="1")
        with self.assertRaises(ValidationError):
            Asset.objects.create(
                company=self.company,
                customer=other_customer,
                name="Inválido",
            )

    def test_add_service_to_existing_asset(self):
        asset = Asset.objects.create(
            company=self.company,
            customer=self.customer,
            name="Ativo recorrente",
        )
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("asset_service_create", args=[asset.pk]),
            {
                "service_date": timezone.localdate().isoformat(),
                "title": "Nova revisão",
                "description": "Revisão futura",
                "warranty_text": "30 dias",
                "warranty_until": (timezone.localdate() + timedelta(days=30)).isoformat(),
                "notes": "",
            },
        )
        self.assertRedirects(response, reverse("asset_detail", args=[asset.pk]))
        self.assertEqual(asset.service_records.count(), 1)
        self.assertEqual(asset.service_records.get().title, "Nova revisão")

    def test_model_rejects_all_non_accepted_source_proposals(self):
        asset = Asset.objects.create(company=self.company, customer=self.customer, name="Ativo")
        for status in Proposal.Status.values:
            if status == Proposal.Status.ACCEPTED:
                continue
            with self.subTest(status=status):
                proposal = Proposal.objects.create(
                    company=self.company, customer=self.customer, service_title=status, status=status,
                )
                with self.assertRaises(ValidationError):
                    ServiceRecord.objects.create(asset=asset, proposal=proposal, title="Inválido")
        self.assertFalse(ServiceRecord.objects.exists())

    def test_same_company_different_customer_is_rejected(self):
        customer = Customer.objects.create(company=self.company, name="Outro", phone="1")
        asset = Asset.objects.create(company=self.company, customer=customer, name="Outro ativo")
        with self.assertRaises(ValidationError):
            ServiceRecord.objects.create(asset=asset, proposal=self.proposal, title="Inválido")
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("proposal_warranty_create", args=[self.proposal.pk]),
            self.warranty_payload(existing_asset=asset.pk),
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].errors)
        self.assertFalse(ServiceRecord.objects.exists())

    def test_foreign_asset_selection_and_private_posts_are_rejected(self):
        company = CompanyProfile.objects.create(user=User.objects.create_user("foreign_warranty"), trade_name="Foreign")
        customer = Customer.objects.create(company=company, name="Foreign", phone="1")
        asset = Asset.objects.create(company=company, customer=customer, name="Foreign")
        proposal = Proposal.objects.create(company=company, customer=customer, service_title="Foreign", status="ACCEPTED")
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("proposal_warranty_create", args=[self.proposal.pk]),
            self.warranty_payload(existing_asset=asset.pk),
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].errors)
        self.assertEqual(self.client.post(reverse("asset_service_create", args=[asset.pk]), {}).status_code, 404)
        self.assertEqual(self.client.post(reverse("proposal_warranty_create", args=[proposal.pk]), self.warranty_payload()).status_code, 404)
        self.assertFalse(ServiceRecord.objects.exists())

    def test_reused_asset_has_multiple_services_and_unique_stable_certificates(self):
        asset = Asset.objects.create(company=self.company, customer=self.customer, name="Recorrente")
        self.client.force_login(self.user)
        for title in ("Primeiro serviço", "Segundo serviço"):
            response = self.client.post(
                reverse("proposal_warranty_create", args=[self.proposal.pk]),
                self.warranty_payload(existing_asset=asset.pk, service_title=title),
            )
            self.assertRedirects(response, reverse("asset_detail", args=[asset.pk]))
        self.assertEqual(Asset.objects.count(), 1)
        records = list(asset.service_records.all())
        self.assertEqual(len(records), 2)
        self.assertNotEqual(records[0].certificate_token, records[1].certificate_token)
        token = records[0].certificate_token
        records[0].title = "Título atualizado"
        records[0].save()
        records[0].refresh_from_db()
        self.assertEqual(records[0].certificate_token, token)
        self.assertIsInstance(token, uuid.UUID)

    def test_public_pages_hide_private_notes_location_and_customer_fields(self):
        private = " ".join((self.customer.name, self.customer.phone, self.customer.email,
                            self.customer.document, self.customer.address))
        asset = Asset.objects.create(company=self.company, customer=self.customer, name="Ativo", location=private, notes=private)
        record = ServiceRecord.objects.create(asset=asset, proposal=self.proposal, title="Serviço", notes=private)
        for route, token in (("public_asset_history", asset.public_token), ("public_service_certificate", record.certificate_token)):
            response = self.client.get(reverse(route, args=[token]))
            self.assertEqual(response.status_code, 200)
            for value in (self.customer.name, self.customer.phone, self.customer.email, self.customer.document, self.customer.address):
                self.assertNotContains(response, value)

    def test_public_routes_require_uuid_and_active_asset(self):
        asset = Asset.objects.create(company=self.company, customer=self.customer, name="Ativo")
        record = ServiceRecord.objects.create(asset=asset, title="Serviço")
        urls = (reverse("public_asset_history", args=[asset.public_token]),
                reverse("public_service_certificate", args=[record.certificate_token]),
                reverse("asset_qr", args=[asset.public_token]))
        for url in urls:
            self.assertEqual(self.client.get(url).status_code, 200)
        for url in ("/historico/1/", "/historico/1/qr.svg", "/certificado/1/",
                    reverse("public_asset_history", args=[uuid.uuid4()]),
                    reverse("public_service_certificate", args=[uuid.uuid4()])):
            self.assertEqual(self.client.get(url).status_code, 404)
        asset.is_active = False
        asset.save()
        for url in urls:
            self.assertEqual(self.client.get(url).status_code, 404)


class WarrantyMigrationTests(TransactionTestCase):
    def test_0005_preserves_existing_data_and_creates_assets_and_certificates(self):
        before = [("core", "0004_proposal_follow_up")]
        after = [("core", "0005_asset_service_record")]
        executor = MigrationExecutor(connection)
        latest = executor.loader.graph.leaf_nodes()
        self.addCleanup(lambda: MigrationExecutor(connection).migrate(latest))
        executor.migrate(before)
        apps = executor.loader.project_state(before).apps
        user = apps.get_model("auth", "User").objects.create(username="legacy_warranty")
        company = apps.get_model("core", "CompanyProfile").objects.create(user=user, trade_name="Legacy", last_proposal_number=11)
        customer = apps.get_model("core", "Customer").objects.create(company=company, name="Private", phone="123")
        moment = timezone.now()
        proposal = apps.get_model("core", "Proposal").objects.create(
            company=company, customer=customer, number=11, service_title="Legacy", status="ACCEPTED", follow_up_at=moment,
        )
        event = apps.get_model("core", "ProposalEvent").objects.create(proposal=proposal, event="FOLLOW_UP")
        executor = MigrationExecutor(connection)
        executor.migrate(after)
        apps = executor.loader.project_state(after).apps
        migrated = apps.get_model("core", "Proposal").objects.get(pk=proposal.pk)
        self.assertEqual(migrated.follow_up_at, moment)
        self.assertEqual(migrated.public_token, proposal.public_token)
        self.assertEqual(migrated.status, "ACCEPTED")
        self.assertEqual(apps.get_model("core", "CompanyProfile").objects.get(pk=company.pk).last_proposal_number, 11)
        self.assertEqual(apps.get_model("core", "ProposalEvent").objects.get(pk=event.pk).event, "FOLLOW_UP")
        AssetModel = apps.get_model("core", "Asset")
        RecordModel = apps.get_model("core", "ServiceRecord")
        self.assertFalse(AssetModel.objects.exists())
        self.assertFalse(RecordModel.objects.exists())
        asset = AssetModel.objects.create(company_id=company.pk, customer_id=customer.pk, name="Migrated asset")
        first = RecordModel.objects.create(asset=asset, proposal_id=proposal.pk, title="First")
        second = RecordModel.objects.create(asset=asset, title="Second")
        self.assertNotEqual(first.certificate_token, second.certificate_token)
