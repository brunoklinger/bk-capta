from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .forms import ProposalForm
from .models import CompanyProfile, Customer, Proposal, ProposalItem, ProposalTemplate


class GenericProposalEngineTests(TestCase):
    def setUp(self):
        self.template = ProposalTemplate.objects.create(
            name="Segmento teste",
            slug="segmento-teste",
            segment="Serviços especializados",
            labels={
                "service_title": "Projeto / serviço",
                "items_heading": "Entregáveis incluídos",
                "conditions_heading": "Condições comerciais",
                "additional_service": "Serviços complementares",
                "accept_cta": "Aprovar proposta",
                "unknown_key": "deve ser ignorada",
            },
            defaults={
                "warranty": "12 meses",
                "payment_terms": "50% na aprovação e 50% na entrega",
            },
        )
        self.user = User.objects.create_user("generic_engine")
        self.company = CompanyProfile.objects.create(
            user=self.user,
            trade_name="Empresa Genérica",
            business_segment="Serviços especializados",
            proposal_template=self.template,
        )
        self.customer = Customer.objects.create(
            company=self.company,
            name="Cliente Genérico",
            phone="00000000000",
        )

    def test_segment_is_data_and_template_overrides_only_known_labels(self):
        labels = self.company.proposal_labels
        self.assertEqual(self.company.business_segment, "Serviços especializados")
        self.assertEqual(labels["service_title"], "Projeto / serviço")
        self.assertEqual(labels["items_heading"], "Entregáveis incluídos")
        self.assertEqual(labels["customer"], "Cliente")
        self.assertNotIn("unknown_key", labels)

    def test_proposal_form_uses_template_labels_and_defaults(self):
        form = ProposalForm(company=self.company)
        self.assertEqual(form.fields["customer"].label, "Cliente")
        self.assertEqual(form.fields["service_title"].label, "Projeto / serviço")
        self.assertEqual(form.fields["installation_fee"].label, "Serviços complementares")
        self.assertEqual(form.fields["warranty"].initial, "12 meses")
        self.assertEqual(
            form.fields["payment_terms"].initial,
            "50% na aprovação e 50% na entrega",
        )

    def test_public_proposal_uses_template_copy_without_segment_conditionals(self):
        proposal = Proposal.objects.create(
            company=self.company,
            customer=self.customer,
            service_title="Projeto especial",
            installation_fee=100,
        )
        ProposalItem.objects.create(
            proposal=proposal,
            title="Entrega principal",
            quantity=1,
            unit_price=500,
        )
        response = self.client.get(reverse("public_proposal", args=[proposal.public_token]))
        self.assertContains(response, "Entregáveis incluídos")
        self.assertContains(response, "Condições comerciais")
        self.assertContains(response, "Serviços complementares")
        self.assertContains(response, "Aprovar proposta")

    def test_company_without_template_uses_generic_copy(self):
        other = CompanyProfile.objects.create(
            user=User.objects.create_user("generic_no_template"),
            trade_name="Sem Modelo",
            business_segment="Outro segmento qualquer",
        )
        labels = other.proposal_labels
        self.assertEqual(labels["customer"], "Cliente")
        self.assertEqual(labels["service_title"], "Título da proposta")
        self.assertEqual(labels["items_heading"], "O que está incluído")
        self.assertEqual(other.proposal_defaults, {})
