from copy import copy
from io import BytesIO
from datetime import timedelta
from urllib.parse import quote
import re

import qrcode
import qrcode.image.svg

from django.contrib import messages
from django.conf import settings
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.db import DatabaseError, connection, transaction
from django.db.models import Count, Sum, Q
from django.http import FileResponse, Http404, HttpResponse, HttpResponseRedirect, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_safe
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme

from .forms import (
    CompanyProfileForm,
    CustomerForm,
    ProposalForm,
    ProposalItemFormSet,
    ServiceRecordForm,
    SignUpForm,
    WarrantyServiceForm,
)
from .access import company_access_required
from .models import (
    Asset,
    CompanyProfile,
    Customer,
    MaintenanceSchedule,
    Proposal,
    ProposalEvent,
    ProposalItem,
    ServiceRecord,
)


def _company(user):
    try:
        return user.company
    except CompanyProfile.DoesNotExist:
        return None


def _digits(value):
    return re.sub(r"\D", "", value or "")


@require_safe
def public_company_logo(request, filename):
    """Serve only current public company logos, never arbitrary MEDIA_ROOT files."""
    from PIL import Image, UnidentifiedImageError

    company = get_object_or_404(CompanyProfile, logo=f"logos/{filename}")
    try:
        with company.logo.open("rb") as logo:
            with Image.open(logo) as image:
                content_type = Image.MIME.get(image.format)
        if not content_type or not content_type.startswith("image/"):
            raise Http404
        response = FileResponse(company.logo.open("rb"), content_type=content_type)
    except (UnidentifiedImageError, OSError, ValueError):
        raise Http404
    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = "public, max-age=300"
    return response


def signup(request):
    if request.user.is_authenticated:
        return redirect("dashboard")

    if request.method == "POST":
        form = SignUpForm(request.POST)
        if form.is_valid():
            with transaction.atomic():
                user = form.save(commit=False)
                user.email = form.cleaned_data["email"]
                user.save()
                CompanyProfile.objects.create(
                    user=user,
                    trade_name=form.cleaned_data["trade_name"],
                    email=form.cleaned_data["email"],
                    access_status=(CompanyProfile.AccessStatus.PENDING
                                   if settings.BKCAPTA_REQUIRE_APPROVAL
                                   else CompanyProfile.AccessStatus.ACTIVE),
                )
            login(request, user)
            if settings.BKCAPTA_REQUIRE_APPROVAL:
                return redirect("account_status")
            return redirect("company_settings")
    else:
        form = SignUpForm()

    return render(request, "core/signup.html", {
        "form": form, "requires_approval": settings.BKCAPTA_REQUIRE_APPROVAL,
    })


@login_required
@require_safe
def account_status(request):
    company = _company(request.user)
    if company is None:
        return redirect("company_settings")
    return render(request, "core/account_status.html", {
        "company": company, "support_email": settings.BKCAPTA_SUPPORT_EMAIL,
    })


@login_required
@require_safe
def getting_started(request):
    return render(request, "core/getting_started.html", {
        "support_email": settings.BKCAPTA_SUPPORT_EMAIL,
    })


@company_access_required
def dashboard(request):
    company = _company(request.user)
    if not company:
        return redirect("company_settings")

    Proposal.expire_overdue(company)
    qs = Proposal.objects.filter(company=company).select_related("customer")
    follow_up_cutoff = timezone.now() - timedelta(hours=24)
    follow_up_qs = qs.filter(
        status=Proposal.Status.VIEWED,
        last_viewed_at__lte=follow_up_cutoff,
        follow_up_at__isnull=True,
    ).order_by("last_viewed_at")
    maintenance_limit = timezone.localdate() + timedelta(days=30)
    maintenance_qs = (
        MaintenanceSchedule.objects.filter(
            asset__company=company,
            status=MaintenanceSchedule.Status.PENDING,
            due_date__lte=maintenance_limit,
        )
        .select_related("asset__customer")
        .order_by("due_date")
    )
    context = {
        "company": company,
        "recent": qs[:8],
        "follow_up_candidates": follow_up_qs[:5],
        "follow_up_count": follow_up_qs.count(),
        "maintenance_candidates": maintenance_qs[:5],
        "maintenance_count": maintenance_qs.count(),
        "maintenance_overdue_count": maintenance_qs.filter(
            due_date__lt=timezone.localdate()
        ).count(),
        "total_proposals": qs.count(),
        "open_count": qs.exclude(status__in=[Proposal.Status.ACCEPTED, Proposal.Status.DECLINED, Proposal.Status.EXPIRED]).count(),
        "accepted_count": qs.filter(status=Proposal.Status.ACCEPTED).count(),
        "viewed_count": qs.filter(Q(status=Proposal.Status.VIEWED) | Q(view_count__gt=0)).distinct().count(),
    }
    return render(request, "core/dashboard.html", context)


@company_access_required(allow_setup=True)
def company_settings(request):
    company = _company(request.user)
    if not company:
        company = CompanyProfile(user=request.user, trade_name=request.user.username, email=request.user.email)

    if request.method == "POST":
        form = CompanyProfileForm(request.POST, request.FILES, instance=company)
        if form.is_valid():
            obj = form.save(commit=False)
            obj.user = request.user
            obj.save()
            messages.success(request, "Dados da empresa salvos.")
            return redirect("dashboard")
    else:
        form = CompanyProfileForm(instance=company)

    return render(request, "core/company_settings.html", {"form": form, "company": company})


@company_access_required
def customer_list(request):
    company = get_object_or_404(CompanyProfile, user=request.user)
    customers = Customer.objects.filter(company=company)
    return render(request, "core/customer_list.html", {"customers": customers})


@company_access_required
def customer_create(request):
    company = get_object_or_404(CompanyProfile, user=request.user)
    if request.method == "POST":
        form = CustomerForm(request.POST)
        if form.is_valid():
            customer = form.save(commit=False)
            customer.company = company
            customer.save()
            messages.success(request, "Cliente cadastrado.")
            next_url = request.GET.get("next")
            if next_url and url_has_allowed_host_and_scheme(
                next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
            ):
                return redirect(next_url)
            return redirect("customer_list")
    else:
        form = CustomerForm()
    return render(request, "core/customer_form.html", {"form": form})


@company_access_required
def proposal_list(request):
    company = get_object_or_404(CompanyProfile, user=request.user)
    Proposal.expire_overdue(company)
    proposals = Proposal.objects.filter(company=company).select_related("customer")
    status = request.GET.get("status")
    if status:
        proposals = proposals.filter(status=status)
    return render(request, "core/proposal_list.html", {
        "proposals": proposals,
        "status_choices": Proposal.Status.choices,
        "current_status": status or "",
    })


@company_access_required
@transaction.atomic
def proposal_create(request):
    company = get_object_or_404(CompanyProfile, user=request.user)
    proposal = Proposal(company=company)

    if request.method == "POST":
        form = ProposalForm(request.POST, instance=proposal, company=company)
        formset = ProposalItemFormSet(request.POST, instance=proposal)
        if form.is_valid() and formset.is_valid():
            proposal = form.save(commit=False)
            proposal.company = company
            proposal.save()
            formset.instance = proposal
            formset.save()
            messages.success(request, f"Proposta #{proposal.number} criada.")
            return redirect("proposal_detail", pk=proposal.pk)
    else:
        form = ProposalForm(instance=proposal, company=company)
        formset = ProposalItemFormSet(instance=proposal)

    return render(request, "core/proposal_form.html", {
        "form": form,
        "formset": formset,
        "title": "Nova proposta",
        "company": company,
    })


@company_access_required
def proposal_detail(request, pk):
    company = get_object_or_404(CompanyProfile, user=request.user)
    proposal = get_object_or_404(
        Proposal.objects.select_related("customer", "company").prefetch_related("items", "events"),
        pk=pk,
        company=company,
    )
    proposal._expire()
    proposal.refresh_from_db()
    public_url = request.build_absolute_uri(reverse("public_proposal", args=[proposal.public_token]))
    return render(request, "core/proposal_detail.html", {
        "proposal": proposal,
        "public_url": public_url,
        "can_follow_up": proposal.can_follow_up(),
        "service_records": proposal.service_records.select_related("asset").all(),
    })


@company_access_required
@transaction.atomic
def proposal_edit(request, pk):
    company = get_object_or_404(CompanyProfile, user=request.user)
    proposal = get_object_or_404(Proposal, pk=pk, company=company)

    if request.method == "POST":
        form = ProposalForm(request.POST, instance=proposal, company=company)
        formset = ProposalItemFormSet(request.POST, instance=proposal)
        if form.is_valid() and formset.is_valid():
            form.save()
            formset.save()
            messages.success(request, "Proposta atualizada.")
            return redirect("proposal_detail", pk=proposal.pk)
    else:
        form = ProposalForm(instance=proposal, company=company)
        formset = ProposalItemFormSet(instance=proposal)

    return render(request, "core/proposal_form.html", {
        "form": form,
        "formset": formset,
        "title": f"Editar proposta #{proposal.number}",
        "company": company,
    })


@company_access_required
@transaction.atomic
def proposal_duplicate(request, pk):
    if request.method != "POST":
        raise Http404

    company = get_object_or_404(CompanyProfile, user=request.user)
    source = get_object_or_404(Proposal.objects.prefetch_related("items"), pk=pk, company=company)

    new = Proposal.objects.create(
        company=company,
        customer=source.customer,
        service_title=f"{source.service_title} (cópia)",
        description=source.description,
        warranty=source.warranty,
        deadline=source.deadline,
        payment_terms=source.payment_terms,
        notes=source.notes,
        installation_fee=source.installation_fee,
        discount=source.discount,
        valid_until=source.valid_until,
    )
    ProposalItem.objects.bulk_create([
        ProposalItem(
            proposal=new,
            title=item.title,
            description=item.description,
            quantity=item.quantity,
            unit_price=item.unit_price,
            sort_order=item.sort_order,
        )
        for item in source.items.all()
    ])
    messages.success(request, f"Proposta duplicada como #{new.number}.")
    return redirect("proposal_edit", pk=new.pk)


@company_access_required
def proposal_follow_up_whatsapp(request, pk):
    if request.method != "POST":
        raise Http404

    company = get_object_or_404(CompanyProfile, user=request.user)
    proposal = get_object_or_404(
        Proposal.objects.select_related("customer"),
        pk=pk,
        company=company,
    )

    if not proposal.mark_follow_up(min_delay_hours=24):
        messages.info(
            request,
            "Esta proposta ainda não está pronta para o follow-up ou já recebeu uma retomada.",
        )
        return redirect("proposal_detail", pk=proposal.pk)

    text = (
        f"Olá, {proposal.customer.name}! Tudo bem? "
        f"Passando para saber se você conseguiu analisar a proposta #{proposal.number}. "
        "Ficou alguma dúvida ou existe algo que eu possa esclarecer para ajudar na sua decisão?"
    )
    phone = _digits(proposal.customer.phone)
    wa = f"https://wa.me/{phone}?text={quote(text)}" if phone else f"https://wa.me/?text={quote(text)}"
    return HttpResponseRedirect(wa)


@company_access_required
def proposal_send_whatsapp(request, pk):
    if request.method != "POST":
        raise Http404

    company = get_object_or_404(CompanyProfile, user=request.user)
    proposal = get_object_or_404(Proposal.objects.select_related("customer"), pk=pk, company=company)

    proposal.transition(Proposal.Status.SENT)

    url = request.build_absolute_uri(reverse("public_proposal", args=[proposal.public_token]))
    text = (
        f"Olá, {proposal.customer.name}! Preparei sua proposta "
        f"#{proposal.number} com todos os detalhes. Você pode visualizar aqui:\n\n{url}\n\n"
        "Qualquer dúvida, estou à disposição."
    )
    phone = _digits(proposal.customer.phone)
    wa = f"https://wa.me/{phone}?text={quote(text)}" if phone else f"https://wa.me/?text={quote(text)}"
    return HttpResponseRedirect(wa)


def public_proposal(request, token):
    proposal = get_object_or_404(
        Proposal.objects.select_related("company", "customer").prefetch_related("items"),
        public_token=token,
    )

    proposal.mark_viewed()

    company_whatsapp = _digits(proposal.company.whatsapp or proposal.company.phone)
    question_text = quote(
        f"Olá! Tenho uma dúvida sobre a proposta #{proposal.number} enviada para {proposal.customer.name}."
    )
    whatsapp_url = f"https://wa.me/{company_whatsapp}?text={question_text}" if company_whatsapp else "#"

    return render(request, "core/public_proposal.html", {
        "proposal": proposal,
        "whatsapp_url": whatsapp_url,
    })


@transaction.atomic
def public_accept(request, token):
    if request.method != "POST":
        raise Http404
    proposal = get_object_or_404(Proposal, public_token=token)

    proposal.transition(Proposal.Status.ACCEPTED)

    return redirect("public_proposal", token=token)


@transaction.atomic
def public_decline(request, token):
    if request.method != "POST":
        raise Http404
    proposal = get_object_or_404(Proposal, public_token=token)

    proposal.transition(Proposal.Status.DECLINED)

    return redirect("public_proposal", token=token)


@company_access_required
def asset_list(request):
    company = get_object_or_404(CompanyProfile, user=request.user)
    assets = (
        Asset.objects.filter(company=company)
        .select_related("customer")
        .prefetch_related("service_records")
    )
    return render(request, "core/asset_list.html", {
        "assets": assets,
        "company": company,
        "labels": company.proposal_labels,
    })


@company_access_required
def asset_detail(request, pk):
    company = get_object_or_404(CompanyProfile, user=request.user)
    asset = get_object_or_404(
        Asset.objects.select_related("customer", "company").prefetch_related("service_records__proposal"),
        pk=pk,
        company=company,
    )
    public_url = request.build_absolute_uri(reverse("public_asset_history", args=[asset.public_token]))
    qr_url = reverse("asset_qr", args=[asset.public_token])
    return render(request, "core/asset_detail.html", {
        "asset": asset,
        "public_url": public_url,
        "qr_url": qr_url,
        "labels": company.proposal_labels,
        "maintenance_schedules": asset.maintenance_schedules.filter(
            status=MaintenanceSchedule.Status.PENDING
        ).order_by("due_date"),
    })


@company_access_required
def asset_label_print(request, pk):
    company = get_object_or_404(CompanyProfile, user=request.user)
    asset = get_object_or_404(
        Asset.objects.select_related("company"),
        pk=pk,
        company=company,
        is_active=True,
    )
    public_url = request.build_absolute_uri(
        reverse("public_asset_history", args=[asset.public_token])
    )
    qr_url = reverse("asset_qr", args=[asset.public_token])
    return render(request, "core/asset_label_print.html", {
        "asset": asset,
        "company": company,
        "public_url": public_url,
        "qr_url": qr_url,
        "labels": company.proposal_labels,
    })


@company_access_required
@transaction.atomic
def proposal_warranty_create(request, pk):
    company = get_object_or_404(CompanyProfile, user=request.user)
    proposal = get_object_or_404(
        Proposal.objects.select_related("customer", "company").prefetch_related("items"),
        pk=pk,
        company=company,
    )
    if proposal.status != Proposal.Status.ACCEPTED:
        messages.info(request, "A garantia digital é liberada após o aceite da proposta.")
        return redirect("proposal_detail", pk=proposal.pk)

    if request.method == "POST":
        form = WarrantyServiceForm(request.POST, company=company, proposal=proposal)
        if form.is_valid():
            record = form.save()
            messages.success(request, "Garantia digital e histórico criados.")
            return redirect("asset_detail", pk=record.asset_id)
    else:
        form = WarrantyServiceForm(company=company, proposal=proposal)

    return render(request, "core/warranty_form.html", {
        "form": form,
        "proposal": proposal,
        "title": "Gerar garantia digital",
        "labels": company.proposal_labels,
    })


@company_access_required
@transaction.atomic
def asset_service_create(request, pk):
    company = get_object_or_404(CompanyProfile, user=request.user)
    asset = get_object_or_404(Asset.objects.select_related("customer"), pk=pk, company=company)
    if request.method == "POST":
        form = ServiceRecordForm(request.POST, company=company)
        if form.is_valid():
            record = form.save(commit=False)
            record.asset = asset
            record.save()
            form.save_schedule(record)
            messages.success(request, "Novo serviço adicionado ao histórico.")
            return redirect("asset_detail", pk=asset.pk)
    else:
        form = ServiceRecordForm(
            initial={"service_date": timezone.localdate()},
            company=company,
        )
    return render(request, "core/service_record_form.html", {
        "form": form,
        "asset": asset,
        "title": "Registrar novo serviço",
        "labels": company.proposal_labels,
    })


@company_access_required
def maintenance_list(request):
    company = get_object_or_404(CompanyProfile, user=request.user)
    schedules = (
        MaintenanceSchedule.objects.filter(
            asset__company=company,
            status=MaintenanceSchedule.Status.PENDING,
        )
        .select_related("asset__customer", "source_service_record")
        .order_by("due_date")
    )
    return render(request, "core/maintenance_list.html", {
        "schedules": schedules,
        "today": timezone.localdate(),
    })


@company_access_required
def maintenance_contact_whatsapp(request, pk):
    if request.method != "POST":
        raise Http404
    company = get_object_or_404(CompanyProfile, user=request.user)
    schedule = get_object_or_404(
        MaintenanceSchedule.objects.select_related("asset__customer"),
        pk=pk,
        asset__company=company,
        status=MaintenanceSchedule.Status.PENDING,
    )
    customer = schedule.asset.customer
    if not schedule.mark_contacted():
        messages.info(request, "Esta manutenção não está mais pendente.")
        return redirect("maintenance_list")

    if schedule.due_date < timezone.localdate():
        timing = "já chegou a data recomendada"
    else:
        timing = "está chegando a data recomendada"
    text = (
        f"Olá, {customer.name}! Tudo bem? "
        f"{timing.capitalize()} para a próxima manutenção de {schedule.asset.name}. "
        "Quer agendar um horário?"
    )
    phone = _digits(customer.phone)
    wa = f"https://wa.me/{phone}?text={quote(text)}" if phone else f"https://wa.me/?text={quote(text)}"
    return HttpResponseRedirect(wa)


@company_access_required
def maintenance_complete(request, pk):
    if request.method != "POST":
        raise Http404
    company = get_object_or_404(CompanyProfile, user=request.user)
    schedule = get_object_or_404(
        MaintenanceSchedule,
        pk=pk,
        asset__company=company,
    )
    if schedule.complete():
        messages.success(request, "Manutenção marcada como concluída.")
    return redirect("maintenance_list")


@company_access_required
def maintenance_cancel(request, pk):
    if request.method != "POST":
        raise Http404
    company = get_object_or_404(CompanyProfile, user=request.user)
    schedule = get_object_or_404(
        MaintenanceSchedule,
        pk=pk,
        asset__company=company,
    )
    if schedule.cancel():
        messages.success(request, "Lembrete de manutenção cancelado.")
    return redirect("maintenance_list")


def public_asset_history(request, token):
    asset = get_object_or_404(
        Asset.objects.select_related("company").prefetch_related("service_records"),
        public_token=token,
        is_active=True,
    )
    company_whatsapp = _digits(asset.company.whatsapp or asset.company.phone)
    message = quote(f"Olá! Estou consultando o histórico de {asset.name} pelo BK Capta.")
    whatsapp_url = f"https://wa.me/{company_whatsapp}?text={message}" if company_whatsapp else "#"
    return render(request, "core/public_asset_history.html", {
        "asset": asset,
        "company": asset.company,
        "whatsapp_url": whatsapp_url,
        "labels": asset.company.proposal_labels,
    })


def public_service_certificate(request, token):
    record = get_object_or_404(
        ServiceRecord.objects.select_related("asset__company"),
        certificate_token=token,
        asset__is_active=True,
    )
    history_url = reverse("public_asset_history", args=[record.asset.public_token])
    company_whatsapp = _digits(record.asset.company.whatsapp or record.asset.company.phone)
    message = quote(f"Olá! Estou consultando o certificado do serviço {record.title} pelo BK Capta.")
    whatsapp_url = f"https://wa.me/{company_whatsapp}?text={message}" if company_whatsapp else "#"
    return render(request, "core/public_service_certificate.html", {
        "record": record,
        "asset": record.asset,
        "company": record.asset.company,
        "history_url": history_url,
        "whatsapp_url": whatsapp_url,
        "labels": record.asset.company.proposal_labels,
    })


@require_safe
def asset_qr(request, token):
    asset = get_object_or_404(Asset, public_token=token, is_active=True)
    public_url = request.build_absolute_uri(reverse("public_asset_history", args=[asset.public_token]))
    image = qrcode.make(
        public_url,
        image_factory=qrcode.image.svg.SvgPathImage,
        box_size=10,
        border=2,
    )
    buffer = BytesIO()
    image.save(buffer)
    response = HttpResponse(buffer.getvalue(), content_type="image/svg+xml")
    response["Cache-Control"] = "public, max-age=86400"
    return response


@require_safe
def health(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except DatabaseError:
        response = JsonResponse({"status": "unavailable"}, status=503)
    else:
        response = JsonResponse({"status": "ok"})
    response["Cache-Control"] = "no-store"
    return response
