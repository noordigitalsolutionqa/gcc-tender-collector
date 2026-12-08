from datetime import timedelta
from urllib.parse import urlsplit

from django.conf import settings
from django.core.mail import send_mail
from django.core.management.base import BaseCommand, CommandError
from django.db.models import F, Q
from django.urls import reverse
from django.utils import timezone

from tenders.models import SavedSearch
from tenders.portal import available, matches


class Command(BaseCommand):
    help = "Send daily email digests for opted-in saved searches."

    def handle(self, *args, **options):
        if not settings.GCC_DIGEST_ENABLED:
            raise CommandError("Configure SMTP and set GCC_DIGEST_ENABLED=1.")
        base = urlsplit(settings.GCC_SITE_URL)
        if base.scheme not in {"http", "https"} or not base.netloc:
            raise CommandError("Set GCC_SITE_URL to the origin of your portal.")
        now = timezone.now()
        yesterday = now - timedelta(days=1)
        due = SavedSearch.objects.select_related("user").filter(
            email_enabled=True, user__is_active=True, user__verifiedemail__email=F("user__email"),
        ).exclude(user__email="").filter(
            Q(last_digest__isnull=True) | Q(last_digest__lte=yesterday),
        )
        for search in due:
            rows = matches(
                available().filter(status="open", updated__lte=now, updated__gt=search.last_digest or yesterday),
                search.keyword, search.country, search.buyer_type, search.category,
            ).order_by("-updated")
            total = rows.count()
            if total:
                lines = [f"{total} new or updated tenders for {search.name}.", ""]
                for tender in rows[:20]:
                    link = settings.GCC_SITE_URL + reverse("tender-detail", args=[tender.pk])
                    lines.extend((f"{tender.title} ({tender.get_country_display()})", link, ""))
                edit = settings.GCC_SITE_URL + reverse("search-edit", args=[search.pk])
                lines.append(f"Manage email alerts for this search: {edit}")
                delivered = send_mail(
                    "GCC tender matches", "\n".join(lines), None, [search.user.email],
                )
                if not delivered:
                    raise CommandError(f"Could not send digest for search {search.pk}.")
            search.last_digest = now
            search.save(update_fields=["last_digest"])
