from datetime import timedelta

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Asset, CompanyProfile, Customer, Proposal, ServiceRecord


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
