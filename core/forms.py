import calendar
import re
from datetime import timedelta

from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from django.core.files.uploadedfile import UploadedFile
from django.forms import inlineformset_factory
from django.db import transaction
from django.utils import timezone

from .models import (
    Asset,
    CompanyProfile,
    Customer,
    MaintenanceSchedule,
    Proposal,
    ProposalItem,
    ProposalTemplate,
    ServiceRecord,
)


def _add_calendar_months(value, months):
    total = (value.year * 12 + value.month - 1) + months
    year, month_index = divmod(total, 12)
    month = month_index + 1
    day = min(value.day, calendar.monthrange(year, month)[1])
    return value.replace(year=year, month=month, day=day)


MAINTENANCE_INTERVAL_CHOICES = (
    ("", "Sem lembrete"),
    ("3", "Em 3 meses"),
    ("6", "Em 6 meses"),
    ("12", "Em 12 meses"),
)


def maintenance_due_date(service_date, interval_months):
    if not service_date or not interval_months:
        return None
    try:
        months = int(interval_months)
    except (TypeError, ValueError):
        return None
    if months <= 0:
        return None
    return _add_calendar_months(service_date, months)


def complete_due_maintenance(asset, service_date):
    now = timezone.now()
    return MaintenanceSchedule.objects.filter(
        asset=asset,
        status=MaintenanceSchedule.Status.PENDING,
        due_date__lte=service_date,
    ).update(
        status=MaintenanceSchedule.Status.COMPLETED,
        completed_at=now,
        updated_at=now,
    )


def warranty_end_date(service_date, warranty_text):
    """Converte garantias simples (dias/meses/anos) em uma data final."""
    if not service_date or not warranty_text:
        return None
    normalized = warranty_text.strip().lower()
    normalized = (
        normalized.replace("ê", "e")
        .replace("é", "e")
        .replace("á", "a")
        .replace("ã", "a")
        .replace("ç", "c")
    )
    match = re.search(r"(?P<value>\d+)\s*(?P<unit>dia(?:s)?|mes(?:es)?|ano(?:s)?)", normalized)
    if not match:
        return None
    amount = int(match.group("value"))
    unit = match.group("unit")
    if unit.startswith("dia"):
        return service_date + timedelta(days=amount)
    if unit.startswith("mes"):
        return _add_calendar_months(service_date, amount)
    if unit.startswith("ano"):
        return _add_calendar_months(service_date, amount * 12)
    return None


def proposal_asset_suggestion(proposal):
    item = proposal.items.order_by("sort_order", "id").first()
    if not item:
        return proposal.service_title
    title = (item.title or "").strip()
    description = (item.description or "").strip()
    if description and description.lower() not in title.lower():
        return f"{title} {description}".strip()
    return title or proposal.service_title


class SignUpForm(UserCreationForm):
    email = forms.EmailField(label="E-mail")
    trade_name = forms.CharField(label="Nome da empresa", max_length=160)

    class Meta:
        model = User
        fields = ("username", "email", "trade_name", "password1", "password2")


class CompanyProfileForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["proposal_template"].queryset = ProposalTemplate.objects.filter(is_active=True)
        self.fields["proposal_template"].empty_label = "Modelo geral (sem personalização por segmento)"

    def clean_logo(self):
        logo = self.cleaned_data.get("logo")
        if isinstance(logo, UploadedFile) and logo.size > 2 * 1024 * 1024:
            raise forms.ValidationError("O logo deve ter no máximo 2 MB.")
        return logo

    class Meta:
        model = CompanyProfile
        fields = (
            "trade_name", "legal_name", "cnpj", "phone", "whatsapp", "email", "address",
            "instagram", "website", "logo", "primary_color", "secondary_color",
            "business_segment", "proposal_template",
        )
        widgets = {
            "primary_color": forms.TextInput(attrs={"type": "color"}),
            "secondary_color": forms.TextInput(attrs={"type": "color"}),
        }


class CustomerForm(forms.ModelForm):
    class Meta:
        model = Customer
        exclude = ("company", "created_at")


class ProposalForm(forms.ModelForm):
    class Meta:
        model = Proposal
        fields = (
            "customer",
            "service_title",
            "description",
            "warranty",
            "deadline",
            "payment_terms",
            "installation_fee",
            "discount",
            "valid_until",
            "notes",
        )
        widgets = {
            "valid_until": forms.DateInput(attrs={"type": "date"}),
            "description": forms.Textarea(attrs={"rows": 4}),
            "notes": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, company=None, **kwargs):
        explicit_initial = kwargs.get("initial") or {}
        super().__init__(*args, **kwargs)
        if not company:
            return

        self.fields["customer"].queryset = Customer.objects.filter(company=company)

        labels = company.proposal_labels
        field_label_keys = {
            "customer": "customer",
            "service_title": "service_title",
            "description": "description",
            "warranty": "warranty",
            "deadline": "deadline",
            "payment_terms": "payment_terms",
            "installation_fee": "additional_service",
            "discount": "discount",
            "valid_until": "validity",
            "notes": "notes",
        }
        for field_name, label_key in field_label_keys.items():
            if field_name in self.fields:
                self.fields[field_name].label = labels[label_key]

        if not self.is_bound and not self.instance.pk:
            allowed_defaults = {
                "service_title",
                "description",
                "warranty",
                "deadline",
                "payment_terms",
                "installation_fee",
                "discount",
                "valid_until",
                "notes",
            }
            for field_name, value in company.proposal_defaults.items():
                if field_name in allowed_defaults and field_name in self.fields and value not in (None, ""):
                    self.fields[field_name].initial = value
                    if field_name not in explicit_initial:
                        self.initial[field_name] = value


ProposalItemFormSet = inlineformset_factory(
    Proposal,
    ProposalItem,
    fields=("title", "description", "quantity", "unit_price", "sort_order"),
    extra=1,
    can_delete=True,
    widgets={
        "quantity": forms.NumberInput(attrs={"step": "0.01", "min": "0"}),
        "unit_price": forms.NumberInput(attrs={"step": "0.01", "min": "0"}),
        "sort_order": forms.HiddenInput(),
    },
)


class WarrantyServiceForm(forms.Form):
    existing_asset = forms.ModelChoiceField(
        label="Equipamento / ativo existente",
        queryset=Asset.objects.none(),
        required=False,
        empty_label="Cadastrar um novo equipamento/ativo",
    )
    asset_name = forms.CharField(label="Equipamento / ativo", max_length=180, required=False)
    brand = forms.CharField(label="Marca", max_length=120, required=False)
    model = forms.CharField(label="Modelo", max_length=120, required=False)
    serial_number = forms.CharField(label="Número de série / identificação", max_length=120, required=False)
    location = forms.CharField(label="Local de instalação / uso", max_length=255, required=False)
    service_date = forms.DateField(
        label="Data do serviço",
        input_formats=["%Y-%m-%d"],
        widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
    )
    service_title = forms.CharField(label="Serviço realizado", max_length=180)
    service_description = forms.CharField(
        label="Descrição do serviço",
        required=False,
        widget=forms.Textarea(attrs={"rows": 4}),
    )
    warranty_text = forms.CharField(label="Garantia", max_length=180, required=False)
    warranty_until = forms.DateField(
        label="Garantia válida até",
        required=False,
        input_formats=["%Y-%m-%d"],
        widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
    )
    maintenance_interval_months = forms.ChoiceField(
        label="Próxima manutenção",
        choices=MAINTENANCE_INTERVAL_CHOICES,
        required=False,
    )
    maintenance_due_date = forms.DateField(
        label="Data da próxima manutenção",
        required=False,
        input_formats=["%Y-%m-%d"],
        widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
        help_text="Opcional. Se preenchida, substitui o intervalo acima.",
    )
    notes = forms.CharField(
        label="Observações técnicas",
        required=False,
        widget=forms.Textarea(attrs={"rows": 3}),
    )

    def __init__(self, *args, company, proposal, **kwargs):
        super().__init__(*args, **kwargs)
        self.company = company
        self.proposal = proposal
        labels = company.proposal_labels
        asset_label = labels["asset_label"]
        self.fields["existing_asset"].label = f"{asset_label} existente"
        self.fields["existing_asset"].empty_label = f"Cadastrar um novo {asset_label.lower()}"
        self.fields["asset_name"].label = asset_label
        self.fields["location"].label = labels["asset_location_label"]
        self.fields["existing_asset"].queryset = Asset.objects.filter(
            company=company,
            customer=proposal.customer,
            is_active=True,
        )
        if not self.is_bound:
            service_date = timezone.localdate()
            self.fields["service_date"].initial = service_date
            self.fields["asset_name"].initial = proposal_asset_suggestion(proposal)
            self.fields["service_title"].initial = proposal.service_title
            self.fields["service_description"].initial = proposal.description
            self.fields["warranty_text"].initial = proposal.warranty
            calculated_until = warranty_end_date(service_date, proposal.warranty)
            if calculated_until:
                self.fields["warranty_until"].initial = calculated_until
            interval = company.proposal_defaults.get("maintenance_interval_months")
            if str(interval) in {"3", "6", "12"}:
                self.fields["maintenance_interval_months"].initial = str(interval)
                # Keep the optional override empty: without JavaScript the server
                # must calculate from the submitted service date and interval.

    def clean(self):
        cleaned = super().clean()
        asset_label = self.company.proposal_labels["asset_label"]
        if not cleaned.get("existing_asset") and not cleaned.get("asset_name"):
            self.add_error(
                "asset_name",
                f"Informe {asset_label.lower()} ou selecione um já cadastrado.",
            )
        if (
            cleaned.get("service_date")
            and cleaned.get("warranty_text")
            and not cleaned.get("warranty_until")
        ):
            cleaned["warranty_until"] = warranty_end_date(
                cleaned["service_date"],
                cleaned["warranty_text"],
            )
        if (
            cleaned.get("service_date")
            and cleaned.get("maintenance_interval_months")
            and not cleaned.get("maintenance_due_date")
        ):
            cleaned["maintenance_due_date"] = maintenance_due_date(
                cleaned["service_date"],
                cleaned["maintenance_interval_months"],
            )
        if (
            cleaned.get("maintenance_due_date")
            and cleaned.get("service_date")
            and cleaned["maintenance_due_date"] < cleaned["service_date"]
        ):
            self.add_error(
                "maintenance_due_date",
                "A próxima manutenção não pode ser anterior à data do serviço.",
            )
        return cleaned

    @transaction.atomic
    def save(self):
        asset = self.cleaned_data.get("existing_asset")
        if asset is None:
            asset = Asset.objects.create(
                company=self.company,
                customer=self.proposal.customer,
                name=self.cleaned_data["asset_name"],
                brand=self.cleaned_data.get("brand", ""),
                model=self.cleaned_data.get("model", ""),
                serial_number=self.cleaned_data.get("serial_number", ""),
                location=self.cleaned_data.get("location", ""),
            )
        record = ServiceRecord.objects.create(
            asset=asset,
            proposal=self.proposal,
            service_date=self.cleaned_data["service_date"],
            title=self.cleaned_data["service_title"],
            description=self.cleaned_data.get("service_description", ""),
            warranty_text=self.cleaned_data.get("warranty_text", ""),
            warranty_until=self.cleaned_data.get("warranty_until"),
            notes=self.cleaned_data.get("notes", ""),
        )
        complete_due_maintenance(asset, record.service_date)
        due_date = self.cleaned_data.get("maintenance_due_date")
        if due_date:
            interval = self.cleaned_data.get("maintenance_interval_months")
            MaintenanceSchedule.objects.create(
                asset=asset,
                source_service_record=record,
                due_date=due_date,
                interval_months=int(interval) if interval else None,
            )
        return record


class ServiceRecordForm(forms.ModelForm):
    maintenance_interval_months = forms.ChoiceField(
        label="Próxima manutenção",
        choices=MAINTENANCE_INTERVAL_CHOICES,
        required=False,
    )
    maintenance_due_date = forms.DateField(
        label="Data da próxima manutenção",
        required=False,
        input_formats=["%Y-%m-%d"],
        widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
        help_text="Opcional. Se preenchida, substitui o intervalo acima.",
    )

    def __init__(self, *args, company=None, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.is_bound and company is not None:
            interval = company.proposal_defaults.get("maintenance_interval_months")
            if str(interval) in {"3", "6", "12"}:
                self.fields["maintenance_interval_months"].initial = str(interval)

    def clean(self):
        cleaned = super().clean()
        if (
            cleaned.get("service_date")
            and cleaned.get("warranty_text")
            and not cleaned.get("warranty_until")
        ):
            cleaned["warranty_until"] = warranty_end_date(
                cleaned["service_date"],
                cleaned["warranty_text"],
            )
        if (
            cleaned.get("service_date")
            and cleaned.get("maintenance_interval_months")
            and not cleaned.get("maintenance_due_date")
        ):
            cleaned["maintenance_due_date"] = maintenance_due_date(
                cleaned["service_date"],
                cleaned["maintenance_interval_months"],
            )
        if (
            cleaned.get("maintenance_due_date")
            and cleaned.get("service_date")
            and cleaned["maintenance_due_date"] < cleaned["service_date"]
        ):
            self.add_error(
                "maintenance_due_date",
                "A próxima manutenção não pode ser anterior à data do serviço.",
            )
        return cleaned

    def save_schedule(self, record):
        complete_due_maintenance(record.asset, record.service_date)
        due_date = self.cleaned_data.get("maintenance_due_date")
        if not due_date:
            return None
        interval = self.cleaned_data.get("maintenance_interval_months")
        return MaintenanceSchedule.objects.create(
            asset=record.asset,
            source_service_record=record,
            due_date=due_date,
            interval_months=int(interval) if interval else None,
        )

    class Meta:
        model = ServiceRecord
        fields = (
            "service_date",
            "title",
            "description",
            "warranty_text",
            "warranty_until",
            "maintenance_interval_months",
            "maintenance_due_date",
            "notes",
        )
        widgets = {
            "service_date": forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
            "warranty_until": forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
            "description": forms.Textarea(attrs={"rows": 4}),
            "notes": forms.Textarea(attrs={"rows": 3}),
        }
