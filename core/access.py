from functools import partial, wraps

from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect

from .models import CompanyProfile


def company_access_required(view=None, *, allow_setup=False):
    """Check commercial access on every private request, including direct POSTs."""
    if view is None:
        return partial(company_access_required, allow_setup=allow_setup)

    @login_required
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        try:
            company = request.user.company
        except CompanyProfile.DoesNotExist:
            company = None
        if company is None and not allow_setup:
            return redirect("company_settings")
        if company is not None and not company.has_active_access:
            return redirect("account_status")
        return view(request, *args, **kwargs)
    return wrapped
