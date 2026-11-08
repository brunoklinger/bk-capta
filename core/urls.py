from django.urls import path
from . import views

urlpatterns = [
    path("health/", views.health, name="health"),
    path("", views.dashboard, name="dashboard"),
    path("cadastro/", views.signup, name="signup"),
    path("minha-conta/", views.account_status, name="account_status"),
    path("primeiros-passos/", views.getting_started, name="getting_started"),
    path("empresa/", views.company_settings, name="company_settings"),

    path("clientes/", views.customer_list, name="customer_list"),
    path("clientes/novo/", views.customer_create, name="customer_create"),

    path("propostas/", views.proposal_list, name="proposal_list"),
    path("propostas/nova/", views.proposal_create, name="proposal_create"),
    path("propostas/<int:pk>/", views.proposal_detail, name="proposal_detail"),
    path("propostas/<int:pk>/editar/", views.proposal_edit, name="proposal_edit"),
    path("propostas/<int:pk>/duplicar/", views.proposal_duplicate, name="proposal_duplicate"),
    path("propostas/<int:pk>/whatsapp/", views.proposal_send_whatsapp, name="proposal_send_whatsapp"),
    path("propostas/<int:pk>/follow-up/", views.proposal_follow_up_whatsapp, name="proposal_follow_up_whatsapp"),
    path("propostas/<int:pk>/garantia/nova/", views.proposal_warranty_create, name="proposal_warranty_create"),

    path("garantias/", views.asset_list, name="asset_list"),
    path("garantias/<int:pk>/", views.asset_detail, name="asset_detail"),
    path("garantias/<int:pk>/novo-servico/", views.asset_service_create, name="asset_service_create"),
    path("garantias/<int:pk>/etiqueta/", views.asset_label_print, name="asset_label_print"),

    path("manutencoes/", views.maintenance_list, name="maintenance_list"),
    path("manutencoes/<int:pk>/whatsapp/", views.maintenance_contact_whatsapp, name="maintenance_contact_whatsapp"),
    path("manutencoes/<int:pk>/concluir/", views.maintenance_complete, name="maintenance_complete"),
    path("manutencoes/<int:pk>/cancelar/", views.maintenance_cancel, name="maintenance_cancel"),

    path("p/<uuid:token>/", views.public_proposal, name="public_proposal"),
    path("p/<uuid:token>/aceitar/", views.public_accept, name="public_accept"),
    path("p/<uuid:token>/recusar/", views.public_decline, name="public_decline"),

    path("historico/<uuid:token>/", views.public_asset_history, name="public_asset_history"),
    path("historico/<uuid:token>/qr.svg", views.asset_qr, name="asset_qr"),
    path("certificado/<uuid:token>/", views.public_service_certificate, name="public_service_certificate"),
]
