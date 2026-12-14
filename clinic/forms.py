import re
from datetime import date

from django import forms
from django.contrib.auth import password_validation
from django.contrib.auth.forms import AuthenticationForm
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.utils import timezone

from .models import HealthRecord, PatientProfile, User
from .validators import DIGITS, USERNAME_HELP, normalize_mobile, normalize_national_id, validate_username

DUPLICATE_MESSAGES = {
    "username": "این نام کاربری قبلاً ثبت شده است.",
    "national_id": "این کد ملی قبلاً ثبت شده است.",
    "mobile": "این شمارهٔ همراه قبلاً ثبت شده است.",
}
UNIQUE_FIELDS = {
    "clinic_user_username_key": "username",
    "clinic_unique_national_id": "national_id",
    "clinic_unique_mobile": "mobile",
}
REQUIRED = {"required": "این فیلد را تکمیل کنید."}


def show_duplicate_error(form, error: IntegrityError):
    field = UNIQUE_FIELDS.get(error.__cause__.diag.constraint_name)
    if field is None:
        raise error
    form.add_error(field, DUPLICATE_MESSAGES[field])


class PatientInfoForm(forms.Form):
    full_name = forms.CharField(
        label="نام و نام خانوادگی", max_length=120, error_messages=REQUIRED,
        widget=forms.TextInput(attrs={"autocomplete": "name"}),
    )
    national_id = forms.CharField(
        label="کد ملی", error_messages=REQUIRED,
        help_text="۱۰ رقم، همراه با صفرهای آغازین",
        widget=forms.TextInput(attrs={"dir": "ltr", "inputmode": "numeric", "data-national-id": ""}),
    )
    mobile = forms.CharField(
        label="شمارهٔ همراه", error_messages=REQUIRED,
        help_text="مانند ۰۹۱۲۳۴۵۶۷۸۹ یا ‎+۹۸۹۱۲۳۴۵۶۷۸۹",
        widget=forms.TextInput(attrs={"dir": "ltr", "inputmode": "tel", "autocomplete": "tel"}),
    )

    def __init__(self, *args, profile=None, **kwargs):
        self.profile = profile
        if profile is not None:
            kwargs["initial"] = {name: getattr(profile, name) for name in PatientInfoForm.base_fields}
        super().__init__(*args, **kwargs)

    def clean_national_id(self):
        return self.unique_value("national_id", normalize_national_id(self.cleaned_data["national_id"]))

    def clean_mobile(self):
        return self.unique_value("mobile", normalize_mobile(self.cleaned_data["mobile"]))

    def unique_value(self, field, value):
        profiles = PatientProfile.objects.filter(**{field: value})
        if self.profile:
            profiles = profiles.exclude(pk=self.profile.pk)
        if profiles.exists():
            raise ValidationError(DUPLICATE_MESSAGES[field])
        return value


class RegistrationForm(PatientInfoForm):
    username = forms.CharField(
        label="نام کاربری", max_length=30, help_text=USERNAME_HELP, error_messages=REQUIRED,
        widget=forms.TextInput(attrs={"dir": "ltr", "autocomplete": "username", "autocapitalize": "none"}),
    )
    password = forms.CharField(
        label="گذرواژه", strip=False, error_messages=REQUIRED,
        help_text="دست‌کم ۱۰ نویسه، متفاوت از نام کاربری و شامل چیزی بیش از اعداد",
        widget=forms.PasswordInput(attrs={"dir": "ltr", "autocomplete": "new-password"}),
    )
    password_confirmation = forms.CharField(
        label="تکرار گذرواژه", strip=False, error_messages=REQUIRED,
        widget=forms.PasswordInput(attrs={"dir": "ltr", "autocomplete": "new-password"}),
    )

    def clean_username(self):
        username = self.cleaned_data["username"].lower()
        validate_username(username)
        if User.objects.filter(username=username).exists():
            raise ValidationError(DUPLICATE_MESSAGES["username"])
        return username

    def clean(self):
        data = super().clean()
        password = data.get("password")
        confirmation = data.get("password_confirmation")
        if password and confirmation and password != confirmation:
            self.add_error("password_confirmation", "تکرار گذرواژه با گذرواژه یکسان نیست.")
        if password:
            account = User(username=data.get("username", ""), first_name=data.get("full_name", ""))
            try:
                password_validation.validate_password(password, account)
            except ValidationError as error:
                self.add_error("password", error)
        return data


class SignInForm(AuthenticationForm):
    username = forms.CharField(
        label="نام کاربری یا شمارهٔ همراه", max_length=150, error_messages=REQUIRED,
        widget=forms.TextInput(attrs={"dir": "ltr", "autocomplete": "username", "autocapitalize": "none"}),
    )
    password = forms.CharField(
        label="گذرواژه", strip=False, error_messages=REQUIRED,
        widget=forms.PasswordInput(attrs={"dir": "ltr", "autocomplete": "current-password"}),
    )
    error_messages = {
        "invalid_login": "نام کاربری، شمارهٔ همراه یا گذرواژه درست نیست.",
        "inactive": "ورود به این حساب امکان‌پذیر نیست.",
    }


class GregorianBirthDate(forms.DateField):
    def to_python(self, value):
        if not value:
            return None
        value = value.strip().translate(DIGITS)
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
            raise ValidationError(self.error_messages["invalid"], code="invalid")
        try:
            result = date.fromisoformat(value)
        except ValueError as error:
            raise ValidationError(self.error_messages["invalid"], code="invalid") from error
        if result > timezone.localdate():
            raise ValidationError("تاریخ تولد نمی‌تواند در آینده باشد.")
        return result


class HealthForm(forms.ModelForm):
    birth_date = GregorianBirthDate(
        label="تاریخ تولد", required=False,
        help_text="میلادی، به ترتیب سال-ماه-روز. نمونه: 1995-08-24",
        error_messages={"invalid": "تاریخ میلادی معتبر با قالب سال-ماه-روز وارد کنید."},
        widget=forms.DateInput(format="%Y-%m-%d", attrs={"dir": "ltr", "placeholder": "1995-08-24"}),
    )

    class Meta:
        model = HealthRecord
        fields = ["birth_date", "blood_group", "emergency_contact", "allergies", "medical_history"]
        widgets = {
            "emergency_contact": forms.TextInput(attrs={"dir": "ltr", "inputmode": "tel"}),
            "allergies": forms.Textarea(attrs={"rows": 3}),
            "medical_history": forms.Textarea(attrs={"rows": 4}),
        }
        help_texts = {
            "emergency_contact": "شمارهٔ همراه یا ثابت با پیش‌شماره",
            "allergies": "اگر حساسیتی ندارید، می‌توانید «ندارم» وارد کنید.",
        }
        error_messages = {"blood_group": {"invalid_choice": "یک گروه خونی از فهرست انتخاب کنید."}}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["blood_group"].choices = [("", "وارد نشده"), *HealthRecord._meta.get_field("blood_group").choices]

    def clean_emergency_contact(self):
        value = re.sub(r"[\s()-]", "", self.cleaned_data["emergency_contact"].translate(DIGITS))
        if value and not re.fullmatch(r"\+?[0-9]{8,15}", value):
            raise ValidationError("شمارهٔ تماس باید ۸ تا ۱۵ رقم داشته باشد.")
        return value
