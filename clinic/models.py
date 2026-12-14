from django.contrib.auth.models import AbstractUser, UserManager
from django.db import models

from .validators import USERNAME_PATTERN, validate_username


class Role(models.TextChoices):
    PATIENT = "patient", "بیمار"
    DOCTOR = "doctor", "پزشک"
    STAFF = "staff", "منشی مطب"
    ADMINISTRATOR = "administrator", "مدیر سامانه"


class AccountManager(UserManager):
    def create_superuser(self, username, email=None, password=None, **extra_fields):
        extra_fields["role"] = Role.ADMINISTRATOR
        return super().create_superuser(username, email, password, **extra_fields)


class User(AbstractUser):
    username = models.CharField("نام کاربری", max_length=30, unique=True, validators=[validate_username])
    role = models.CharField(max_length=16, choices=Role.choices, default=Role.PATIENT)
    is_demo = models.BooleanField(default=False, editable=False)
    objects = AccountManager()

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(username__regex=USERNAME_PATTERN), name="clinic_username_format"),
            models.CheckConstraint(condition=models.Q(role__in=Role.values), name="clinic_account_role"),
        ]


class PatientProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.PROTECT, related_name="patient_profile")
    full_name = models.CharField("نام و نام خانوادگی", max_length=120)
    national_id = models.CharField("کد ملی", max_length=10)
    mobile = models.CharField("شمارهٔ همراه", max_length=11)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["national_id"], name="clinic_unique_national_id"),
            models.UniqueConstraint(fields=["mobile"], name="clinic_unique_mobile"),
            models.CheckConstraint(condition=models.Q(national_id__regex=r"^[0-9]{10}$"), name="clinic_national_id_format"),
            models.CheckConstraint(condition=models.Q(mobile__regex=r"^09[0-9]{9}$"), name="clinic_mobile_format"),
        ]


class BloodGroup(models.TextChoices):
    UNKNOWN = "unknown", "نامشخص"
    A_POSITIVE = "A+", "A+"
    A_NEGATIVE = "A-", "A-"
    B_POSITIVE = "B+", "B+"
    B_NEGATIVE = "B-", "B-"
    AB_POSITIVE = "AB+", "AB+"
    AB_NEGATIVE = "AB-", "AB-"
    O_POSITIVE = "O+", "O+"
    O_NEGATIVE = "O-", "O-"


class HealthRecord(models.Model):
    patient = models.OneToOneField(PatientProfile, on_delete=models.PROTECT, related_name="health_record")
    birth_date = models.DateField("تاریخ تولد", blank=True, null=True)
    blood_group = models.CharField("گروه خونی", max_length=7, choices=BloodGroup.choices, blank=True)
    emergency_contact = models.CharField("شمارهٔ تماس اضطراری", max_length=16, blank=True)
    allergies = models.TextField("حساسیت‌ها", max_length=2000, blank=True)
    medical_history = models.TextField("سوابق بیماری", max_length=4000, blank=True)
