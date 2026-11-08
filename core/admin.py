from django.contrib import admin

from .models import (
    Asset,
    CompanyProfile,
    Customer,
    MaintenanceSchedule,
    Proposal,
    ProposalEvent,
    ProposalItem,
    ProposalTemplate,
    ServiceRecord,
)


class ProposalItemInline(admin.TabularInline):
    model = ProposalItem
    extra = 0


@admin.register(ProposalTemplate)
class ProposalTemplateAdmin(admin.ModelAdmin):
    list_display = ("name", "segment", "slug", "is_active", "updated_at")
    list_filter = ("is_active", "segment")
    search_fields = ("name", "segment", "slug")


@admin.register(Proposal)
class ProposalAdmin(admin.ModelAdmin):
    list_display = ("number", "company", "customer", "status", "view_count", "created_at")
    list_filter = ("status", "company")
    search_fields = ("customer__name", "service_title")
    inlines = [ProposalItemInline]


@admin.register(CompanyProfile)
class CompanyProfileAdmin(admin.ModelAdmin):
    list_display = ("trade_name", "user", "email", "access_status", "access_until", "created_at")
    list_filter = ("access_status", "access_until")
    search_fields = ("trade_name", "user__username", "email")
    readonly_fields = ("created_at", "last_proposal_number")

admin.site.register(Customer)
admin.site.register(ProposalEvent)


class ServiceRecordInline(admin.TabularInline):
    model = ServiceRecord
    extra = 0


@admin.register(Asset)
class AssetAdmin(admin.ModelAdmin):
    list_display = ("name", "customer", "company", "brand", "model", "is_active", "created_at")
    list_filter = ("is_active", "company")
    search_fields = ("name", "brand", "model", "serial_number", "customer__name")
    inlines = [ServiceRecordInline]


@admin.register(ServiceRecord)
class ServiceRecordAdmin(admin.ModelAdmin):
    list_display = ("title", "asset", "service_date", "warranty_until", "proposal", "created_at")
    list_filter = ("service_date", "warranty_until")
    search_fields = ("title", "description", "asset__name", "asset__customer__name")


@admin.register(MaintenanceSchedule)
class MaintenanceScheduleAdmin(admin.ModelAdmin):
    list_display = ("asset", "due_date", "status", "last_contacted_at", "contact_count")
    list_filter = ("status", "due_date")
    search_fields = ("asset__name", "asset__customer__name", "asset__company__trade_name")
