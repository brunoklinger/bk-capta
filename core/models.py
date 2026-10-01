import uuid
from decimal import Decimal
from django.contrib.auth.models import User
from django.core.validators import RegexValidator
from django.db import models
from django.db.models import Max
from django.utils import timezone


hex_color_validator = RegexValidator(
    regex=r"^#[0-9A-Fa-f]{6}$",
    message="Use uma cor hexadecimal no formato #071A3A.",
)


class CompanyProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="company")
    trade_name = models.CharField("Nome fantasia", max_length=160)
    legal_name = models.CharField("Razão social", max_length=180, blank=True)
    cnpj = models.CharField("CNPJ", max_length=24, blank=True)
    phone = models.CharField("Telefone", max_length=30, blank=True)
    whatsapp = models.CharField("WhatsApp", max_length=30, blank=True)
    email = models.EmailField("E-mail comercial", blank=True)
    address = models.CharField("Endereço", max_length=255, blank=True)
    instagram = models.CharField("Instagram", max_length=100, blank=True)
    website = models.URLField("Site", blank=True)
    logo = models.ImageField("Logo", upload_to="logos/", blank=True, null=True)
    primary_color = models.CharField("Cor principal", max_length=7, default="#071A3A", validators=[hex_color_validator])
    secondary_color = models.CharField("Cor secundária", max_length=7, default="#00D4FF", validators=[hex_color_validator])
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.trade_name


class Customer(models.Model):
    company = models.ForeignKey(CompanyProfile, on_delete=models.CASCADE, related_name="customers")
    name = models.CharField("Nome", max_length=160)
    phone = models.CharField("Telefone/WhatsApp", max_length=30)
    email = models.EmailField("E-mail", blank=True)
    document = models.CharField("CPF/CNPJ", max_length=24, blank=True)
    address = models.CharField("Endereço", max_length=255, blank=True)
    notes = models.TextField("Observações", blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Proposal(models.Model):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Rascunho"
        SENT = "SENT", "Enviada"
        VIEWED = "VIEWED", "Visualizada"
        ACCEPTED = "ACCEPTED", "Aceita"
        DECLINED = "DECLINED", "Recusada"
        EXPIRED = "EXPIRED", "Expirada"

    company = models.ForeignKey(CompanyProfile, on_delete=models.CASCADE, related_name="proposals")
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name="proposals")
    number = models.PositiveIntegerField("Número")
    public_token = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)

    service_title = models.CharField("Título do serviço", max_length=180)
    description = models.TextField("Descrição", blank=True)
    warranty = models.CharField("Garantia", max_length=180, blank=True)
    deadline = models.CharField("Prazo", max_length=180, blank=True)
    payment_terms = models.CharField("Condições de pagamento", max_length=255, blank=True)
    notes = models.TextField("Observações finais", blank=True)

    installation_fee = models.DecimalField("Instalação / serviço", max_digits=12, decimal_places=2, default=0)
    discount = models.DecimalField("Desconto", max_digits=12, decimal_places=2, default=0)

    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    valid_until = models.DateField("Validade", blank=True, null=True)

    view_count = models.PositiveIntegerField(default=0)
    first_viewed_at = models.DateTimeField(blank=True, null=True)
    last_viewed_at = models.DateTimeField(blank=True, null=True)
    sent_at = models.DateTimeField(blank=True, null=True)
    accepted_at = models.DateTimeField(blank=True, null=True)
    declined_at = models.DateTimeField(blank=True, null=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["company", "number"], name="uniq_proposal_number_per_company")
        ]

    def save(self, *args, **kwargs):
        if not self.number:
            last = Proposal.objects.filter(company=self.company).aggregate(Max("number"))["number__max"] or 0
            self.number = last + 1
        super().save(*args, **kwargs)

    @property
    def items_subtotal(self):
        return sum((item.total for item in self.items.all()), Decimal("0.00"))

    @property
    def total(self):
        total = self.items_subtotal + (self.installation_fee or Decimal("0.00")) - (self.discount or Decimal("0.00"))
        return max(total, Decimal("0.00"))

    def mark_viewed(self):
        now = timezone.now()
        self.view_count = models.F("view_count") + 1
        if not self.first_viewed_at:
            self.first_viewed_at = now
        self.last_viewed_at = now
        if self.status in {self.Status.DRAFT, self.Status.SENT}:
            self.status = self.Status.VIEWED
        self.save(update_fields=["view_count", "first_viewed_at", "last_viewed_at", "status", "updated_at"])
        self.refresh_from_db(fields=["view_count", "first_viewed_at", "last_viewed_at", "status"])

    def __str__(self):
        return f"Proposta #{self.number} - {self.customer.name}"


class ProposalItem(models.Model):
    proposal = models.ForeignKey(Proposal, on_delete=models.CASCADE, related_name="items")
    title = models.CharField("Item / equipamento", max_length=180)
    description = models.CharField("Descrição curta", max_length=255, blank=True)
    quantity = models.DecimalField("Qtd.", max_digits=10, decimal_places=2, default=1)
    unit_price = models.DecimalField("Valor unitário", max_digits=12, decimal_places=2, default=0)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "id"]

    @property
    def total(self):
        return (self.quantity or Decimal("0")) * (self.unit_price or Decimal("0"))

    def __str__(self):
        return self.title


class ProposalEvent(models.Model):
    class Event(models.TextChoices):
        SENT = "SENT", "Enviada"
        VIEWED = "VIEWED", "Visualizada"
        ACCEPTED = "ACCEPTED", "Aceita"
        DECLINED = "DECLINED", "Recusada"

    proposal = models.ForeignKey(Proposal, on_delete=models.CASCADE, related_name="events")
    event = models.CharField(max_length=12, choices=Event.choices)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
