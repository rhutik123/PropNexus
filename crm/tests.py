import io
import tempfile
from datetime import date, timedelta
from PIL import Image
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase, Client, override_settings
from django.utils import timezone
from .models import (
    Employee,
    Project,
    Site,
    Floor,
    Tower,
    Flat,
    Booking,
    Customer,
    Lead,
    Stage,
    Policy,
    Day,
    Payroll,
    Document,
    Category,
    Bill,
    Audit,
)
from .reservations import hold, transition, expire_due
from .workforce import calculate


def photo():
    raw = io.BytesIO()
    Image.new("RGB", (10, 10)).save(raw, "JPEG")
    return SimpleUploadedFile("selfie.jpg", raw.getvalue(), content_type="image/jpeg")


class Workflows(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = Employee.objects.create_superuser("boss", change_password=False)
        cls.sales = Employee.objects.create_user(
            "agent", sales=True, attendance=True, change_password=False
        )
        cls.account = Employee.objects.create_user(
            "accounts", accounts=True, change_password=False
        )
        cls.project = Project.objects.create(name="Lakeview", code="lake")
        cls.site = Site.objects.create(project=cls.project, name="East")
        cls.sales.sites.add(cls.site)
        cls.account.sites.add(cls.site)
        tower = Tower.objects.create(name="A", site=cls.site)
        floor = Floor.objects.create(name="8", tower=tower)
        cls.flat = Flat.objects.create(
            number="804",
            floor=floor,
            layout="2 BHK",
            area=1000,
            price=8250000,
            base_price=8000000,
        )
        cls.lead = Lead.objects.create(
            site=cls.site,
            customer=Customer.objects.create(name="Priya", mobile="1234567890"),
            owner=cls.sales,
            stage=Stage.objects.first(),
            source="Walk in",
        )

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        settings = override_settings(MEDIA_ROOT=temp.name)
        settings.enable()
        self.addCleanup(settings.disable)
        self.client.force_login(self.sales)

    def test_access(self):
        for url in [
            "/review/",
            "/payroll/",
            "/bills/",
            "/setup/",
            "/export/leads/",
            "/inventory/new/",
        ]:
            self.assertEqual(self.client.get(url).status_code, 403, url)
        self.sales.sites.clear()
        self.assertEqual(self.client.get(f"/leads/{self.lead.pk}/").status_code, 404)
        self.assertNotContains(self.client.get("/inventory/"), "804")
        self.client.force_login(self.account)
        self.assertEqual(self.client.get("/leads/").status_code, 403)

    def test_sales_tabs_respect_scope_and_search(self):
        hold(self.sales, self.lead.pk, self.flat.pk)
        for url in ["/leads/", "/bookings/", "/inventory/"]:
            response = self.client.get(url)
            self.assertEqual(response.context["tabs"][0]["count"], 1)
            empty = self.client.get(url, {"q": "no matches"})
            self.assertEqual(empty.context["tabs"][0]["count"], 0)
        self.sales.sites.clear()
        for url in ["/leads/", "/bookings/", "/inventory/"]:
            response = self.client.get(url)
            self.assertEqual(response.context["tabs"][0]["count"], 0)

    def test_inventory_tabs_retain_customer_and_hide_restricted_prices(self):
        self.sales.see_prices = False
        self.sales.save()
        response = self.client.get(
            "/inventory/", {"lead": self.lead.pk, "q": "804", "status": "Sold"}
        )
        self.assertEqual(len(response.context["rows"]), 0)
        available = next(
            tab for tab in response.context["tabs"] if tab["label"] == "Available"
        )
        self.assertEqual(available["count"], 1)
        matching = self.client.get(available["url"])
        self.assertEqual(matching.context["lead"], self.lead)
        self.assertContains(matching, f"/inventory/{self.flat.pk}/?lead={self.lead.pk}")
        self.assertNotContains(matching, 'name="max"')
        self.assertNotContains(matching, "₹")

    def test_login_and_csrf(self):
        self.sales.set_password("Test-only-13243")
        self.sales.save()
        c = Client(enforce_csrf_checks=True)
        data = {"username": "agent", "password": "Test-only-13243"}
        self.assertEqual(c.post("/login/", data).status_code, 403)
        c.get("/login/")
        data["csrfmiddlewaretoken"] = c.cookies["csrftoken"].value
        self.assertRedirects(c.post("/login/", data), "/")
        self.assertEqual(c.post("/inventory/1/", {}).status_code, 403)

    def test_lead(self):
        data = dict(
            name="New person",
            mobile="9876543210",
            site=self.site.pk,
            source="Call",
            enquiry_date="2026-01-01",
            stage=Stage.objects.first().pk,
        )
        self.assertEqual(self.client.post("/leads/new/", data).status_code, 302)
        self.assertContains(self.client.post("/leads/new/", data), "Possible duplicate")
        lead = Lead.objects.latest("pk")
        self.assertEqual(lead.owner, self.sales)
        self.assertEqual(
            self.client.post(
                f"/leads/{lead.pk}/activity/",
                dict(
                    kind="Call",
                    status="Scheduled",
                    due="2026-12-14T13:15",
                    notes="Follow up",
                ),
            ).status_code,
            302,
        )
        self.assertContains(self.client.get("/"), "Follow up")

    def test_booking(self):
        url = f"/inventory/{self.flat.pk}/"
        self.assertEqual(self.client.post(url, {"lead": self.lead.pk}).status_code, 302)
        record = Booking.objects.get()
        path = f"/bookings/{record.pk}/"
        self.assertContains(self.client.get(path), "Submit for approval")
        with self.assertRaises(ValidationError):
            hold(self.sales, self.lead.pk, self.flat.pk)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Booking.objects.create(lead=self.lead, flat=self.flat, creator=self.sales)
        self.project.required_documents = ["Application"]
        self.project.save()
        data = {"action": "submit", "terms": "Agreed terms", "price": "8250000"}
        self.assertEqual(self.client.post(path, data).status_code, 400)
        self.assertEqual(
            self.client.post(
                path + "attach/booking/", {"file": photo(), "title": "Application"}
            ).status_code,
            302,
        )
        self.assertRedirects(self.client.post(path, data), path)
        self.assertEqual(self.client.post(path, {"action": "approve"}).status_code, 403)
        record.refresh_from_db()
        self.assertEqual(record.state, "Pending approval")
        self.client.force_login(self.admin)
        self.assertContains(self.client.get("/"), "804")
        self.assertRedirects(
            self.client.post(path, {"action": "extend", "reason": "Review"}), path
        )
        self.assertRedirects(self.client.post(path, {"action": "approve"}), path)
        self.flat.refresh_from_db()
        self.assertEqual(self.flat.status, "Booked")
        self.assertEqual(self.client.post(path, {"action": "approve"}).status_code, 400)
        self.assertTrue(Audit.objects.filter(action="Extended").exists())

    def test_expiry(self):
        b = hold(self.sales, self.lead.pk, self.flat.pk)
        transition(self.sales, b.pk, "submit", terms="Confirmed")
        Booking.objects.update(deadline=timezone.now() - timedelta(seconds=1))
        expire_due()
        self.flat.refresh_from_db()
        self.assertEqual(self.flat.status, "Available")
        self.assertEqual(Booking.objects.get().state, "Expired")

    def test_advanced_admin_directory_and_access(self):
        for path in ("/setup/", "/setup/crm/employee/", "/setup/crm/project/add/"):
            self.assertEqual(self.client.get(path).status_code, 403)
        self.client.force_login(self.admin)
        home = self.client.get("/setup/")
        self.assertContains(home, "Advanced administration")
        self.assertContains(home, 'data-theme-mode="dark"')
        self.assertContains(home, 'href="/setup/crm/project/add/"')
        self.assertContains(home, 'href="/setup/crm/policy/"')
        self.assertNotContains(home, 'href="/setup/crm/audit/add/"')
        for app in home.context["app_list"]:
            for model in app["models"]:
                if model["admin_url"]:
                    self.assertContains(home, f'href="{model["admin_url"]}"')
        employee = self.client.get(f"/setup/crm/employee/{self.sales.pk}/change/")
        self.assertContains(employee, "Assigned properties")
        self.assertContains(employee, "Attendance and payroll")
        self.assertContains(employee, 'name="managed_people"')
        popup = self.client.get("/setup/crm/site/add/?_popup=1")
        self.assertNotContains(popup, 'id="open-tools"')
        self.assertContains(popup, 'name="_popup"')

    def test_admin_search_filters_and_history(self):
        self.client.force_login(self.admin)
        results = self.client.get("/setup/crm/project/", {"q": "lake"})
        self.assertEqual(list(results.context["cl"].result_list), [self.project])
        results = self.client.get("/setup/crm/employee/", {"sales__exact": "1"})
        self.assertEqual(list(results.context["cl"].result_list), [self.sales])
        history = self.client.get(f"/setup/crm/employee/{self.sales.pk}/history/")
        self.assertContains(history, 'id="setup-tools"')

    def test_audit_log_is_read_only_and_admin_only(self):
        event = Audit.objects.create(
            actor=self.sales, action="Update", entity="flat", record="804",
            before={"status": "Available"}, after={"status": "Booked"},
        )
        url = f"/audit/{event.pk}/"
        for path in ("/audit/", url):
            self.assertEqual(self.client.get(path).status_code, 403)
        self.client.force_login(self.admin)
        self.assertRedirects(self.client.get("/setup/crm/audit/"), "/audit/")
        result = self.client.get("/audit/", {"actor": self.sales.pk, "q": "804"})
        self.assertContains(result, url)
        self.assertNotContains(result, "Available")
        detail = self.client.get(url)
        self.assertContains(detail, "Available")
        self.assertContains(detail, "Booked")
        self.assertEqual(self.client.post(url, {"action": "Other"}).status_code, 405)
        self.assertEqual(Audit.objects.get(pk=event.pk).action, "Update")

    def test_audit_log_filters_and_pages(self):
        self.client.force_login(self.admin)
        Audit.objects.bulk_create([
            Audit(entity="booking", record=str(i), action="Expired") for i in range(27)
        ])
        results = self.client.get("/audit/?actor=system&action=Expired&page=2")
        self.assertEqual(len(results.context["entries"]), 2)
        self.assertContains(results, "Page 2 of 2")
        invalid = self.client.get("/audit/?start=2026-12-05&end=2026-11-05")
        self.assertContains(invalid, "Choose an end date")
        self.assertFalse(invalid.context["entries"])

    def test_bill_tabs_keep_access_and_search_scope(self):
        category = Category.objects.first()
        for vendor, project, archived in [
            ("Local", self.project, False), ("Local", self.project, True),
            ("Private", None, True), ("Other", self.project, True),
        ]:
            Bill.objects.create(
                vendor=vendor, category=category, project=project, archived=archived,
                site=self.site if project else None,
            )
        self.client.force_login(self.account)
        self.account.company_bills = False
        self.account.save()
        response = self.client.get("/bills/?q=Local")
        self.assertEqual(response.context["other_count"], 1)
        archived = self.client.get("/bills/?archived=1")
        self.assertEqual(len(archived.context["rows"]), 2)
        self.assertNotContains(archived, "Private")

    def test_bills(self):
        self.client.force_login(self.account)
        category = Category.objects.first()
        path = f"/bills/new/?category={category.pk}"
        data = {"project": self.project.pk, "site": self.site.pk, "file": photo()}
        self.assertEqual(self.client.post(path, data).status_code, 302)
        bill = Bill.objects.get()
        self.assertContains(self.client.get(f"/bills/{bill.pk}/"), "selfie.jpg")
        url = f"/files/{Document.objects.get().pk}/"
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(b"".join(response.streaming_content))
        self.client.force_login(self.sales)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(self.account)
        self.account.sites.clear()
        self.assertEqual(self.client.get(url).status_code, 403)

    def test_attendance(self):
        data = dict(
            latitude="19.1234567",
            longitude="72.1234567",
            accuracy="55",
            site=self.site.pk,
        )
        for kind in ("in", "out"):
            self.assertRedirects(
                self.client.post("/attendance/", dict(data, kind=kind, photo=photo())),
                "/attendance/",
            )
        day = Day.objects.get()
        self.assertEqual(day.status, "Pending verification")
        self.assertEqual(day.punch_set.count(), 2)
        self.client.force_login(self.admin)
        self.assertContains(self.client.get("/review/"), "Check in")
        self.assertEqual(
            self.client.post(
                f"/review/{self.sales.pk}/",
                {"date": day.date, "status": "Approved present"},
            ).status_code,
            302,
        )

    def test_closed_period_hides_attendance_actions(self):
        today = timezone.localdate()
        Payroll.objects.create(
            employee=self.sales, month=today.replace(day=1), amount=0, final=True, inputs=[]
        )
        self.assertNotContains(self.client.get("/attendance/"), 'id="camera"')
        self.client.force_login(self.admin)
        response = self.client.get("/review/", {"q": self.sales.username})
        self.assertContains(response, "Payroll is closed")
        self.assertNotContains(response, "Record decision")
        self.assertNotContains(response, 'id="bulk-review"')

    def test_payroll_roster_and_pending_days(self):
        manager = Employee.objects.create_user(
            "paymanager", manage_payroll=True, change_password=False
        )
        manager.managed_people.add(self.sales)
        Payroll.objects.create(
            employee=self.sales, month=timezone.localdate().replace(day=1),
            amount=1010, adjustment=10,
            inputs=[{"date": timezone.localdate().isoformat(), "status": "No submission",
                     "pending": True, "pay": "0.00"}],
        )
        self.client.force_login(manager)
        roster = self.client.get("/payroll/")
        self.assertEqual([person for person, _ in roster.context["roster"]], [self.sales])
        period = self.client.get("/payroll/", {"employee": self.sales.pk})
        self.assertEqual(period.context["pending"], 1)
        self.assertEqual(period.context["subtotal"], 1000)
        self.assertContains(period, "1 day still needs review")
        self.assertNotContains(period, 'href="/review/?date=')

    def test_payroll(self):
        on = date(2026, 1, 30)
        Policy.objects.create(
            employee=self.sales, effective=on, basis="Daily", rate=900
        )
        day = Day.objects.create(employee=self.sales, date=on)
        month = on.replace(day=1)
        lines, amount = calculate(self.sales, month)
        self.assertEqual(amount, 0)
        self.assertTrue(lines[0]["pending"])
        day.status = "Admin present"
        day.reviewer = self.admin
        day.save()
        self.client.force_login(self.admin)
        path = f"/payroll/?employee={self.sales.pk}&month=2026-01"
        for action in ("draft", "final"):
            self.assertRedirects(self.client.post(path, {"action": action}), path)
        record = Payroll.objects.get()
        self.assertTrue(record.final)
        self.assertEqual(record.amount, 900)
        self.assertEqual(
            self.client.post(
                f"/review/{self.sales.pk}/",
                {"date": on, "status": "Absent", "reason": "Test"},
            ).status_code,
            400,
        )

    def test_saved_filters_and_restrictions(self):
        self.assertRedirects(
            self.client.post(
                "/views/inventory/", dict(name="Two bed", query="layout=2+BHK")
            ),
            "/inventory/?layout=2+BHK",
        )
        self.assertContains(self.client.get("/inventory/"), "Two bed")
        self.sales.reserve_flats = False
        self.sales.save()
        self.assertEqual(
            self.client.post(
                f"/inventory/{self.flat.pk}/", dict(lead=self.lead.pk)
            ).status_code,
            403,
        )
        self.client.force_login(self.admin)
        self.assertNotContains(self.client.get("/inventory/"), "Two bed")

    def test_sign_in_workspace_choices(self):
        self.client.logout()
        for role in ("sales", "admin", "accounts", "attendance"):
            response = self.client.get(f"/login/{role}/")
            self.assertContains(response, f'href="/login/{role}/" aria-current="page"')
            self.assertContains(response, 'autocomplete="current-password"')
            self.assertContains(response, 'type="password"')

    def test_password_change_error_and_success(self):
        self.sales.set_password("Old-pass-640!")
        self.sales.change_password = True
        self.sales.save()
        self.client.force_login(self.sales)
        response = self.client.get("/password/")
        self.assertNotContains(response, 'id="sidebar"')
        self.assertContains(response, "Confirm new password")
        data = {
            "old_password": "Old-pass-640!",
            "new_password1": "Replacement-640!",
            "new_password2": "Mismatch-640!",
        }
        invalid = self.client.post("/password/", data)
        self.assertTrue(invalid.context["form"].errors)
        for value in data.values():
            self.assertNotContains(invalid, value)
        data["new_password2"] = data["new_password1"]
        self.assertRedirects(self.client.post("/password/", data), "/")
        self.sales.refresh_from_db()
        self.assertFalse(self.sales.change_password)
        self.assertTrue(self.sales.check_password(data["new_password1"]))
        self.assertContains(self.client.get("/password/"), 'id="sidebar"')

    def test_staff_password_change(self):
        self.sales.change_password = True
        self.sales.save()
        self.assertRedirects(self.client.get("/"), "/password/")

    def test_mfa(self):
        from django_otp.plugins.otp_totp.models import TOTPDevice
        from django_otp.oath import totp

        self.client.force_login(self.admin)
        import base64

        enrollment = self.client.get("/mfa/")
        device = TOTPDevice.objects.get()
        manual_key = base64.b32encode(device.bin_key).decode().rstrip("=")
        self.assertContains(enrollment, manual_key)
        self.assertContains(enrollment, "data:image/png;base64,")
        self.assertRedirects(
            self.client.post("/mfa/", {"token": totp(device.bin_key)}), "/"
        )
        verified = self.client.get("/mfa/")
        self.assertContains(verified, "This session is verified.")
        self.assertNotContains(verified, manual_key)
        self.client.logout()
        self.client.force_login(self.admin)
        self.assertRedirects(self.client.get("/setup/"), "/mfa/")
        challenge = self.client.get("/mfa/")
        self.assertContains(challenge, 'autocomplete="one-time-code"')
        self.assertNotContains(challenge, manual_key)
        self.assertNotContains(challenge, "data:image/png;base64,")
        self.assertNotContains(challenge, 'id="sidebar"')

    def test_reject_and_withdraw(self):
        for action, actor in (("reject", self.admin), ("withdraw", self.sales)):
            record = hold(self.sales, self.lead.pk, self.flat.pk)
            transition(self.sales, record.pk, "submit", terms="Agreed")
            transition(actor, record.pk, action, reason="Closed")
            self.flat.refresh_from_db()
            self.assertEqual(self.flat.status, "Available")

    def test_recover_context(self):
        b = hold(self.sales, self.lead.pk, self.flat.pk)
        self.project.required_documents = ["PAN"]
        self.project.save()
        result = self.client.post(
            f"/bookings/{b.pk}/",
            dict(action="submit", terms="Keep this draft", price="345"),
        )
        self.assertContains(result, "Keep this draft", status_code=400)
        self.assertContains(result, "PAN", status_code=400)
        self.client.force_login(self.admin)
        path = f"/payroll/?employee={self.sales.pk}&month=2026-02"
        self.assertContains(
            self.client.post(
                path, dict(action="draft", adjustment=5, reason="Keep reason")
            ),
            "Keep reason",
            status_code=400,
        )
        result = self.client.post(
            f"/review/{self.sales.pk}/",
            dict(date="2026-02-02", status="Absent", overtime_minutes=35),
        )
        self.assertContains(result, 'value="35"', status_code=400)
        self.assertContains(result, "Daily attendance review", status_code=400)

    def test_attendance_entry(self):
        self.account.attendance = True
        self.account.set_password("Accounts-Test-443!")
        self.account.save()
        self.client.logout()
        credentials = dict(username="accounts", password="Accounts-Test-443!")
        self.assertContains(
            self.client.post("/login/sales/", credentials), "Choose a workspace"
        )
        self.assertRedirects(
            self.client.post("/login/attendance/", credentials), "/attendance/"
        )

    def test_holidays(self):
        self.project.holidays = ["2026-01-30"]
        self.project.save()
        Policy.objects.create(
            employee=self.sales, effective=date(2026, 1, 30), basis="Daily", rate=100
        )
        rows, total = calculate(self.sales, date(2026, 1, 1))
        self.assertEqual(total, 100)
        self.assertEqual(rows[0]["status"], "Project holiday")
        Day.objects.create(
            employee=self.sales,
            date=date(2026, 1, 30),
            status="Absent",
            reviewer=self.admin,
        )
        self.assertEqual(calculate(self.sales, date(2026, 1, 1))[1], 0)

    def test_delegation(self):
        manager = Employee.objects.create_user(
            "delegate",
            approve_bookings=True,
            review_attendance=True,
            manage_payroll=True,
            change_password=False,
        )
        b = hold(self.sales, self.lead.pk, self.flat.pk)
        transition(self.sales, b.pk, "submit", terms="Ready")
        self.client.force_login(manager)
        path = f"/bookings/{b.pk}/"
        self.assertEqual(self.client.get(path).status_code, 404)
        manager.sites.add(self.site)
        self.assertContains(self.client.get(path), "Approve booking")
        self.assertRedirects(
            self.client.post(path, dict(action="approve")), "/bookings/"
        )
        manager.managed_people.add(self.sales)
        self.assertContains(self.client.get("/review/"), "agent")
        self.assertEqual(
            self.client.get(f"/payroll/?employee={self.account.pk}").status_code, 404
        )
        self.assertEqual(
            self.client.get(f"/payroll/?employee={self.sales.pk}").status_code, 200
        )
        self.assertEqual(self.client.get("/settings/").status_code, 403)

    def test_report_navigation_is_independent_of_report_data(self):
        for user, expected, restricted in (
            (self.admin, "/settings/", None),
            (self.sales, "/leads/", "/settings/"),
            (self.account, "/bills/", "/leads/"),
        ):
            self.client.force_login(user)
            for query in ("", "?start=2026-12-01&end=2026-11-01"):
                response = self.client.get("/reports/" + query)
                self.assertEqual(response.status_code, 200)
                nav = response.content.decode().split("<nav ")[1].split("</nav>")[0]
                self.assertIn('href="/reports/" aria-current="page"', nav)
                self.assertIn(f'href="{expected}"', nav)
                self.assertNotIn("Current inventory", nav)
                self.assertNotIn('href=""', nav)
                if restricted:
                    self.assertNotIn(f'href="{restricted}"', nav)
                if query:
                    self.assertContains(response, "Choose an end date")
                    self.assertNotContains(response, "Current inventory")
                elif user != self.account:
                    self.assertContains(response, "Current inventory")

    def test_reports_downloads(self):
        self.client.force_login(self.admin)
        for i in range(2):
            self.assertEqual(self.client.get("/export/leads/").status_code, 200)
        self.assertEqual(Audit.objects.filter(action="Export").count(), 1)
        result = self.client.get("/export/leads/?end=2000-01-01")
        self.assertNotIn(b"Priya", result.content)
        self.assertTrue(self.client.post("/export/pdf/").content.startswith(b"%PDF"))
        self.client.force_login(self.sales)
        self.assertEqual(self.client.post("/export/pdf/").status_code, 403)

    def test_correction(self):
        b = hold(self.sales, self.lead.pk, self.flat.pk)
        self.client.force_login(self.admin)
        data = dict(target="Blocked", expected="On hold", booking_id=b.pk)
        path = f"/inventory/{self.flat.pk}/"
        self.assertEqual(self.client.post(path, data).status_code, 400)
        self.assertRedirects(
            self.client.post(path, dict(data, reason="Site maintenance")), path
        )
        b.refresh_from_db()
        self.assertEqual(b.state, "Cancelled")
        self.flat.refresh_from_db()
        self.assertEqual(self.flat.status, "Blocked")

    def test_setup_and_attributes(self):
        self.client.force_login(self.admin)
        data = dict(
            name="New Site",
            code="new",
            working_days="12345",
            close_time="18:00",
            hold_hours="24",
            flat_fields="Facing = East | West",
            status="Active",
            active="on",
        )
        self.assertRedirects(
            self.client.post("/settings/projects/0/", data), "/settings/projects/"
        )
        self.project.flat_fields = {"Facing": ["East", "West"]}
        self.project.save()
        self.assertContains(
            self.client.get("/inventory/fields/", {"floor": self.flat.floor_id}),
            "Facing",
        )
        employee = dict(
            username="newstaff",
            password1="Temp-Value-15773",
            password2="Temp-Value-15773",
            sales="on",
            is_active="on",
            change_password="on",
        )
        self.assertRedirects(
            self.client.post("/settings/employees/0/", employee), "/settings/employees/"
        )
        self.assertTrue(
            Employee.objects.get(username="newstaff").check_password(
                employee["password1"]
            )
        )

    def test_background_ocr(self):
        from unittest.mock import patch
        from django.core.management import call_command

        self.client.force_login(self.account)
        data = dict(project=self.project.pk, site=self.site.pk, file=photo(), ocr="on")
        self.assertEqual(
            self.client.post(
                f"/bills/new/?category={Category.objects.first().pk}", data
            ).status_code,
            302,
        )
        self.assertTrue(Document.objects.get().ocr_requested)
        with patch("rapidocr.RapidOCR", side_effect=RuntimeError):
            call_command("process_ocr")
        doc = Document.objects.get()
        self.assertFalse(doc.ocr_requested)
        self.assertTrue(doc.file.storage.exists(doc.file.name))

    def test_lockout_management(self):
        from axes.models import AccessAttempt
        from django.conf import settings

        c = Client(REMOTE_ADDR="127.0.0.51")
        for _ in range(settings.AXES_FAILURE_LIMIT):
            result = c.post("/login/", dict(username=self.sales.username, password="invalid"))
        self.assertTemplateUsed(result, "locked.html")
        self.assertContains(result, "15 minutes", status_code=result.status_code)
        attempt = AccessAttempt.objects.filter(username=self.sales.username).first()
        self.assertIsNotNone(attempt)
        self.assertEqual(self.client.get("/settings/").status_code, 403)
        self.client.force_login(self.admin)
        self.assertContains(self.client.get("/settings/"), "Unlock")
        self.assertRedirects(
            self.client.post(
                f"/settings/unlock/{attempt.pk}/", {"dimension": "username"}
            ),
            "/settings/",
        )
        self.assertFalse(
            AccessAttempt.objects.filter(username=self.sales.username).exists()
        )
        self.assertTrue(Audit.objects.filter(action="Unlock").exists())
