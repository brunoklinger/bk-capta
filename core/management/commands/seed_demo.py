import secrets
import uuid
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from core.models import CompanyProfile, Customer, Proposal, ProposalItem, ProposalTemplate


class Command(BaseCommand):
    help = "Create an idempotent, fictional local demo (DEBUG=True only)."

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("The demo is only available locally with DEBUG=True.")

        password = None
        with transaction.atomic():
            user, created = User.objects.get_or_create(
                username="bkcapta_demo",
                defaults={"email": "demo@bkcapta.invalid", "first_name": "BK Capta Demo"},
            )
            if not created and (user.email != "demo@bkcapta.invalid" or user.is_staff or user.is_superuser):
                raise CommandError("The username bkcapta_demo is already used by a non-demo account.")
            if created:
                password = secrets.token_urlsafe(24)
                user.set_password(password)
                user.save(update_fields=["password"])

            climate_template = ProposalTemplate.objects.filter(slug="climatizacao", is_active=True).first()
            company, company_created = CompanyProfile.objects.get_or_create(user=user, defaults={
                "trade_name": "Clima Demo (ficticia)",
                "email": "contato@climademo.invalid",
                "address": "Endereco ficticio para demonstracao",
                "business_segment": "Climatização",
                "proposal_template": climate_template,
            })
            if not company_created:
                profile_updates = []
                if not company.business_segment:
                    company.business_segment = "Climatização"
                    profile_updates.append("business_segment")
                if not company.proposal_template_id and climate_template:
                    company.proposal_template = climate_template
                    profile_updates.append("proposal_template")
                if profile_updates:
                    company.save(update_fields=profile_updates)

            customer, _ = Customer.objects.get_or_create(company=company, name="Cliente Demo (ficticio)", defaults={
                "phone": "00000000000", "email": "cliente@exemplo.invalid",
                "notes": "Dados ficticios. Nao enviar mensagens para este numero.",
            })
            examples = (
                ("Instalacao de ar-condicionado (demo)", "Ar-condicionado split 12000 BTU", "2500.00", Proposal.Status.DRAFT),
                ("Manutencao preventiva (demo)", "Revisao e limpeza preventiva", "350.00", Proposal.Status.SENT),
                ("Higienizacao de equipamentos (demo)", "Higienizacao de evaporadora", "220.00", Proposal.Status.ACCEPTED),
            )
            for index, (title, item_title, price, status) in enumerate(examples):
                demo_token = uuid.uuid5(uuid.NAMESPACE_URL, f"bkcapta:local-demo:{company.pk}:{index}")
                proposal, created = Proposal.objects.get_or_create(company=company, public_token=demo_token, defaults={
                    "service_title": title,
                    "customer": customer,
                    "description": "Proposta ficticia para demonstrar o fluxo comercial do BK Capta.",
                    "valid_until": timezone.localdate() + timedelta(days=14),
                    "warranty": "90 dias", "deadline": "A combinar", "payment_terms": "A combinar",
                    "notes": "Exemplo sem dados reais.",
                })
                if created:
                    ProposalItem.objects.create(proposal=proposal, title=item_title,
                                                quantity=1, unit_price=Decimal(price))
                    if status != Proposal.Status.DRAFT:
                        proposal.transition(Proposal.Status.SENT)
                    if status == Proposal.Status.ACCEPTED:
                        proposal.mark_viewed()
                        proposal.transition(Proposal.Status.ACCEPTED)

        self.stdout.write(self.style.SUCCESS("Demo pronta: bkcapta_demo (dados ficticios)."))
        if password:
            self.stdout.write(f"Senha gerada para uso local: {password}")
        else:
            self.stdout.write("Senha e historico preservados. Para trocar a senha: manage.py changepassword bkcapta_demo")
        self.stdout.write("Login: /entrar/ | Painel: /")
        for proposal in company.proposals.order_by("number"):
            self.stdout.write(f"#{proposal.number}: {reverse('public_proposal', args=[proposal.public_token])}")
