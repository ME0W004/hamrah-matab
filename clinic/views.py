from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.db import IntegrityError, transaction
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods, require_safe

from .forms import HealthForm, PatientInfoForm, RegistrationForm, SignInForm, show_duplicate_error
from .models import HealthRecord, PatientProfile, Role, User


class SignInView(LoginView):
    template_name = "clinic/login.html"
    authentication_form = SignInForm


def patient_only(view):
    @never_cache
    @login_required
    @wraps(view)
    def authorized(request, *args, **kwargs):
        if request.user.role == Role.PATIENT:
            profile = PatientProfile.objects.filter(user=request.user).first()
            if profile:
                return view(request, profile, *args, **kwargs)
        return render(request, "clinic/403.html", status=403)

    return authorized


@sensitive_post_parameters()
@never_cache
@require_http_methods(["GET", "HEAD", "POST"])
def register(request):
    if request.user.is_authenticated:
        return redirect("home")
    form = RegistrationForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        try:
            with transaction.atomic():
                user = User.objects.create_user(data["username"], password=data["password"], role=Role.PATIENT)
                PatientProfile.objects.create(
                    user=user, full_name=data["full_name"], national_id=data["national_id"], mobile=data["mobile"],
                )
        except IntegrityError as error:
            show_duplicate_error(form, error)
        else:
            request.session["registration_complete"] = True
            return redirect("registration_complete")
    return render(request, "clinic/register.html", {"form": form})


@never_cache
@require_safe
def registration_complete(request):
    if not request.session.pop("registration_complete", False):
        return redirect("login")
    return render(request, "clinic/registration_complete.html")


@patient_only
@require_safe
def home(request, profile):
    return render(request, "clinic/home.html", {"profile": profile})


@sensitive_post_parameters()
@patient_only
@require_http_methods(["GET", "HEAD", "POST"])
def personal_info(request, profile):
    form = PatientInfoForm(request.POST if request.method == "POST" else None, profile=profile)
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                PatientProfile.objects.filter(pk=profile.pk).update(**form.cleaned_data)
        except IntegrityError as error:
            show_duplicate_error(form, error)
        else:
            messages.success(request, "مشخصات فردی و تماس ذخیره شد.")
            return redirect("personal_info")
    return render(request, "clinic/profile.html", {"form": form, "profile": profile})


@patient_only
@require_safe
def health(request, profile):
    record = HealthRecord.objects.filter(patient=profile).first()
    return render(request, "clinic/health.html", {"record": record, "profile": profile})


@sensitive_post_parameters()
@patient_only
@require_http_methods(["GET", "HEAD", "POST"])
def edit_health(request, profile):
    record = HealthRecord.objects.filter(patient=profile).first()
    form = HealthForm(request.POST if request.method == "POST" else None, instance=record)
    if request.method == "POST" and form.is_valid():
        HealthRecord.objects.update_or_create(patient=profile, defaults=form.cleaned_data)
        messages.success(request, "پروندهٔ سلامت ذخیره شد.")
        return redirect("health")
    return render(request, "clinic/health_form.html", {"form": form, "record": record})


def csrf_failure(request, reason=""):
    return render(request, "clinic/csrf_failure.html", status=403)
