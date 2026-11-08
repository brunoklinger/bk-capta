import uuid
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models, router, transaction
from django.db.models.functions import Greatest
from django.utils import timezone


hex_color_validator = RegexValidator(
    regex=r"^#[0-9A-Fa-f]{6}$",
    message="Use uma cor hexadecimal no formato #071A3A.",
)


DEFAULT_PROPOSAL_LABELS = {
    "customer": "Cliente",
    "service_title": "Título da proposta",
    "description": "Descrição",
    "warranty": "Garantia",
    "deadline": "Prazo",
    "payment_terms": "Condições de pagamento",
    "additional_service": "Serviço adicional",
    "discount": "Desconto",
    "validity": "Validade",
    "notes": "Observações finais",
    "proposal_heading": "Proposta comercial",
    "items_heading": "O que está incluído",
    "conditions_heading": "Condições da proposta",
    "summary_heading": "Resumo do investimento",
    "accept_cta": "Aceitar proposta",
    "question_cta": "Tenho uma dúvida",
    "asset_label": "Equipamento / ativo",
    "asset_plural_label": "Equipamentos / ativos",
    "asset_location_label": "Local de instalação / uso",
}


class ProposalTemplate(models.Model):
    """Configuração de apresentação por segmento, sem regras setoriais no motor."""

    name = models.CharField("Nome do modelo", max_length=120)
    slug = models.SlugField("Identificador", max_length=80, unique=True)
    segment = models.CharField("Segmento", max_length=80, blank=True)
    description = models.TextField("Descrição", blank=True)
    labels = models.JSONField(
        "Textos e rótulos",
        default=dict,
        blank=True,
        help_text="Sobrescreve rótulos padrão da proposta. Ex.: items_heading, warranty.",
    )
    defaults = models.JSONField(
        "Valores padrão",
        default=dict,
        blank=True,
        help_text="Valores iniciais para campos da proposta. Ex.: warranty, deadline, payment_terms.",
    )
    is_active = models.BooleanField("Ativo", default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["segment", "name"]

    def __str__(self):
        return f"{self.name} — {self.segment}" if self.segment else self.name


class CompanyProfile(models.Model):
    class AccessStatus(models.TextChoices):
        ACTIVE = "ACTIVE", "Ativo"
        PENDING = "PENDING", "Aguardando ativação"
        SUSPENDED = "SUSPENDED", "Suspenso"

    access_status = models.CharField(
        "Acesso comercial", max_length=12, choices=AccessStatus.choices,
        default=AccessStatus.ACTIVE,
        help_text="Contas existentes são preservadas. Novos cadastros de produção aguardam ativação.",
    )
    access_until = models.DateField(
        "Acesso até", blank=True, null=True,
        help_text="Último dia de acesso, inclusive. Em branco: sem vencimento automático.",
    )
    access_notes = models.TextField("Observações internas da contratação", blank=True)
    last_proposal_number = models.PositiveIntegerField(default=0, editable=False)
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
    business_segment = models.CharField(
        "Segmento de atuação",
        max_length=80,
        blank=True,
        help_text="Ex.: Climatização, energia solar, móveis planejados, gráfica, marketing.",
    )
    proposal_template = models.ForeignKey(
        ProposalTemplate,
        on_delete=models.SET_NULL,
        related_name="companies",
        verbose_name="Modelo de proposta",
        blank=True,
        null=True,
        help_text="Opcional. Personaliza textos e valores padrão sem alterar o motor do sistema.",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def access_expired(self):
        return bool(self.access_until and self.access_until < timezone.localdate())

    @property
    def has_active_access(self):
        return self.access_status == self.AccessStatus.ACTIVE and not self.access_expired

    @property
    def proposal_labels(self):
        labels = DEFAULT_PROPOSAL_LABELS.copy()
        if self.proposal_template_id:
            configured = self.proposal_template.labels or {}
            if not isinstance(configured, dict):
                return labels
            labels.update({
                key: str(value)
                for key, value in configured.items()
                if key in labels and value not in (None, "")
            })
        return labels

    @property
    def proposal_defaults(self):
        if not self.proposal_template_id:
            return {}
        defaults = self.proposal_template.defaults or {}
        if not isinstance(defaults, dict):
            return {}
        return defaults.copy()

    def save(self, *args, **kwargs):
        if not self._state.adding and kwargs.get("update_fields") is None:
            # Profile edits must not overwrite reservations made concurrently.
            kwargs["update_fields"] = [
                field.name for field in self._meta.concrete_fields
                if not field.primary_key and field.name != "last_proposal_number"
                and field.attname not in self.get_deferred_fields()
            ]
        super().save(*args, **kwargs)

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
    customer = models.ForeignKey(
        Customer,
        on_delete=models.PROTECT,
        related_name="proposals",
        verbose_name="Cliente",
    )
    number = models.PositiveIntegerField("Número")
    public_token = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)

    service_title = models.CharField("Título da proposta", max_length=180)
    description = models.TextField("Descrição", blank=True)
    warranty = models.CharField("Garantia", max_length=180, blank=True)
    deadline = models.CharField("Prazo", max_length=180, blank=True)
    payment_terms = models.CharField("Condições de pagamento", max_length=255, blank=True)
    notes = models.TextField("Observações finais", blank=True)

    installation_fee = models.DecimalField("Serviço adicional", max_digits=12, decimal_places=2, default=0)
    discount = models.DecimalField("Desconto", max_digits=12, decimal_places=2, default=0)

    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    valid_until = models.DateField("Validade", blank=True, null=True)

    view_count = models.PositiveIntegerField(default=0)
    first_viewed_at = models.DateTimeField(blank=True, null=True)
    last_viewed_at = models.DateTimeField(blank=True, null=True)
    sent_at = models.DateTimeField(blank=True, null=True)
    accepted_at = models.DateTimeField(blank=True, null=True)
    declined_at = models.DateTimeField(blank=True, null=True)
    follow_up_at = models.DateTimeField(
        "Follow-up iniciado em",
        blank=True,
        null=True,
        help_text="Momento em que o técnico abriu a retomada da proposta pelo BK Capta.",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["company", "number"], name="uniq_proposal_number_per_company")
        ]

    OPEN_STATUSES = (Status.DRAFT, Status.SENT, Status.VIEWED)
    TERMINAL_STATUSES = (Status.ACCEPTED, Status.DECLINED, Status.EXPIRED)

    def clean(self):
        super().clean()
        if self.customer_id and self.company_id:
            if not Customer.objects.filter(pk=self.customer_id, company_id=self.company_id).exists():
                raise ValidationError({"customer": "O cliente deve pertencer à empresa da proposta."})

    def save(self, *args, **kwargs):
        self.clean()
        using = kwargs.get("using") or router.db_for_write(type(self), instance=self)
        with transaction.atomic(using=using):
            if not self._state.adding:
                previous = type(self).objects.using(using).select_for_update().get(pk=self.pk)
                if previous.status in self.TERMINAL_STATUSES and self.status != previous.status:
                    raise ValidationError({"status": "Uma proposta finalizada não pode mudar de estado."})
            if self.status in self.OPEN_STATUSES and self.valid_until and self.valid_until < timezone.localdate():
                self.status = self.Status.EXPIRED
                if kwargs.get("update_fields") is not None:
                    kwargs["update_fields"] = set(kwargs["update_fields"]) | {"status"}
            if self._state.adding:
                companies = CompanyProfile.objects.using(using).filter(pk=self.company_id)
                # UPDATE obtains a write lock on SQLite and a row lock on PostgreSQL.
                # Keep the reservation and insertion in the same transaction.
                if not self.number:
                    companies.update(last_proposal_number=models.F("last_proposal_number") + 1)
                    self.number = companies.values_list("last_proposal_number", flat=True).get()
                else:
                    companies.update(last_proposal_number=Greatest("last_proposal_number", self.number))
            super().save(*args, **kwargs)

    @classmethod
    def expire_overdue(cls, company=None):
        qs = cls.objects.filter(status__in=cls.OPEN_STATUSES, valid_until__lt=timezone.localdate())
        if company is not None:
            qs = qs.filter(company=company)
        return qs.update(status=cls.Status.EXPIRED, updated_at=timezone.now())

    def _expire(self):
        type(self).objects.filter(pk=self.pk, status__in=self.OPEN_STATUSES,
                                 valid_until__lt=timezone.localdate()).update(
            status=self.Status.EXPIRED, updated_at=timezone.now())

    def transition(self, status):
        fields = {
            self.Status.SENT: ("sent_at", (self.Status.DRAFT,)),
            self.Status.ACCEPTED: ("accepted_at", self.OPEN_STATUSES),
            self.Status.DECLINED: ("declined_at", self.OPEN_STATUSES),
        }
        if status not in fields:
            raise ValidationError({"status": "Transição inválida."})
        timestamp, allowed = fields[status]
        with transaction.atomic():
            self._expire()
            now = timezone.now()
            changed = type(self).objects.filter(pk=self.pk, status__in=allowed).filter(
                models.Q(valid_until__isnull=True) | models.Q(valid_until__gte=timezone.localdate())
            ).update(status=status, **{timestamp: now}, updated_at=now)
            if changed:
                ProposalEvent.objects.create(proposal=self, event=status)
            self.refresh_from_db()
        return bool(changed)

    @property
    def items_subtotal(self):
        return sum((item.total for item in self.items.all()), Decimal("0.00"))

    @property
    def total(self):
        total = self.items_subtotal + (self.installation_fee or Decimal("0.00")) - (self.discount or Decimal("0.00"))
        return max(total, Decimal("0.00"))

    def mark_viewed(self):
        with transaction.atomic():
            self._expire()
            now = timezone.now()
            qs = type(self).objects.filter(pk=self.pk)
            first = qs.filter(first_viewed_at__isnull=True).update(first_viewed_at=now)
            qs.update(view_count=models.F("view_count") + 1, last_viewed_at=now, updated_at=now)
            qs.filter(status__in=(self.Status.DRAFT, self.Status.SENT)).update(status=self.Status.VIEWED)
            if first:
                ProposalEvent.objects.create(proposal=self, event=ProposalEvent.Event.VIEWED)
            self.refresh_from_db()

    def can_follow_up(self, now=None, min_delay_hours=24):
        now = now or timezone.now()
        if (
            self.status != self.Status.VIEWED
            or not self.last_viewed_at
            or self.follow_up_at
        ):
            return False
        if self.valid_until and self.valid_until < timezone.localdate():
            return False
        return self.last_viewed_at <= now - timedelta(hours=min_delay_hours)

    def mark_follow_up(self, now=None, min_delay_hours=24):
        now = now or timezone.now()
        with transaction.atomic():
            current = type(self).objects.select_for_update().get(pk=self.pk)
            current._expire()
            current.refresh_from_db()
            if not current.can_follow_up(now=now, min_delay_hours=min_delay_hours):
                self.refresh_from_db()
                return False
            changed = type(self).objects.filter(
                pk=self.pk,
                status=self.Status.VIEWED,
                follow_up_at__isnull=True,
                last_viewed_at__lte=now - timedelta(hours=min_delay_hours),
            ).filter(
                models.Q(valid_until__isnull=True)
                | models.Q(valid_until__gte=timezone.localdate())
            ).update(follow_up_at=now, updated_at=now)
            if changed:
                ProposalEvent.objects.create(
                    proposal_id=self.pk,
                    event=ProposalEvent.Event.FOLLOW_UP,
                )
            self.refresh_from_db()
        return bool(changed)

    def __str__(self):
        return f"Proposta #{self.number} - {self.customer.name}"


class ProposalItem(models.Model):
    proposal = models.ForeignKey(Proposal, on_delete=models.CASCADE, related_name="items")
    title = models.CharField("Item / serviço", max_length=180)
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
        FOLLOW_UP = "FOLLOW_UP", "Follow-up iniciado"

    proposal = models.ForeignKey(Proposal, on_delete=models.CASCADE, related_name="events")
    event = models.CharField(max_length=12, choices=Event.choices)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class Asset(models.Model):
    """Ativo/equipamento atendido pela empresa, independente do segmento."""

    company = models.ForeignKey(CompanyProfile, on_delete=models.CASCADE, related_name="assets")
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name="assets")
    public_token = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    name = models.CharField("Equipamento / ativo", max_length=180)
    brand = models.CharField("Marca", max_length=120, blank=True)
    model = models.CharField("Modelo", max_length=120, blank=True)
    serial_number = models.CharField("Número de série / identificação", max_length=120, blank=True)
    location = models.CharField("Local de instalação / uso", max_length=255, blank=True)
    notes = models.TextField("Observações", blank=True)
    is_active = models.BooleanField("Ativo", default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["customer__name", "name", "id"]

    def clean(self):
        super().clean()
        if self.customer_id and self.company_id:
            if not Customer.objects.filter(pk=self.customer_id, company_id=self.company_id).exists():
                raise ValidationError({"customer": "O cliente deve pertencer à empresa do equipamento/ativo."})

    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)

    @property
    def identification(self):
        parts = [self.name, self.brand, self.model]
        return " · ".join(part for part in parts if part)

    def __str__(self):
        return f"{self.name} — {self.customer.name}"


class ServiceRecord(models.Model):
    """Registro de serviço e garantia vinculado a um ativo/equipamento."""

    asset = models.ForeignKey(Asset, on_delete=models.CASCADE, related_name="service_records")
    certificate_token = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    proposal = models.ForeignKey(
        Proposal,
        on_delete=models.SET_NULL,
        related_name="service_records",
        blank=True,
        null=True,
        verbose_name="Proposta de origem",
    )
    service_date = models.DateField("Data do serviço", default=timezone.localdate)
    title = models.CharField("Serviço realizado", max_length=180)
    description = models.TextField("Descrição do serviço", blank=True)
    warranty_text = models.CharField("Garantia", max_length=180, blank=True)
    warranty_until = models.DateField("Garantia válida até", blank=True, null=True)
    notes = models.TextField("Observações técnicas", blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-service_date", "-created_at"]

    def clean(self):
        super().clean()
        if self.proposal_id:
            if self.proposal.company_id != self.asset.company_id:
                raise ValidationError({"proposal": "A proposta deve pertencer à mesma empresa do equipamento/ativo."})
            if self.proposal.customer_id != self.asset.customer_id:
                raise ValidationError({"proposal": "A proposta deve pertencer ao mesmo cliente do equipamento/ativo."})
            if self.proposal.status != Proposal.Status.ACCEPTED:
                raise ValidationError({"proposal": "A garantia digital exige uma proposta aceita."})

    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)

    @property
    def warranty_is_active(self):
        return bool(self.warranty_until and self.warranty_until >= timezone.localdate())

    @property
    def warranty_status(self):
        if not self.warranty_until:
            return "Sem data definida"
        return "Em garantia" if self.warranty_is_active else "Garantia encerrada"

    def __str__(self):
        return f"{self.title} — {self.asset.name} ({self.service_date:%d/%m/%Y})"


class MaintenanceSchedule(models.Model):
    """Próximo retorno recomendado para um ativo/equipamento."""

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pendente"
        COMPLETED = "COMPLETED", "Concluída"
        CANCELLED = "CANCELLED", "Cancelada"

    asset = models.ForeignKey(Asset, on_delete=models.CASCADE, related_name="maintenance_schedules")
    source_service_record = models.OneToOneField(
        ServiceRecord,
        on_delete=models.SET_NULL,
        related_name="maintenance_schedule",
        blank=True,
        null=True,
        verbose_name="Serviço de origem",
    )
    due_date = models.DateField("Próxima manutenção")
    interval_months = models.PositiveSmallIntegerField("Intervalo em meses", blank=True, null=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    last_contacted_at = models.DateTimeField("Último contato", blank=True, null=True)
    contact_count = models.PositiveIntegerField("Contatos", default=0)
    completed_at = models.DateTimeField(blank=True, null=True)
    cancelled_at = models.DateTimeField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["due_date", "id"]

    def clean(self):
        super().clean()
        if self.source_service_record_id and self.source_service_record.asset_id != self.asset_id:
            raise ValidationError({
                "source_service_record": "O serviço de origem deve pertencer ao mesmo equipamento/ativo."
            })

    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)

    @property
    def is_overdue(self):
        return self.status == self.Status.PENDING and self.due_date < timezone.localdate()

    def mark_contacted(self):
        if self.status != self.Status.PENDING:
            return False
        now = timezone.now()
        changed = type(self).objects.filter(
            pk=self.pk,
            status=self.Status.PENDING,
        ).update(
            last_contacted_at=now,
            contact_count=models.F("contact_count") + 1,
            updated_at=now,
        )
        if changed:
            self.refresh_from_db()
        return bool(changed)

    def complete(self):
        if self.status != self.Status.PENDING:
            return False
        now = timezone.now()
        changed = type(self).objects.filter(
            pk=self.pk,
            status=self.Status.PENDING,
        ).update(
            status=self.Status.COMPLETED,
            completed_at=now,
            updated_at=now,
        )
        if changed:
            self.refresh_from_db()
        return bool(changed)

    def cancel(self):
        if self.status != self.Status.PENDING:
            return False
        now = timezone.now()
        changed = type(self).objects.filter(
            pk=self.pk,
            status=self.Status.PENDING,
        ).update(
            status=self.Status.CANCELLED,
            cancelled_at=now,
            updated_at=now,
        )
        if changed:
            self.refresh_from_db()
        return bool(changed)

    def __str__(self):
        return f"{self.asset.name} — {self.due_date:%d/%m/%Y}"
