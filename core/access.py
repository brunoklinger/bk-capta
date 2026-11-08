from functools import wraps

from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect

from .models import CompanyProfile


def company_access_required(view):
    """Check commercial access on every private request, including direct POSTs."""
    @login_required
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        try:
            company = request.user.company
        except CompanyProfile.DoesNotExist:
            # Preserve the existing setup path for admin-created accounts.
            company = None
        if company is not None and not company.has_active_access:
            return redirect("account_status")
        return view(request, *args, **kwargs)
    return wrapped
