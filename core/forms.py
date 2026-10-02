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
    Proposal,
    ProposalItem,
    ProposalTemplate,
    ServiceRecord,
)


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
        exclude = ("user", "created_at", "last_proposal_number")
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
        widget=forms.DateInput(attrs={"type": "date"}),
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
        widget=forms.DateInput(attrs={"type": "date"}),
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
        self.fields["existing_asset"].queryset = Asset.objects.filter(
            company=company,
            customer=proposal.customer,
            is_active=True,
        )
        if not self.is_bound:
            self.fields["service_date"].initial = timezone.localdate()
            self.fields["service_title"].initial = proposal.service_title
            self.fields["service_description"].initial = proposal.description
            self.fields["warranty_text"].initial = proposal.warranty

    def clean(self):
        cleaned = super().clean()
        if not cleaned.get("existing_asset") and not cleaned.get("asset_name"):
            self.add_error("asset_name", "Informe o equipamento/ativo ou selecione um já cadastrado.")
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
        return ServiceRecord.objects.create(
            asset=asset,
            proposal=self.proposal,
            service_date=self.cleaned_data["service_date"],
            title=self.cleaned_data["service_title"],
            description=self.cleaned_data.get("service_description", ""),
            warranty_text=self.cleaned_data.get("warranty_text", ""),
            warranty_until=self.cleaned_data.get("warranty_until"),
            notes=self.cleaned_data.get("notes", ""),
        )


class ServiceRecordForm(forms.ModelForm):
    class Meta:
        model = ServiceRecord
        fields = (
            "service_date",
            "title",
            "description",
            "warranty_text",
            "warranty_until",
            "notes",
        )
        widgets = {
            "service_date": forms.DateInput(attrs={"type": "date"}),
            "warranty_until": forms.DateInput(attrs={"type": "date"}),
            "description": forms.Textarea(attrs={"rows": 4}),
            "notes": forms.Textarea(attrs={"rows": 3}),
        }
