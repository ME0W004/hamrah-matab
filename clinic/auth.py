import re

from django.contrib.auth.backends import ModelBackend
from django.core.exceptions import ValidationError

from .models import User
from .validators import USERNAME_PATTERN, normalize_mobile


class UsernameOrMobileBackend(ModelBackend):
    def authenticate(self, request, username=None, password=None, **kwargs):
        if username is None or password is None:
            return None

        identifier = username.strip().lower()
        try:
            if re.fullmatch(USERNAME_PATTERN, identifier):
                account = User.objects.get(username=identifier)
            else:
                account = User.objects.get(patient_profile__mobile=normalize_mobile(identifier))
        except (User.DoesNotExist, ValidationError):
            # Match Django's password hashing cost for unknown accounts.
            User().set_password(password)
            return None

        if account.check_password(password) and self.user_can_authenticate(account):
            return account
        return None
