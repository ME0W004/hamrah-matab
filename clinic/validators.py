import re

from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator

DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
USERNAME_PATTERN = r"^[a-z][a-z0-9_]{2,29}$"
USERNAME_HELP = "۳ تا ۳۰ نویسهٔ لاتین. با حرف آغاز شود. عدد و زیرخط مجاز است."
validate_username = RegexValidator(USERNAME_PATTERN, USERNAME_HELP)


def normalize_national_id(value):
    value = value.strip().translate(DIGITS)
    if not re.fullmatch(r"[0-9]{10}", value) or len(set(value)) == 1:
        raise ValidationError("کد ملی باید ۱۰ رقم معتبر باشد.")
    remainder = sum(int(digit) * weight for digit, weight in zip(value[:9], range(10, 1, -1))) % 11
    expected = remainder if remainder < 2 else 11 - remainder
    if int(value[-1]) != expected:
        raise ValidationError("رقم کنترل کد ملی درست نیست. کد ملی را بررسی کنید.")
    return value


def normalize_mobile(value):
    value = re.sub(r"[\s()-]", "", value.translate(DIGITS))
    for prefix in ("+98", "0098", "98"):
        if value.startswith(prefix):
            value = "0" + value[len(prefix):]
            break
    if re.fullmatch(r"9[0-9]{9}", value):
        value = "0" + value
    if not re.fullmatch(r"09[0-9]{9}", value):
        raise ValidationError("شمارهٔ همراه ایران را وارد کنید. نمونه: ۰۹۱۲۳۴۵۶۷۸۹")
    return value
