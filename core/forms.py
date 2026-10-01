from django import forms
from django.core.files.uploadedfile import UploadedFile
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from django.forms import inlineformset_factory

from .models import CompanyProfile, Customer, Proposal, ProposalItem


class SignUpForm(UserCreationForm):
    email = forms.EmailField(label="E-mail")
    trade_name = forms.CharField(label="Nome da empresa", max_length=160)

    class Meta:
        model = User
        fields = ("username", "email", "trade_name", "password1", "password2")


class CompanyProfileForm(forms.ModelForm):
    def clean_logo(self):
        logo = self.cleaned_data.get("logo")
        if isinstance(logo, UploadedFile) and logo.size > 2 * 1024 * 1024:
            raise forms.ValidationError("O logo deve ter no máximo 2 MB.")
        return logo

    class Meta:
        model = CompanyProfile
        exclude = ("user", "created_at")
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
        super().__init__(*args, **kwargs)
        if company:
            self.fields["customer"].queryset = Customer.objects.filter(company=company)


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
