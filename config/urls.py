from django.contrib.auth.views import LogoutView
from django.urls import path

from clinic import views

urlpatterns = [
    path("", views.home, name="home"),
    path("login/", views.SignInView.as_view(), name="login"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("register/", views.register, name="register"),
    path("register/complete/", views.registration_complete, name="registration_complete"),
    path("patient/profile/", views.personal_info, name="personal_info"),
    path("patient/health/", views.health, name="health"),
    path("patient/health/edit/", views.edit_health, name="edit_health"),
]
