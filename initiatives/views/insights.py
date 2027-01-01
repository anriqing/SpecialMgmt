from django.contrib.auth.decorators import login_required
from django.shortcuts import render

from initiatives.services.insights import management_overview


@login_required
def overview(request):
    return render(request, "initiatives/overview.html", management_overview())
