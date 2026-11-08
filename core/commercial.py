"""Public plan information; checkout visits never activate an account."""
from urllib.parse import quote

from django.conf import settings


def commercial_context(request):
    phone = settings.BKCAPTA_SUPPORT_WHATSAPP
    return {
        "monthly_price": settings.BKCAPTA_MONTHLY_PRICE,
        "support_whatsapp_url": (
            f"https://wa.me/{phone}?text=" + quote("Olá! Preciso de ajuda com o BK Capta.")
            if phone else ""
        ),
        "support_whatsapp_label": f"({phone[2:4]}) {phone[4:9]}-{phone[9:]}" if phone else "",
        "cakto_checkout_url": settings.BKCAPTA_CAKTO_CHECKOUT_URL,
    }
