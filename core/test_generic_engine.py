from django.contrib.auth.models import User
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase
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
        self.assertEqual(form["warranty"].value(), "12 meses")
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

    def test_defaults_preserve_explicit_initial_and_existing_proposals(self):
        form = ProposalForm(company=self.company, initial={"warranty": ""})
        self.assertEqual(form["warranty"].value(), "")
        proposal = Proposal.objects.create(
            company=self.company, customer=self.customer, service_title="Existente",
            warranty="", payment_terms="Pagamento original",
        )
        form = ProposalForm(company=self.company, instance=proposal)
        self.assertEqual(form["warranty"].value(), "")
        self.assertEqual(form["payment_terms"].value(), "Pagamento original")

    def test_bound_form_does_not_replace_submitted_values_with_defaults(self):
        form = ProposalForm(
            company=self.company,
            data={"customer": self.customer.pk, "service_title": "Nova",
                  "warranty": "", "payment_terms": "", "installation_fee": "0",
                  "discount": "0"},
        )
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["warranty"], "")
        self.assertEqual(form.cleaned_data["payment_terms"], "")

    def test_non_object_configuration_falls_back_to_generic_values(self):
        for value in (["invalid"], "invalid", 1):
            with self.subTest(value=value):
                self.template.labels = value
                self.template.defaults = value
                self.assertEqual(self.company.proposal_labels["service_title"], "Título da proposta")
                self.assertEqual(self.company.proposal_defaults, {})

    def test_deleting_template_preserves_company_and_generic_fallback(self):
        self.template.delete()
        self.company.refresh_from_db()
        self.assertIsNone(self.company.proposal_template_id)
        self.assertEqual(self.company.business_segment, "Serviços especializados")
        self.assertEqual(self.company.proposal_defaults, {})


class GenericProposalMigrationTests(TransactionTestCase):
    def test_upgrade_preserves_legacy_data_and_seeds_templates(self):
        before = [("core", "0002_companyprofile_last_proposal_number")]
        after = [("core", "0003_generic_proposal_engine")]
        executor = MigrationExecutor(connection)
        latest = executor.loader.graph.leaf_nodes()
        self.addCleanup(lambda: MigrationExecutor(connection).migrate(latest))
        executor.migrate(before)
        apps = executor.loader.project_state(before).apps
        user = apps.get_model("auth", "User").objects.create(username="legacy_generic")
        company = apps.get_model("core", "CompanyProfile").objects.create(
            user=user, trade_name="Legacy", last_proposal_number=17,
        )
        customer = apps.get_model("core", "Customer").objects.create(
            company=company, name="Cliente", phone="1",
        )
        proposal = apps.get_model("core", "Proposal").objects.create(
            company=company, customer=customer, number=17, service_title="Original",
            warranty="Garantia original", installation_fee="125.50",
        )
        executor = MigrationExecutor(connection)
        executor.migrate(after)
        apps = executor.loader.project_state(after).apps
        migrated_company = apps.get_model("core", "CompanyProfile").objects.get(pk=company.pk)
        self.assertEqual(migrated_company.business_segment, "")
        self.assertIsNone(migrated_company.proposal_template_id)
        self.assertEqual(migrated_company.last_proposal_number, 17)
        migrated_proposal = apps.get_model("core", "Proposal").objects.get(pk=proposal.pk)
        self.assertEqual(migrated_proposal.service_title, "Original")
        self.assertEqual(migrated_proposal.warranty, "Garantia original")
        self.assertEqual(str(migrated_proposal.installation_fee), "125.50")
        templates = apps.get_model("core", "ProposalTemplate").objects
        self.assertEqual(templates.count(), 2)
        self.assertEqual(templates.get(slug="geral").labels, {})
        self.assertEqual(templates.get(slug="climatizacao").defaults, {"warranty": "90 dias"})
