from django.contrib import admin

from .models import ImportRun, Revision, Source, Tender


@admin.register(Source)
class SourceAdmin(admin.ModelAdmin):
    list_display = ("name", "country", "format", "enabled", "interval_minutes", "next_check")
    list_filter = ("country", "buyer_type", "enabled")


@admin.register(Tender)
class TenderAdmin(admin.ModelAdmin):
    actions = ("publish_selected", "unpublish_selected")

    @admin.action(description="Publish selected reviewed tenders")
    def publish_selected(self, request, queryset):
        count = queryset.exclude(status="review").update(public=True)
        self.message_user(request, f"Published {count} reviewed tenders.")

    @admin.action(description="Remove selected tenders from the public catalogue")
    def unpublish_selected(self, request, queryset):
        count = queryset.update(public=False)
        self.message_user(request, f"Removed {count} tenders from the public catalogue.")

    list_display = ("title", "reference", "buyer", "country", "category", "status", "deadline", "public")
    list_filter = ("status", "country", "buyer_type", "category", "public")
    search_fields = ("title", "reference", "buyer", "description", "english_title", "english_buyer", "english_description")


@admin.register(ImportRun)
class ImportRunAdmin(admin.ModelAdmin):
    list_display = ("source", "started", "finished", "counts", "error")
    list_filter = ("source",)
    readonly_fields = ("source", "started", "finished", "counts", "error")

    def has_add_permission(self, request):
        return False


@admin.register(Revision)
class RevisionAdmin(admin.ModelAdmin):
    list_display = ("tender", "recorded")
    readonly_fields = ("tender", "recorded", "snapshot")

    def has_add_permission(self, request):
        return False
