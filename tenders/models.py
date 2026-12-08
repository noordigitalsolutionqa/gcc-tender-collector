from django.conf import settings
from django.db import models

COUNTRIES = [
    ("AE", "United Arab Emirates"), ("SA", "Saudi Arabia"), ("QA", "Qatar"),
    ("OM", "Oman"), ("KW", "Kuwait"), ("BH", "Bahrain"),
]
BUYERS = [("government", "Government"), ("state", "State-owned"), ("private", "Private")]


class Source(models.Model):
    name = models.CharField(max_length=150, unique=True)
    country = models.CharField(max_length=2, choices=COUNTRIES)
    buyer_type = models.CharField(max_length=12, choices=BUYERS)
    url = models.URLField(max_length=1000)
    format = models.CharField(max_length=8, choices=[("json", "JSON"), ("html", "HTML"), ("pdf", "PDF")])
    mapping = models.JSONField(default=dict, blank=True, help_text="See README for field mappings.")
    time_zone = models.CharField(max_length=64)
    enabled = models.BooleanField(default=False)
    interval_minutes = models.PositiveIntegerField(default=15)
    next_check = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return self.name


class Tender(models.Model):
    source = models.ForeignKey(Source, null=True, blank=True, on_delete=models.PROTECT)
    submitted_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT)
    reference = models.CharField(max_length=180)
    title = models.CharField(max_length=350)
    buyer = models.CharField(max_length=200)
    country = models.CharField(max_length=2, choices=COUNTRIES)
    buyer_type = models.CharField(max_length=12, choices=BUYERS)
    description = models.TextField(blank=True)
    english_title = models.CharField(max_length=350, blank=True)
    english_buyer = models.CharField(max_length=200, blank=True)
    english_description = models.TextField(blank=True)
    translation_machine = models.BooleanField(default=False)
    publisher_details = models.JSONField(default=dict, blank=True)
    notice_type = models.CharField(max_length=40, default="Tender")
    official_url = models.URLField(max_length=1000, blank=True)
    deadline = models.DateTimeField(null=True, blank=True, db_index=True)
    closing_date = models.DateField(null=True, blank=True, db_index=True)
    original_deadline = models.CharField(max_length=200, blank=True)
    category = models.CharField(max_length=80, blank=True)
    tags = models.JSONField(default=list, blank=True)
    status = models.CharField(max_length=12, db_index=True, default="review", choices=[
        ("review", "Needs review"), ("open", "Open"), ("closed", "Closed"),
        ("cancelled", "Cancelled"), ("awarded", "Awarded"),
    ])
    public = models.BooleanField(default=False)
    first_seen = models.DateTimeField(auto_now_add=True)
    updated = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["source", "reference"], name="unique_source_reference")]

    def __str__(self):
        return f"{self.reference} — {self.title}"


class Revision(models.Model):
    tender = models.ForeignKey(Tender, on_delete=models.CASCADE)
    recorded = models.DateTimeField(auto_now_add=True)
    snapshot = models.JSONField()


class ImportRun(models.Model):
    source = models.ForeignKey(Source, on_delete=models.CASCADE)
    started = models.DateTimeField(auto_now_add=True)
    finished = models.DateTimeField(null=True)
    counts = models.JSONField(default=dict)
    error = models.TextField(blank=True)


class Bookmark(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    tender = models.ForeignKey(Tender, on_delete=models.CASCADE)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "tender"], name="unique_bookmark")]


class SavedSearch(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    name = models.CharField(max_length=100)
    keyword = models.CharField(max_length=150, blank=True)
    country = models.CharField(max_length=2, choices=COUNTRIES, blank=True)
    buyer_type = models.CharField(max_length=12, choices=BUYERS, blank=True)
    category = models.CharField(max_length=80, blank=True)
    email_enabled = models.BooleanField(default=False)
    last_digest = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return self.name


class VerifiedEmail(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    email = models.EmailField()
    verified_at = models.DateTimeField(auto_now_add=True)
