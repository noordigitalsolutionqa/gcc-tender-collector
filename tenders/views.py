from zoneinfo import ZoneInfo

from django import forms
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import redirect, render
from django.utils import timezone

from .classify import CATEGORIES, classify
from .models import BUYERS, COUNTRIES, Tender

ZONES = {
    "AE": "Asia/Dubai", "OM": "Asia/Muscat", "SA": "Asia/Riyadh",
    "QA": "Asia/Qatar", "KW": "Asia/Kuwait", "BH": "Asia/Bahrain",
}


class RFQForm(forms.ModelForm):
    deadline = forms.DateTimeField(
        label="Closing date and time in the selected country's local time",
        input_formats=["%Y-%m-%dT%H:%M"],
        widget=forms.DateTimeInput(attrs={"type": "datetime-local"}),
    )

    class Meta:
        model = Tender
        fields = ("reference", "title", "buyer", "country", "description", "official_url", "deadline")
        labels = {"official_url": "Official notice or document link (optional)"}

    def clean(self):
        values = super().clean()
        if values.get("deadline") and values.get("country"):
            deadline = values["deadline"].replace(tzinfo=ZoneInfo(ZONES[values["country"]]))
            if deadline <= timezone.now():
                self.add_error("deadline", "Enter a future closing time.")
            values["deadline"] = deadline
        return values


@staff_member_required
def index(request):
    search = request.GET.get("q", "").strip()[:150]
    country = request.GET.get("country", "")
    buyer = request.GET.get("buyer", "")
    category = request.GET.get("category", "")
    status = request.GET.get("status", "")
    tenders = Tender.objects.order_by("-updated", "-id")
    if search:
        tenders = tenders.filter(
            Q(title__icontains=search) | Q(description__icontains=search) |
            Q(reference__icontains=search) | Q(buyer__icontains=search)
        )
    if country:
        tenders = tenders.filter(country=country)
    if buyer:
        tenders = tenders.filter(buyer_type=buyer)
    if category:
        tenders = tenders.filter(category=category)
    if status:
        tenders = tenders.filter(status=status)
    page = Paginator(tenders, 30).get_page(request.GET.get("page"))
    params = request.GET.copy()
    params.pop("page", None)
    return render(request, "tenders/index.html", {
        "page": page, "params": params.urlencode(), "countries": COUNTRIES, "buyers": BUYERS,
        "categories": sorted([*CATEGORIES, "Unclassified"]), "statuses": Tender._meta.get_field("status").choices,
        "q": search, "country": country, "buyer": buyer, "category": category, "status": status,
    })


@login_required
def submit(request):
    form = RFQForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        tender = form.save(commit=False)
        tender.submitted_by = request.user
        tender.buyer_type = "private"
        tender.notice_type = "RFQ"
        tender.closing_date = tender.deadline.date()
        tender.original_deadline = request.POST["deadline"]
        tender.category, tender.tags = classify(tender.title, tender.description)
        tender.save()
        return redirect("submitted")
    return render(request, "tenders/submit.html", {"form": form})


@login_required
def submitted(request):
    return render(request, "tenders/submit.html", {"submitted": True})
