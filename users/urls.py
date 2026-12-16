from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

urlpatterns = [
    path("settings/", views.SettingsView.as_view(), name="settings"),
    path("profile/", views.ProfileView.as_view(), name="profile"),
    path("auth/register/", views.RegisterView.as_view(), name="register"),
    path("auth/login/", views.SignInView.as_view(), name="login"),
    path("auth/logout/", auth_views.LogoutView.as_view(), name="logout"),
]
