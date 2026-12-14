# Sprint 1 handoff

The two-week Sprint 1 delivers all 18 points in T03’s final backlog. The Persian patient workspace is implemented and technically verified. Product-owner acceptance is pending.

## Story mapping

| Story | Implemented routes | Relevant files and verification |
| --- | --- | --- |
| PB01 · ورود و احراز هویت امن · 5 · FR01 | `/login/`, `/`, POST `/logout/` | [Authentication](clinic/auth.py), [session expiry](clinic/middleware.py), [login template](clinic/templates/clinic/login.html). Verified username and mobile sign-in, failed credentials, logout invalidation, private-page redirects, and real browser inactivity expiry. |
| PB02 · ثبت‌نام بیمار جدید · 5 · FR01 | `/register/`, `/register/complete/` | [Registration form](clinic/forms.py), [transaction](clinic/views.py), [account and profile constraints](clinic/models.py). Verified patient-only creation, normalized duplicates, national ID checksum, password hashing, safe input retention, and transaction rollback on database uniqueness errors. |
| PB03 · تشکیل و ویرایش پروندهٔ اولیهٔ سلامت · 5 · FR02 | `/patient/health/`, `/patient/health/edit/` | [Health form](clinic/forms.py), [record model](clinic/models.py), [read view template](clinic/templates/clinic/health.html). Verified one record per patient, Gregorian date round trip, invalid dates, unknown versus blank blood group, and persistence after edits and re-login. |
| PB04 · ویرایش مشخصات فردی و تماس · 3 · supports FR02 | `/patient/profile/` | [Personal information view](clinic/views.py), [normalization](clinic/validators.py), [profile template](clinic/templates/clinic/profile.html). Verified name, mobile, and national ID updates, duplicate rejection, stable account and record IDs, and sign-in using the replacement mobile number and stable username. |

## Acceptance scenario checks

| Scenario | Evidence |
| --- | --- |
| A · Registration | Chromium and Django verified valid registration, account and profile counts, invalid national ID, normalized duplicate mobile, and zero partial accounts. Django exercised write-time PostgreSQL uniqueness failures. |
| B · Authentication | Chromium verified incorrect credentials, username and mobile sign-in in separate contexts, logout, and expiry with the idle setting at 5 seconds. Django verified server-side expiry and deletion of the logged-out session. The default is 900 seconds. |
| C · Health record | Chromium created, reopened, edited, and reloaded a record. Database checks confirmed its original ID and one row for that patient. |
| D · Profile changes | Chromium verified the saved profile, rejection of the old mobile, sign-in with the new mobile and stable username, and the original health record. |
| E · Owner isolation | Chromium used two independent contexts. Django tried another patient’s IDs in both read and write requests and verified ownership from the session, role gates, and CSRF rejection. |
| F · Validation and stable identity | Chromium and Django checked national ID correction, leading zeros, Persian and Arabic digits, invalid dates, mobile uniqueness on update, and password hashing. PostgreSQL rejects duplicate health records. |
| G · Clean startup and complete suite | A fresh source copy and empty PostgreSQL database were used for dependency installation, migrations, system checks, and startup. The Persian login and local font both returned HTTP 200. |

[Django tests](clinic/tests.py) · [Chromium tests](clinic/browser_tests.py) · [Migrations](clinic/migrations/) · [Local setup and demo](README.md)

## Commands and outcomes

Windows, Python 3.13.3, Django 5.2.20, PostgreSQL 16.14, and psycopg 3.3.9. Browser checks used Chromium through Playwright against a live Django server with a separate PostgreSQL test database.

| Command | Outcome |
| --- | --- |
| `uv venv --python 3.13 .venv313` | Fresh Python 3.13.3 environment created. |
| `uv pip install --offline --python .venv313/Scripts/python.exe -r requirements.txt` | All seven resolved packages installed from the local cache in the clean copy. |
| `.venv313/Scripts/python.exe manage.py migrate` | All migrations applied from scratch, including both clinic migrations. |
| `.venv313/Scripts/python.exe manage.py check` | No issues. |
| `.venv313/Scripts/python.exe manage.py makemigrations --check --dry-run` | No changes detected. |
| `.venv313/Scripts/python.exe manage.py migrate --check` | Exit 0. |
| `.venv313/Scripts/python.exe manage.py runserver 127.0.0.1:8762 --noreload` | HTTP 200 for `/login/` and the local Vazirmatn font in the clean copy. The demo server uses port 8761. |
| `.venv313/Scripts/python.exe -m playwright install chromium` | Exit 0. |
| `.venv313/Scripts/python.exe manage.py test clinic.tests clinic.browser_tests --verbosity 2` | 15 passed, including 2 live-browser tests. The test database was removed by Django. |

Chromium tested 1440 × 900 and 390 × 844 layouts, accessible labels, keyboard focus and tab order on sign-in, field error states, the local font, and a long unbroken Persian string. Screenshots are generated in the ignored `test-artifacts/` folder.

## Local status and limits

- The initial Git working tree is uncommitted. There is no tested commit SHA. `.env`, the virtual environments, and browser artifacts are ignored.
- The native Windows setup was exercised. Docker Compose configuration is included. Docker was unavailable on the verification host, so that startup path is unverified.
- This demonstration uses HTTP on loopback. HTTPS termination belongs to deployment. All four roles are represented in the account model, with the patient workspace limited to patient accounts.
- T03 and T04 were left untouched. All verification used synthetic data.
