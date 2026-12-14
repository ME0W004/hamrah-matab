from getpass import getpass

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError, transaction
from django.db.models import Q

from clinic.models import HealthRecord, PatientProfile, Role, User

DEMO_PATIENTS = (
    ("demo_patient_one", "بیمار آزمایشی یک", "0000000205", "09000000001"),
    ("demo_patient_two", "بیمار آزمایشی دو", "0000000213", "09000000002"),
)


class Command(BaseCommand):
    help = "Create two marked synthetic patients. --reset replaces only these demo accounts."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Replace the two marked demo patients.")

    def handle(self, *args, **options):
        usernames = [data[0] for data in DEMO_PATIENTS]
        demo_accounts = User.objects.filter(username__in=usernames, is_demo=True, role=Role.PATIENT)
        if User.objects.filter(username__in=usernames).exclude(pk__in=demo_accounts).exists():
            raise CommandError("A demo username is already in use by another account.")
        if demo_accounts.exists() and not options["reset"]:
            raise CommandError("Demo accounts already exist. Use --reset to replace marked demo accounts.")
        password = getpass("Choose a shared, demo-only password: ")
        try:
            for username, full_name, _, _ in DEMO_PATIENTS:
                validate_password(password, User(username=username, first_name=full_name))
        except ValidationError as error:
            raise CommandError(" ".join(error.messages)) from error

        try:
            with transaction.atomic():
                if options["reset"]:
                    account_ids = list(demo_accounts.select_for_update().values_list("pk", flat=True))
                    HealthRecord.objects.filter(patient__user_id__in=account_ids).delete()
                    PatientProfile.objects.filter(user_id__in=account_ids).delete()
                    User.objects.filter(pk__in=account_ids).delete()
                for username, full_name, national_id, mobile in DEMO_PATIENTS:
                    if PatientProfile.objects.filter(Q(national_id=national_id) | Q(mobile=mobile)).exists():
                        raise CommandError("A demo identifier is already in use by another patient.")
                    user = User.objects.create_user(username, password=password, role=Role.PATIENT, is_demo=True)
                    PatientProfile.objects.create(user=user, full_name=full_name, national_id=national_id, mobile=mobile)
        except IntegrityError as error:
            raise CommandError("Could not create the demo accounts because an identifier is already in use.") from error

        for username, _, _, mobile in DEMO_PATIENTS:
            self.stdout.write(f"{username}  {mobile}")
