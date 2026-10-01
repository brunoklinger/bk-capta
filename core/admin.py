from django.contrib import admin
from .models import CompanyProfile, Customer, Proposal, ProposalItem, ProposalEvent

class ProposalItemInline(admin.TabularInline):
    model = ProposalItem
    extra = 0

@admin.register(Proposal)
class ProposalAdmin(admin.ModelAdmin):
    list_display = ("number", "company", "customer", "status", "view_count", "created_at")
    list_filter = ("status", "company")
    search_fields = ("customer__name", "service_title")
    inlines = [ProposalItemInline]

admin.site.register(CompanyProfile)
admin.site.register(Customer)
admin.site.register(ProposalEvent)
