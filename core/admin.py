from django.contrib import admin

from .models import CompanyProfile, Customer, Proposal, ProposalEvent, ProposalItem, ProposalTemplate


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


admin.site.register(CompanyProfile)
admin.site.register(Customer)
admin.site.register(ProposalEvent)
