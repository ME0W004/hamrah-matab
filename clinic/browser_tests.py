import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import sleep

from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.db import connections
from django.test import override_settings
from playwright.sync_api import expect, sync_playwright

from .models import HealthRecord, PatientProfile, User
from .tests import HEALTH, PASSWORD, PATIENT, SECOND

DESKTOP = {"width": 1440, "height": 900}
MOBILE = {"width": 390, "height": 844}


class PatientBrowserTests(StaticLiveServerTestCase):
    def setUp(self):
        playwright = sync_playwright().start()
        self.addCleanup(playwright.stop)
        self.browser = playwright.chromium.launch()
        self.addCleanup(self.browser.close)
        self.database_worker = ThreadPoolExecutor(max_workers=1)
        self.addCleanup(self.database_worker.shutdown)

    def read_database(self, query):
        # Playwright's sync API runs an event loop in the test thread.
        # Read committed live-server data via a separate Django connection.
        def run():
            try:
                return query()
            finally:
                connections.close_all()

        return self.database_worker.submit(run).result()

    def assert_account_counts(self, expected):
        counts = self.read_database(lambda: (User.objects.count(), PatientProfile.objects.count()))
        self.assertEqual(counts, (expected, expected))

    def new_page(self, viewport, mobile=False):
        context = self.browser.new_context(viewport=viewport, is_mobile=mobile, has_touch=mobile)
        self.addCleanup(context.close)
        page = context.new_page()
        page.set_default_timeout(5000)
        return page

    def fill_fields(self, page, values):
        for field, value in values.items():
            page.locator(f"#id_{field}").fill(value)

    def register(self, page, data):
        page.goto(self.live_server_url + "/register/")
        self.fill_fields(page, data)
        page.get_by_role("button", name="ساخت حساب").click()

    def submit_login(self, page, identifier, password=PASSWORD):
        page.get_by_label("نام کاربری یا شمارهٔ همراه").fill(identifier)
        page.get_by_label("گذرواژه").fill(password)
        page.get_by_role("button", name="ورود", exact=True).click()

    def sign_out(self, page):
        page.get_by_role("button", name="خروج", exact=True).click()
        expect(page).to_have_url(self.live_server_url + "/login/")

    def assert_layout(self, page):
        expect(page.locator("html")).to_have_attribute("lang", "fa")
        expect(page.locator("html")).to_have_attribute("dir", "rtl")
        original_size = page.viewport_size
        for size in (DESKTOP, MOBILE):
            page.set_viewport_size(size)
            self.assertTrue(page.evaluate("""async () => {
                await document.fonts.ready;
                const root = document.documentElement;
                return root.scrollWidth === root.clientWidth
                    && [...document.fonts].some(font => font.family === 'Vazirmatn' && font.status === 'loaded')
                    && [...document.querySelectorAll('input:not([type=hidden]), textarea, select')]
                        .every(field => field.labels.length && field.labels[0].textContent.trim());
            }"""))
        page.set_viewport_size(original_size)

    def test_patient_journey_in_desktop_and_mobile_contexts(self):
        desktop = self.new_page(DESKTOP)
        mobile = self.new_page(MOBILE, mobile=True)
        page_errors = []
        for page in (desktop, mobile):
            page.on("pageerror", lambda error: page_errors.append(str(error)))
        artifacts = Path("test-artifacts")
        artifacts.mkdir(exist_ok=True)

        desktop.goto(self.live_server_url + "/patient/health/")
        expect(desktop).to_have_url(re.compile(r"/login/\?next=/patient/health/$"))
        self.assert_layout(desktop)
        for target in (
            desktop.get_by_role("link", name="رفتن به محتوای اصلی"),
            desktop.get_by_role("link", name=re.compile("همراه مطب")),
            desktop.get_by_label("نام کاربری یا شمارهٔ همراه"),
            desktop.get_by_label("گذرواژه"),
            desktop.get_by_role("button", name="ورود", exact=True),
            desktop.get_by_role("link", name="ثبت‌نام بیمار"),
        ):
            desktop.keyboard.press("Tab")
            expect(target).to_be_focused()
            self.assertEqual(target.evaluate("el => getComputedStyle(el).outlineStyle"), "solid")
        desktop.screenshot(path=artifacts / "desktop-login.png", full_page=True)
        desktop.keyboard.press("Enter")
        expect(desktop).to_have_url(self.live_server_url + "/register/")
        self.assert_layout(desktop)

        self.register(desktop, {**PATIENT, "national_id": "۰۰۰۰۰۰۰۱۰۹"})
        expect(desktop.get_by_text("رقم کنترل کد ملی درست نیست", exact=False)).to_be_visible()
        expect(desktop.get_by_label("نام و نام خانوادگی")).to_have_value(PATIENT["full_name"])
        expect(desktop.locator("#id_password")).to_have_value("")
        expect(desktop.locator("#id_password_confirmation")).to_have_value("")
        self.assert_account_counts(0)
        self.assert_layout(desktop)

        self.register(desktop, PATIENT)
        expect(desktop.get_by_role("heading", name="ثبت‌نام انجام شد")).to_be_visible()
        first = self.read_database(lambda: PatientProfile.objects.select_related("user").get(user__username=PATIENT["username"]))
        self.assert_account_counts(1)
        self.assertTrue(first.user.check_password(PASSWORD))
        self.assertEqual(first.national_id, "0000000108")
        self.assertFalse(self.read_database(HealthRecord.objects.exists))

        self.register(mobile, {**SECOND, "mobile": "۰۰۹۸ (۹۰۰) ۰۰۰ ۰۱۰۱"})
        expect(mobile.get_by_text("این شمارهٔ همراه قبلاً ثبت شده است.")).to_be_visible()
        self.assert_layout(mobile)
        self.assert_account_counts(1)
        self.register(mobile, SECOND)
        expect(mobile.get_by_role("heading", name="ثبت‌نام انجام شد")).to_be_visible()
        second = self.read_database(lambda: PatientProfile.objects.get(user__username=SECOND["username"]))
        self.assert_account_counts(2)
        self.assertEqual(second.national_id, "0000000116")

        desktop.get_by_role("link", name="ورود به حساب").click()
        self.submit_login(desktop, PATIENT["username"], "bad-password")
        expect(desktop.get_by_role("alert")).to_contain_text("گذرواژه درست نیست")
        expect(desktop.locator("#id_password")).to_have_value("")
        desktop.goto(self.live_server_url + "/patient/profile/")
        expect(desktop).to_have_url(re.compile(r"/login/\?next=/patient/profile/$"))
        desktop.goto(self.live_server_url + "/login/")
        self.submit_login(desktop, PATIENT["username"])
        expect(desktop.get_by_role("heading", name=re.compile(PATIENT["full_name"]))).to_be_visible()
        self.assert_layout(desktop)
        desktop.screenshot(path=artifacts / "desktop-home.png", full_page=True)

        mobile.get_by_role("link", name="ورود به حساب").click()
        self.submit_login(mobile, "٠٩٠٠٠٠٠٠١٠٢")
        expect(mobile.get_by_role("heading", name=re.compile(SECOND["full_name"]))).to_be_visible()
        self.assert_layout(mobile)

        desktop.get_by_role("link", name="پروندهٔ سلامت", exact=True).click()
        expect(desktop.get_by_text("هنوز پروندهٔ اولیه", exact=False)).to_be_visible()
        desktop.get_by_role("link", name="تشکیل پرونده").click()
        health_details = {key: value for key, value in HEALTH.items() if key != "blood_group"}
        self.fill_fields(desktop, {**health_details, "birth_date": "۲۰۰۱-۰۲-۲۹"})
        desktop.get_by_label("گروه خونی").select_option("unknown")
        desktop.get_by_role("button", name="ذخیرهٔ پرونده").click()
        expect(desktop.get_by_text("تاریخ میلادی معتبر", exact=False)).to_be_visible()
        self.assertFalse(self.read_database(HealthRecord.objects.exists))
        self.assert_layout(desktop)
        desktop.get_by_label("تاریخ تولد").fill(HEALTH["birth_date"])
        desktop.get_by_role("button", name="ذخیرهٔ پرونده").click()
        expect(desktop.get_by_role("status")).to_contain_text("پروندهٔ سلامت ذخیره شد")
        expect(desktop.get_by_text("2000-02-29", exact=True)).to_be_visible()
        expect(desktop.get_by_text("نامشخص", exact=True)).to_be_visible()
        expect(desktop.get_by_text("02100000000", exact=True)).to_be_visible()
        record = self.read_database(lambda: HealthRecord.objects.get(patient=first))
        desktop.get_by_role("link", name="بازگشت به خانه").click()
        desktop.get_by_role("link", name="پروندهٔ سلامت", exact=True).click()
        expect(desktop.get_by_text(HEALTH["medical_history"])).to_be_visible()
        desktop.get_by_role("link", name="ویرایش پرونده").click()
        expect(desktop.get_by_label("تاریخ تولد")).to_have_value("2000-02-29")
        long_value = "شرح‌طولانی‌آزمایشی‌بدون‌فاصله" * 25
        desktop.get_by_label("حساسیت‌ها").fill(long_value)
        desktop.get_by_role("button", name="ذخیرهٔ پرونده").click()
        desktop.reload()
        expect(desktop.get_by_text(long_value)).to_be_visible()
        self.assert_layout(desktop)
        desktop.set_viewport_size(MOBILE)
        desktop.screenshot(path=artifacts / "mobile-health.png", full_page=True)
        desktop.set_viewport_size(DESKTOP)
        self.assertEqual(self.read_database(lambda: HealthRecord.objects.get(patient=first)).pk, record.pk)

        mobile.get_by_role("link", name="پروندهٔ سلامت", exact=True).click()
        expect(mobile.get_by_text(long_value)).to_have_count(0)
        expect(mobile.get_by_text(first.national_id, exact=True)).to_have_count(0)
        mobile.get_by_role("link", name="تشکیل پرونده").click()
        mobile.get_by_label("سوابق بیماری").fill("فقط برای بیمار دوم")
        mobile.get_by_role("button", name="ذخیرهٔ پرونده").click()
        expect(mobile.get_by_text("فقط برای بیمار دوم")).to_be_visible()
        expect(mobile.get_by_text("وارد نشده")).to_have_count(4)

        desktop.get_by_role("link", name="اصلاح کد ملی").click()
        self.assert_layout(desktop)
        expect(desktop.get_by_label("کد ملی")).to_have_value(first.national_id)
        desktop.get_by_label("شمارهٔ همراه").fill("+۹۸۹۰۰۰۰۰۰۱۰۲")
        desktop.get_by_role("button", name="ذخیرهٔ مشخصات").click()
        expect(desktop.get_by_text("این شمارهٔ همراه قبلاً ثبت شده است.")).to_be_visible()
        updated_name = "بیمار نمونهٔ اول، نام اصلاح‌شده"
        self.fill_fields(desktop, {
            "full_name": updated_name, "mobile": "۰۹۰۰۰۰۰۰۱۹۹", "national_id": "۰۰۰۰۰۰۰۱۲۴",
        })
        desktop.get_by_role("button", name="ذخیرهٔ مشخصات").click()
        expect(desktop.get_by_role("status")).to_contain_text("مشخصات فردی و تماس ذخیره شد")
        self.sign_out(desktop)
        desktop.goto(self.live_server_url + "/patient/health/")
        expect(desktop).to_have_url(re.compile(r"/login/\?next=/patient/health/$"))
        self.submit_login(desktop, "09000000101")
        expect(desktop.get_by_role("alert")).to_contain_text("گذرواژه درست نیست")
        self.submit_login(desktop, "09000000199")
        expect(desktop.get_by_text(updated_name)).to_be_visible()
        expect(desktop.get_by_text("0000000124")).to_be_visible()
        expect(desktop.get_by_text(long_value)).to_be_visible()
        expect(desktop.get_by_text("فقط برای بیمار دوم")).to_have_count(0)
        self.sign_out(desktop)
        self.submit_login(desktop, PATIENT["username"])
        expect(desktop.get_by_role("heading", name=re.compile(updated_name))).to_be_visible()
        self.assertEqual(self.read_database(lambda: PatientProfile.objects.get(user_id=first.user_id)).pk, first.pk)
        self.assertEqual(self.read_database(lambda: HealthRecord.objects.get(pk=record.pk)).patient_id, first.pk)
        second_record = self.read_database(lambda: HealthRecord.objects.get(patient=second))
        self.assertEqual(second_record.medical_history, "فقط برای بیمار دوم")
        self.assertEqual(page_errors, [])

    @override_settings(SESSION_IDLE_SECONDS=5)
    def test_browser_session_expires_after_inactivity(self):
        page = self.new_page(DESKTOP)
        self.register(page, PATIENT)
        page.get_by_role("link", name="ورود به حساب").click()
        self.submit_login(page, PATIENT["username"])
        expect(page.get_by_role("heading", name=re.compile(PATIENT["full_name"]))).to_be_visible()
        # Idle means real elapsed time on the live server as well as in the browser.
        sleep(5.2)
        page.goto(self.live_server_url + "/patient/health/")
        expect(page).to_have_url(re.compile(r"/login/\?next=/patient/health/$"))
        self.submit_login(page, PATIENT["username"])
        expect(page.get_by_role("heading", name="پروندهٔ سلامت", exact=True)).to_be_visible()
