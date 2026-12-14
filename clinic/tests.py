from datetime import date, timedelta
from io import StringIO
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import SESSION_KEY
from django.contrib.sessions.models import Session
from django.core.management import CommandError, call_command
from django.db import IntegrityError, connection, transaction
from django.db.models import ProtectedError
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from .forms import HealthForm
from .models import HealthRecord, PatientProfile, Role, User

PASSWORD = "Synthetic-only!clinic-7946"
PATIENT = {
    "username": "sample_one",
    "full_name": "بیمار نمونهٔ اول",
    "national_id": "۰۰۰۰۰۰۰۱۰۸",
    "mobile": "+۹۸۹۰۰۰۰۰۰۱۰۱",
    "password": PASSWORD,
    "password_confirmation": PASSWORD,
}
SECOND = {
    **PATIENT, "username": "sample_two", "full_name": "بیمار نمونهٔ دوم",
    "national_id": "٠٠٠٠٠٠٠١١٦", "mobile": "09000000102",
}
HEALTH = {
    "birth_date": "۲۰۰۰-۰۲-۲۹",
    "blood_group": "unknown",
    "emergency_contact": "۰۲۱۰۰۰۰۰۰۰۰",
    "allergies": "ندارم",
    "medical_history": "سابقهٔ کاملاً ساختگی",
}


class SprintOneTests(TestCase):
    def register(self, data=PATIENT, client=None):
        return (client or self.client).post(reverse("register"), data, follow=True)

    def sign_in(self, identifier, password=PASSWORD, client=None):
        return (client or self.client).post(reverse("login"), {"username": identifier, "password": password})

    def registered_profile(self, data=PATIENT):
        self.assertContains(self.register(data), "ثبت‌نام انجام شد")
        return PatientProfile.objects.get(user__username=data["username"])

    def test_registration_normalizes_and_hashes_and_ignores_privilege_fields(self):
        self.assertEqual(connection.vendor, "postgresql")
        response = self.register({**PATIENT, "role": Role.ADMINISTRATOR, "is_staff": "true", "is_demo": "true"})
        self.assertContains(response, "ثبت‌نام انجام شد")
        self.assertNotIn(SESSION_KEY, self.client.session)
        user = User.objects.get()
        profile = PatientProfile.objects.get()
        self.assertEqual(profile.user_id, user.pk)
        self.assertEqual((profile.national_id, profile.mobile), ("0000000108", "09000000101"))
        self.assertEqual(user.role, Role.PATIENT)
        self.assertFalse(user.is_staff or user.is_superuser or user.is_demo)
        self.assertNotEqual(user.password, PASSWORD)
        self.assertTrue(user.check_password(PASSWORD))
        self.assertFalse(HealthRecord.objects.exists())

    def test_invalid_registration_retains_safe_inputs_only(self):
        for invalid_id in ("0000000109", "۱۱۱۱۱۱۱۱۱۱", "۰۱۲۳", "01234x6789"):
            with self.subTest(invalid_id=invalid_id):
                result = self.register({**PATIENT, "national_id": invalid_id, "password_confirmation": "wrong"})
                self.assertIn("national_id", result.context["form"].errors)
                self.assertIn("password_confirmation", result.context["form"].errors)
                self.assertContains(result, PATIENT["full_name"])
                self.assertNotContains(result, PASSWORD)
        self.assertFalse(User.objects.exists())
        self.assertFalse(PatientProfile.objects.exists())

    def test_normalized_uniqueness_and_reserved_mobile_namespace(self):
        self.registered_profile()
        attempts = [
            ("mobile", {**SECOND, "mobile": "۰۰۹۸ (۹۰۰) ۰۰۰ ۰۱۰۱"}),
            ("national_id", {**SECOND, "national_id": "٠٠٠٠٠٠٠١٠٨"}),
            ("username", {**SECOND, "username": "SAMPLE_ONE"}),
            ("username", {**SECOND, "username": "09000000199"}),
        ]
        for field, data in attempts:
            with self.subTest(field=field):
                self.assertIn(field, self.register(data).context["form"].errors)
        self.assertEqual(User.objects.count(), 1)
        self.assertEqual(PatientProfile.objects.count(), 1)

    def test_database_duplicate_registration_rolls_back_inserted_user(self):
        first = self.registered_profile()
        for field in ("mobile", "national_id"):
            with self.subTest(field=field), patch("clinic.forms.PatientInfoForm.unique_value", side_effect=lambda _, value: value):
                result = self.register({**SECOND, field: getattr(first, field)})
                self.assertIn("قبلاً ثبت", result.context["form"].errors[field][0])
        with patch("clinic.forms.RegistrationForm.clean_username", return_value=PATIENT["username"]):
            result = self.register(SECOND)
        self.assertIn("قبلاً ثبت", result.context["form"].errors["username"][0])
        self.assertEqual((User.objects.count(), PatientProfile.objects.count()), (1, 1))

    def test_postgres_rejects_noncanonical_mobile_and_multiple_health_records(self):
        profile = self.registered_profile()
        with self.assertRaises(IntegrityError), transaction.atomic():
            PatientProfile.objects.filter(pk=profile.pk).update(mobile="01900000101")
        HealthRecord.objects.create(patient=profile)
        with self.assertRaises(IntegrityError), transaction.atomic():
            HealthRecord.objects.create(patient=profile)
        with self.assertRaises(ProtectedError):
            profile.delete()
        with self.assertRaises(ProtectedError):
            profile.user.delete()

    def test_login_logout_idle_and_private_pages(self):
        account = self.registered_profile().user
        private_routes = ("home", "health", "edit_health", "personal_info")
        for name in private_routes:
            self.assertRedirects(self.client.get(reverse(name)), f"/login/?next={reverse(name)}")
        self.assertContains(self.sign_in("sample_one", "incorrect"), "گذرواژه درست نیست")
        self.assertNotIn(SESSION_KEY, self.client.session)
        self.assertRedirects(self.sign_in("SAMPLE_ONE"), reverse("home"))
        self.assertEqual(int(self.client.session[SESSION_KEY]), account.pk)
        old_session = self.client.session.session_key
        self.assertEqual(self.client.get(reverse("logout")).status_code, 405)
        self.assertRedirects(self.client.post(reverse("logout")), reverse("login"))
        self.assertFalse(Session.objects.filter(session_key=old_session).exists())
        self.client.cookies[settings.SESSION_COOKIE_NAME] = old_session
        self.assertRedirects(self.client.get("/"), "/login/?next=/")

        mobile_client = Client()
        self.assertRedirects(self.sign_in("٠٠٩٨٩٠٠٠٠٠٠١٠١", client=mobile_client), "/")
        session_key = mobile_client.session.session_key
        Session.objects.filter(session_key=session_key).update(expire_date=timezone.now() + timedelta(seconds=5))
        self.assertEqual(mobile_client.get(reverse("health")).status_code, 200)
        refreshed = Session.objects.get(session_key=session_key)
        self.assertGreater(refreshed.expire_date, timezone.now() + timedelta(seconds=5))
        Session.objects.filter(session_key=session_key).update(expire_date=timezone.now() - timedelta(seconds=1))
        self.assertRedirects(mobile_client.get(reverse("health")), "/login/?next=/patient/health/")

    def test_health_create_edit_and_persist(self):
        profile = self.registered_profile()
        self.client.force_login(profile.user)
        self.assertContains(self.client.get(reverse("health")), "هنوز پروندهٔ اولیه")
        response = self.client.post(reverse("edit_health"), HEALTH, follow=True)
        self.assertContains(response, "پروندهٔ سلامت ذخیره شد")
        self.assertContains(response, "2000-02-29")
        self.assertContains(response, "نامشخص")
        record = HealthRecord.objects.get(patient=profile)
        self.assertEqual(record.birth_date, date(2000, 2, 29))
        self.assertEqual(record.emergency_contact, "02100000000")
        self.assertContains(self.client.get(reverse("edit_health")), 'value="2000-02-29"')
        self.client.post(reverse("edit_health"), {**HEALTH, "allergies": "حساسیت آزمایشی", "blood_group": ""})
        record.refresh_from_db()
        self.assertEqual(record.allergies, "حساسیت آزمایشی")
        self.assertEqual(record.blood_group, "")
        self.assertEqual(HealthRecord.objects.count(), 1)
        self.client.logout()
        self.sign_in(PATIENT["username"])
        self.assertContains(self.client.get(reverse("health")), "حساسیت آزمایشی")

    def test_optional_health_fields_and_invalid_values(self):
        blank = HealthForm({})
        self.assertTrue(blank.is_valid())
        self.assertIsNone(blank.cleaned_data["birth_date"])
        self.assertEqual(blank.cleaned_data["blood_group"], "")
        for value in ("2001-02-29", "۲۰۰۰-۱۳-۰۱", "01/02/2000", "9999-12-31"):
            with self.subTest(value=value):
                self.assertIn("birth_date", HealthForm({**HEALTH, "birth_date": value}).errors)
        self.assertIn("blood_group", HealthForm({**HEALTH, "blood_group": "other"}).errors)
        self.assertIn("emergency_contact", HealthForm({**HEALTH, "emergency_contact": "۱۲۳"}).errors)

    def test_contact_and_national_id_changes_preserve_identity_and_health(self):
        profile = self.registered_profile()
        self.client.force_login(profile.user)
        self.client.post(reverse("edit_health"), HEALTH)
        record = HealthRecord.objects.get(patient=profile)
        result = self.client.post(reverse("personal_info"), {
            "full_name": "نام اصلاح‌شده", "national_id": "۰۰۰۰۰۰۰۱۲۴", "mobile": "+98 900 000 0199",
            "username": "changed", "allergies": "overwrite attempt",
        }, follow=True)
        self.assertContains(result, "مشخصات فردی و تماس ذخیره شد")
        profile.refresh_from_db()
        record.refresh_from_db()
        self.assertEqual(profile.user.username, PATIENT["username"])
        self.assertEqual((profile.full_name, profile.national_id, profile.mobile), ("نام اصلاح‌شده", "0000000124", "09000000199"))
        self.assertEqual((record.patient_id, record.allergies), (profile.pk, HEALTH["allergies"]))
        self.client.logout()
        self.assertContains(self.sign_in("09000000101"), "گذرواژه درست نیست")
        self.assertRedirects(self.sign_in("09000000199"), "/")
        self.assertContains(self.client.get(reverse("health")), "0000000124")
        self.client.logout()
        self.assertRedirects(self.sign_in(PATIENT["username"]), "/")
        self.assertEqual(int(self.client.session[SESSION_KEY]), profile.user_id)

    def test_unique_personal_updates_and_write_time_conflicts(self):
        profile = self.registered_profile()
        other = self.registered_profile(SECOND)
        self.client.force_login(profile.user)
        payload = {"full_name": "نامی که نباید ذخیره شود", "national_id": profile.national_id, "mobile": "+98 900 000 0102"}
        response = self.client.post(reverse("personal_info"), payload)
        self.assertIn("mobile", response.context["form"].errors)
        with patch("clinic.forms.PatientInfoForm.unique_value", side_effect=lambda _, value: value):
            response = self.client.post(reverse("personal_info"), {**payload, "mobile": profile.mobile, "national_id": other.national_id})
        self.assertIn("national_id", response.context["form"].errors)
        profile.refresh_from_db()
        self.assertEqual(profile.full_name, PATIENT["full_name"])
        self.assertEqual(profile.mobile, "09000000101")

    def test_owner_isolation_uses_the_session_for_reads_and_writes(self):
        first = self.registered_profile()
        second = self.registered_profile(SECOND)
        first_client, second_client = Client(), Client()
        first_client.force_login(first.user)
        second_client.force_login(second.user)
        first_client.post(reverse("edit_health"), HEALTH)
        self.assertNotContains(second_client.get(reverse("health") + f"?patient={first.pk}"), HEALTH["medical_history"])
        self.assertNotContains(second_client.get(reverse("personal_info") + f"?user={first.user_id}"), first.national_id)
        second_client.post(reverse("edit_health"), {**HEALTH, "patient": first.pk, "allergies": "پروندهٔ دوم"})
        second_client.post(reverse("personal_info"), {
            "user": first.user_id, "full_name": "بیمار دوم اصلاح شد",
            "national_id": second.national_id, "mobile": second.mobile,
        })
        first.refresh_from_db()
        second.refresh_from_db()
        self.assertEqual(first.full_name, PATIENT["full_name"])
        self.assertEqual(second.full_name, "بیمار دوم اصلاح شد")
        self.assertEqual(HealthRecord.objects.get(patient=first).allergies, HEALTH["allergies"])
        self.assertEqual(HealthRecord.objects.get(patient=second).allergies, "پروندهٔ دوم")
        self.assertNotContains(first_client.get(reverse("health")), "پروندهٔ دوم")
        self.assertEqual(first_client.get(f"/patient/health/{second.pk}/").status_code, 404)

    def test_role_gates_and_csrf(self):
        client = Client(enforce_csrf_checks=True)
        for route in ("register", "login", "logout", "edit_health", "personal_info"):
            self.assertEqual(client.post(reverse(route)).status_code, 403)
        for role in (Role.DOCTOR, Role.STAFF, Role.ADMINISTRATOR):
            with self.subTest(role=role):
                account = User.objects.create_user(f"role_{role}", password=PASSWORD, role=role)
                # Even an erroneously provisioned profile cannot grant patient access.
                profile, _ = PatientProfile.objects.get_or_create(user=account, defaults={
                    "full_name": "حساب آزمایشی", "national_id": "0000000108", "mobile": "09000000101",
                })
                self.client.force_login(account)
                for route in ("home", "health", "edit_health", "personal_info"):
                    self.assertEqual(self.client.get(reverse(route)).status_code, 403)
                profile.delete()

    def test_demo_reset_replaces_only_marked_patients(self):
        real = self.registered_profile()
        with patch("clinic.management.commands.demo_patients.getpass", return_value=PASSWORD):
            call_command("demo_patients", stdout=StringIO())
            marked = set(User.objects.filter(is_demo=True).values_list("pk", flat=True))
            self.assertEqual(len(marked), 2)
            HealthRecord.objects.create(patient=PatientProfile.objects.get(user__username="demo_patient_one"))
            with self.assertRaises(CommandError):
                call_command("demo_patients", stdout=StringIO())
            call_command("demo_patients", reset=True, stdout=StringIO())
        self.assertFalse(User.objects.filter(pk__in=marked).exists())
        self.assertTrue(PatientProfile.objects.filter(pk=real.pk, user=real.user).exists())
        self.assertEqual(User.objects.filter(is_demo=True).count(), 2)
        self.assertFalse(HealthRecord.objects.exists())
