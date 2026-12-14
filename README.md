# همراه مطب

اسپرینت ۱ سامانهٔ یکپارچهٔ نوبت‌دهی آنلاین و مدیریت مطب. رابط بیمار شامل ثبت‌نام، ورود، پروندهٔ اولیهٔ سلامت و ویرایش مشخصات فردی است.

## راه‌اندازی با Docker Compose

اگر فایل `.env` وجود ندارد، در ریشهٔ پروژه `.env.example` را به `.env` کپی کنید. برای `DJANGO_SECRET_KEY` یک کلید تصادفی و برای `POSTGRES_PASSWORD` یک گذرواژهٔ محلی تعیین کنید. مقادیر `change-me-` نمونه‌اند. روی ویندوز از `Copy-Item .env.example .env` و در پوسته‌های POSIX از `cp .env.example .env` استفاده کنید.

```sh
docker compose build
docker compose up -d db
docker compose run --rm web python manage.py migrate
docker compose up -d web
docker compose run --rm web python manage.py check
docker compose run --rm web python manage.py makemigrations --check --dry-run
docker compose run --rm web python manage.py migrate --check
docker compose run --rm web python manage.py test clinic.tests
```

[ورود به همراه مطب](http://127.0.0.1:8761/login/)

برای توقف سرویس‌ها و نگهداری داده‌های محلی، `docker compose down` را اجرا کنید.

## راه‌اندازی مستقیم در ویندوز

پیش‌نیازها Python 3.13، PostgreSQL 16 یا جدیدتر، و `uv` هستند. یک پایگاه دادهٔ اختصاصی ایجاد کنید. اگر از سرویس موجود PostgreSQL استفاده می‌کنید، با کاربر مدیر آن به `psql -U postgres -d postgres -W` وارد شوید و فرمان‌های زیر را اجرا کنید. گذرواژه را در اعلان تعاملی وارد کنید.

```sql
CREATE ROLE clinic_sprint1 LOGIN CREATEDB;
\password clinic_sprint1
CREATE DATABASE clinic_sprint1 OWNER clinic_sprint1;
\q
```

`CREATEDB` برای ایجاد و پاک‌سازی پایگاه آزمون جداگانه توسط Django لازم است. اگر `psql` در PATH نیست، آن را از پوشهٔ `bin` نصب PostgreSQL اجرا کنید.

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
py -3.13 -c "import secrets; print(secrets.token_urlsafe(64))"
notepad .env
uv venv --python 3.13 .venv313
uv pip install --python .venv313/Scripts/python.exe -r requirements.txt
.venv313/Scripts/python.exe manage.py migrate
.venv313/Scripts/python.exe manage.py check
.venv313/Scripts/python.exe manage.py makemigrations --check --dry-run
.venv313/Scripts/python.exe manage.py migrate --check
.venv313/Scripts/python.exe manage.py runserver 127.0.0.1:8761 --noreload
```

هنگام راه‌اندازی اولیه، در فایل `.env` کلید تولیدشده، گذرواژهٔ پایگاه داده و در صورت نیاز میزبان و پورت واقعی PostgreSQL را وارد کنید. سپس [صفحهٔ ورود](http://127.0.0.1:8761/login/) را باز کنید. نشست با هر درخواست احرازشده تمدید می‌شود و به‌طور پیش‌فرض پس از ۹۰۰ ثانیه بی‌فعالیتی منقضی می‌شود. `SESSION_IDLE_SECONDS` را در `.env` تغییر دهید و سرور را دوباره راه‌اندازی کنید تا زمان دیگری را در نمایش امتحان کنید.

## آزمون‌ها

فرمان اول آزمون‌های Django را اجرا می‌کند. مجموعهٔ کامل، مرورگر Chromium و یک سرور زندهٔ Django را هم اجرا می‌کند. هر دو فرمان پایگاه PostgreSQL جداگانه با پیشوند `test_` می‌سازند و پس از اجرا آن را حذف می‌کنند.

```powershell
.venv313/Scripts/python.exe manage.py test clinic.tests --verbosity 2
uv pip install --python .venv313/Scripts/python.exe -r requirements-browser.txt
.venv313/Scripts/python.exe -m playwright install chromium
.venv313/Scripts/python.exe manage.py test clinic.tests clinic.browser_tests --verbosity 2
```

تصاویر آزمون مرورگر در پوشهٔ محلی `test-artifacts/` ذخیره می‌شوند.

## نمایش با دادهٔ ساختگی

در خط فرمان، گذرواژه‌ای ویژهٔ نمایش انتخاب کنید. فرمان آن را به‌شکل تعاملی دریافت می‌کند. برای اجرای Docker، به ابتدای فرمان `docker compose exec web` اضافه کنید و به جای مسیر `.venv313/Scripts/python.exe` از `python` استفاده کنید.

```powershell
.venv313/Scripts/python.exe manage.py demo_patients
```

| حساب آزمایشی | شمارهٔ همراه |
| --- | --- |
| `demo_patient_one` | `09000000001` |
| `demo_patient_two` | `09000000002` |

1. در «ثبت‌نام بیمار» با دادهٔ ساختگی تازه حسابی بسازید. برای نمونه نام کاربری `demo_reg`، کد ملی `0000000124` و همراه `09000000003` را وارد کنید. از صفحهٔ موفقیت به ورود بروید.
2. یک‌بار با نام کاربری وارد شوید، «خروج» را بزنید و این بار با شمارهٔ همراه وارد شوید.
3. «پروندهٔ سلامت» و سپس «تشکیل پرونده» را باز کنید. تاریخ را **میلادی** با قالب `YYYY-MM-DD` مانند `2000-02-29` وارد کنید. «نامشخص» انتخاب صریح گروه خونی است و «وارد نشده» مقدار خالی است. پرونده را ذخیره، باز و ویرایش کنید.
4. از «ویرایش مشخصات» نام و همراه را تغییر دهید و با همراه تازه وارد شوید. پروندهٔ قبلی را باز کنید. حساب دوم را در پنجرهٔ خصوصی برای نمایش جدایی اطلاعات استفاده کنید.

برای شروع دوباره، بهتر است گام‌های ۲ تا ۴ را روی دو حساب نشانه‌گذاری‌شده اجرا کنید. فرمان زیر فقط همان دو حساب نشانه‌گذاری‌شده و پرونده‌های نمایشی آن‌ها را بازسازی می‌کند. ثبت‌نام عادی نشانهٔ نمایشی ندارد. برای تکرار گام ثبت‌نام، از شناسه‌های ساختگی تازه استفاده کنید.

```powershell
.venv313/Scripts/python.exe manage.py demo_patients --reset
```

[گزارش تحویل و نتیجهٔ آزمون‌های اسپرینت](SPRINT1.md)
