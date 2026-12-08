from django import forms
from django.conf import settings
from zoneinfo import ZoneInfo
from django.core import signing
from django.core.mail import send_mail
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm
from django.core.paginator import Paginator
from django.db.models import Count, F, OuterRef, Q, Subquery
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from .classify import CATEGORIES
from .translation import contains_arabic
from .models import BUYERS, COUNTRIES, Bookmark, ImportRun, SavedSearch, Source, Tender, VerifiedEmail


def available():
    now = timezone.now()
    return Tender.objects.select_related("source").filter(public=True).exclude(status="review").exclude(
        status="open", deadline__lte=now,
    )


def matches(queryset, keyword="", country="", buyer_type="", category=""):
    if keyword:
        queryset = queryset.filter(
            Q(title__icontains=keyword) | Q(description__icontains=keyword)
            | Q(reference__icontains=keyword) | Q(buyer__icontains=keyword)
            | Q(english_title__icontains=keyword) | Q(english_buyer__icontains=keyword)
            | Q(english_description__icontains=keyword)
        )
    for field, value in (("country", country), ("buyer_type", buyer_type), ("category", category)):
        if value:
            queryset = queryset.filter(**{field: value})
    return queryset


class SearchFilters(forms.Form):
    keyword = forms.CharField(max_length=150, required=False, widget=forms.TextInput(attrs={"placeholder": "HVAC, software, cleaning…"}))
    country = forms.ChoiceField(choices=[("", "All GCC countries"), *COUNTRIES], required=False)
    buyer_type = forms.ChoiceField(choices=[("", "All buyers"), *BUYERS], required=False)
    category = forms.ChoiceField(choices=[("", "All sectors"), *((value, value) for value in sorted(CATEGORIES))], required=False)


class RegisterForm(UserCreationForm):
    email = forms.EmailField()


class SavedSearchForm(forms.ModelForm):
    class Meta:
        model = SavedSearch
        fields = ("name", "keyword", "country", "buyer_type", "category", "email_enabled")

    category = forms.ChoiceField(choices=SearchFilters.base_fields["category"].choices, required=False)


def home(request):
    open_notices = available().filter(status="open")
    counts = {
        row["country"]: row["total"]
        for row in open_notices.values("country").annotate(total=Count("id"))
    }
    countries = [(code, name, counts.get(code, 0)) for code, name in COUNTRIES]
    return render(request, "tenders/home.html", {
        "countries": countries,
        "latest": open_notices.order_by("-first_seen", "-id")[:6],
        "form": SearchFilters(),
    })


def coverage(request):
    latest = ImportRun.objects.filter(source=OuterRef("pk"), finished__isnull=False).order_by("-finished", "-pk")
    successful = latest.filter(error="")
    sources = Source.objects.annotate(
        latest_run=Subquery(latest.values("finished")[:1]),
        latest_error=Subquery(latest.values("error")[:1]),
        last_success=Subquery(successful.values("finished")[:1]),
    ).order_by("country", "name")
    return render(request, "tenders/coverage.html", {
        "groups": [(name, [source for source in sources if source.country == code]) for code, name in COUNTRIES],
    })


def catalogue(request):
    form = SearchFilters(request.GET if request.GET else None)
    rows = available()
    if form.is_valid():
        rows = matches(rows, **form.cleaned_data)
    selected = request.GET.get("status", "open")
    if selected in {"open", "closed", "awarded", "cancelled"}:
        rows = rows.filter(status=selected)
    sort = request.GET.get("sort", "new")
    order = [F("closing_date").asc(nulls_last=True), F("deadline").asc(nulls_last=True), "-id"] if sort == "closing" else ["-first_seen", "-id"]
    page = Paginator(rows.order_by(*order), 24).get_page(request.GET.get("page"))
    params = request.GET.copy()
    params.pop("page", None)
    return render(request, "tenders/catalogue.html", {
        "form": form, "page": page, "params": params.urlencode(),
        "status": selected, "sort": sort,
    })


def detail(request, pk):
    tender = get_object_or_404(available(), pk=pk)
    saved = request.user.is_authenticated and Bookmark.objects.filter(user=request.user, tender=tender).exists()
    zone = tender.source.time_zone if tender.source else {
        "AE": "Asia/Dubai", "SA": "Asia/Riyadh", "QA": "Asia/Qatar",
        "OM": "Asia/Muscat", "KW": "Asia/Kuwait", "BH": "Asia/Bahrain",
    }[tender.country]
    labels = {
        "published_date": "Publication or opening date",
        "purchase_before": "Purchase before",
        "tender_fee": "Tender fee",
        "bid_bond": "Bid security",
        "eligibility": "Eligibility",
        "publisher_category": "Publisher category",
    }
    return render(request, "tenders/detail.html", {
        "tender": tender, "saved": saved,
        "publisher_details": [(label, tender.publisher_details[key]) for key, label in labels.items() if tender.publisher_details.get(key)],
        "local_deadline": timezone.localtime(tender.deadline, ZoneInfo(zone)) if tender.deadline else None,
        "deadline_zone": zone,
        "arabic_notice": contains_arabic(tender.title + tender.description + tender.buyer),
    })


def register(request):
    form = RegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save(commit=False)
        user.email = form.cleaned_data["email"]
        user.save()
        login(request, user)
        return redirect("account")
    return render(request, "tenders/register.html", {"form": form})


@login_required
def account(request):
    bookmarks = available().filter(bookmark__user=request.user).order_by("-bookmark__created")
    return render(request, "tenders/account.html", {
        "bookmarks": bookmarks,
        "email_delivery": settings.GCC_DIGEST_ENABLED,
        "email_verified": VerifiedEmail.objects.filter(user=request.user, email=request.user.email).exists(),
        "submissions": Tender.objects.filter(submitted_by=request.user).order_by("-first_seen")[:30],
        "searches": SavedSearch.objects.filter(user=request.user).order_by("name"),
    })


@login_required
@require_POST
def toggle_bookmark(request, pk):
    tender = get_object_or_404(available(), pk=pk)
    bookmark, created = Bookmark.objects.get_or_create(user=request.user, tender=tender)
    if not created:
        bookmark.delete()
    return redirect("tender-detail", pk=pk)


@login_required
def saved_search(request, pk=None):
    search = get_object_or_404(SavedSearch, pk=pk, user=request.user) if pk else None
    form = SavedSearchForm(request.POST or None, instance=search, initial=request.GET)
    if request.method == "POST" and form.is_valid():
        item = form.save(commit=False)
        item.user = request.user
        item.save()
        return redirect("account")
    return render(request, "tenders/saved_search.html", {"form": form})


@login_required
@require_POST
def remove_search(request, pk):
    get_object_or_404(SavedSearch, pk=pk, user=request.user).delete()
    return redirect("account")


@login_required
@require_POST
def send_verification(request):
    if not settings.GCC_DIGEST_ENABLED or not settings.GCC_SITE_URL or not request.user.email:
        return redirect("account")
    if VerifiedEmail.objects.filter(user=request.user, email=request.user.email).exists():
        return redirect("account")
    previous = request.session.get("verification_sent_at", 0)
    now = int(timezone.now().timestamp())
    if now - previous < 300:
        return render(request, "tenders/verify.html", {"waiting": True})
    token = signing.dumps([request.user.pk, request.user.email], salt="tenders.verify-email")
    link = settings.GCC_SITE_URL + reverse("verify-email", args=[token])
    send_mail("Verify your GCC Tender Portal email", link, None, [request.user.email])
    request.session["verification_sent_at"] = now
    return render(request, "tenders/verify.html", {"waiting": True})


@login_required
def verify_email(request, token):
    try:
        user_id, email = signing.loads(token, salt="tenders.verify-email", max_age=86400)
    except (signing.BadSignature, ValueError, TypeError):
        return render(request, "tenders/verify.html", status=400)
    if user_id != request.user.pk or email != request.user.email:
        return render(request, "tenders/verify.html", status=400)
    if request.method == "POST":
        VerifiedEmail.objects.update_or_create(user=request.user, defaults={"email": email})
        return redirect("account")
    return render(request, "tenders/verify.html", {"confirm": True})
