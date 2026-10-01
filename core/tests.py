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
