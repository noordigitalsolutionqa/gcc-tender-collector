from django.contrib import admin
from django.contrib.auth import views as auth
from django.urls import path

from tenders import portal, views

urlpatterns = [
    path("", portal.home, name="home"),
    path("tenders/", portal.catalogue, name="catalogue"),
    path("coverage/", portal.coverage, name="coverage"),
    path("tenders/<int:pk>/", portal.detail, name="tender-detail"),
    path("tenders/<int:pk>/save/", portal.toggle_bookmark, name="tender-bookmark"),
    path("account/", portal.account, name="account"),
    path("account/verify/send/", portal.send_verification, name="send-verification"),
    path("account/verify/<str:token>/", portal.verify_email, name="verify-email"),
    path("account/search/new/", portal.saved_search, name="search-new"),
    path("account/search/<int:pk>/", portal.saved_search, name="search-edit"),
    path("account/search/<int:pk>/remove/", portal.remove_search, name="search-remove"),
    path("accounts/register/", portal.register, name="register"),
    path("accounts/login/", auth.LoginView.as_view(template_name="tenders/login.html"), name="login"),
    path("accounts/logout/", auth.LogoutView.as_view(), name="logout"),
    path("staff/tenders/", views.index, name="index"),
    path("admin/", admin.site.urls),
    path("rfq/", views.submit, name="submit"),
    path("rfq/submitted/", views.submitted, name="submitted"),
]
