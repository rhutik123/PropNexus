import io
import tempfile
from datetime import date,timedelta
from PIL import Image
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.exceptions import ValidationError
from django.db import IntegrityError,transaction
from django.test import TestCase,Client,override_settings
from django.utils import timezone
from .models import (Employee,Project,Site,Floor,Tower,Flat,Booking,Customer,Lead,Stage,
                     Policy,Day,Payroll,Document,Category,Bill,Audit)
from .reservations import hold,transition,expire_due
from .workforce import calculate

def photo():
    raw = io.BytesIO()
    Image.new("RGB",(10,10)).save(raw,"JPEG")
    return SimpleUploadedFile("selfie.jpg",raw.getvalue(),content_type="image/jpeg")

class Workflows(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = Employee.objects.create_superuser("boss",change_password=False)
        cls.sales = Employee.objects.create_user("agent",sales=True,attendance=True,change_password=False)
        cls.account = Employee.objects.create_user("accounts",accounts=True,change_password=False)
        cls.project = Project.objects.create(name="Lakeview",code="lake")
        cls.site = Site.objects.create(project=cls.project,name="East")
        cls.sales.sites.add(cls.site)
        cls.account.sites.add(cls.site)
        tower = Tower.objects.create(name="A",site=cls.site)
        floor = Floor.objects.create(name="8",tower=tower)
        cls.flat = Flat.objects.create(number="804",floor=floor,layout="2 BHK",area=1000,price=8250000,base_price=8000000)
        cls.lead = Lead.objects.create(site=cls.site,customer=Customer.objects.create(name="Priya",mobile="1234567890"),
                                       owner=cls.sales,stage=Stage.objects.first(),source="Walk in")

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        settings = override_settings(MEDIA_ROOT=temp.name)
        settings.enable()
        self.addCleanup(settings.disable)
        self.client.force_login(self.sales)

    def test_access(self):
        for url in ["/review/","/payroll/","/bills/","/setup/","/export/leads/","/inventory/new/"]:
            self.assertEqual(self.client.get(url).status_code,403,url)
        self.sales.sites.clear()
        self.assertEqual(self.client.get(f"/leads/{self.lead.pk}/").status_code,404)
        self.assertNotContains(self.client.get("/inventory/"),"804")
        self.client.force_login(self.account)
        self.assertEqual(self.client.get("/leads/").status_code,403)

    def test_login_and_csrf(self):
        self.sales.set_password("Test-only-13243")
        self.sales.save()
        c = Client(enforce_csrf_checks=True)
        data = {"username":"agent","password":"Test-only-13243"}
        self.assertEqual(c.post("/login/",data).status_code,403)
        c.get("/login/")
        data["csrfmiddlewaretoken"]=c.cookies["csrftoken"].value
        self.assertRedirects(c.post("/login/",data),"/")
        self.assertEqual(c.post("/inventory/1/",{}).status_code,403)

    def test_lead(self):
        data = dict(name="New person",mobile="9876543210",site=self.site.pk,source="Call",
                    enquiry_date="2026-01-01",stage=Stage.objects.first().pk)
        self.assertEqual(self.client.post("/leads/new/",data).status_code,302)
        self.assertContains(self.client.post("/leads/new/",data),"Possible duplicate")
        lead = Lead.objects.latest("pk")
        self.assertEqual(lead.owner,self.sales)
        self.assertEqual(self.client.post(f"/leads/{lead.pk}/activity/",dict(kind="Call",status="Scheduled",
                         due="2026-12-14T13:15",notes="Follow up")).status_code,302)
        self.assertContains(self.client.get("/"),"Follow up")

    def test_booking(self):
        url = f"/inventory/{self.flat.pk}/"
        self.assertEqual(self.client.post(url,{"lead":self.lead.pk}).status_code,302)
        record = Booking.objects.get()
        path = f"/bookings/{record.pk}/"
        self.assertContains(self.client.get(path),"Submit for approval")
        with self.assertRaises(ValidationError):
            hold(self.sales,self.lead.pk,self.flat.pk)
        with self.assertRaises(IntegrityError),transaction.atomic():
            Booking.objects.create(lead=self.lead,flat=self.flat,creator=self.sales)
        self.project.required_documents=["Application"]
        self.project.save()
        data = {"action":"submit","terms":"Agreed terms","price":"8250000"}
        self.assertEqual(self.client.post(path,data).status_code,400)
        self.assertEqual(self.client.post(path+"attach/booking/",{"file":photo(),"title":"Application"}).status_code,302)
        self.assertRedirects(self.client.post(path,data),path)
        self.assertEqual(self.client.post(path,{"action":"approve"}).status_code,403)
        record.refresh_from_db()
        self.assertEqual(record.state,"Pending approval")
        self.client.force_login(self.admin)
        self.assertContains(self.client.get("/"),"804")
        self.assertRedirects(self.client.post(path,{"action":"extend","reason":"Review"}),path)
        self.assertRedirects(self.client.post(path,{"action":"approve"}),path)
        self.flat.refresh_from_db()
        self.assertEqual(self.flat.status,"Booked")
        self.assertEqual(self.client.post(path,{"action":"approve"}).status_code,400)
        self.assertTrue(Audit.objects.filter(action="Extended").exists())

    def test_expiry(self):
        b = hold(self.sales,self.lead.pk,self.flat.pk)
        transition(self.sales,b.pk,"submit",terms="Confirmed")
        Booking.objects.update(deadline=timezone.now()-timedelta(seconds=1))
        expire_due()
        self.flat.refresh_from_db()
        self.assertEqual(self.flat.status,"Available")
        self.assertEqual(Booking.objects.get().state,"Expired")

    def test_bills(self):
        self.client.force_login(self.account)
        category = Category.objects.first()
        path = f"/bills/new/?category={category.pk}"
        data = {"project":self.project.pk,"site":self.site.pk,"file":photo()}
        self.assertEqual(self.client.post(path,data).status_code,302)
        bill = Bill.objects.get()
        self.assertContains(self.client.get(f"/bills/{bill.pk}/"),"selfie.jpg")
        url = f"/files/{Document.objects.get().pk}/"
        self.assertEqual(self.client.get(url).status_code,200)
        self.client.force_login(self.sales)
        self.assertEqual(self.client.get(url).status_code,403)
        self.client.force_login(self.account)
        self.account.sites.clear()
        self.assertEqual(self.client.get(url).status_code,403)

    def test_attendance(self):
        data = dict(latitude="19.1234567",longitude="72.1234567",accuracy="55",site=self.site.pk)
        for kind in ("in","out"):
            self.assertRedirects(self.client.post("/attendance/",dict(data,kind=kind,photo=photo())),"/attendance/")
        day = Day.objects.get()
        self.assertEqual(day.status,"Pending verification")
        self.assertEqual(day.punch_set.count(),2)
        self.client.force_login(self.admin)
        self.assertContains(self.client.get("/review/"),"Check in")
        self.assertEqual(self.client.post(f"/review/{self.sales.pk}/",{"date":day.date,"status":"Approved present"}).status_code,302)

    def test_payroll(self):
        on = date(2026,1,30)
        Policy.objects.create(employee=self.sales,effective=on,basis="Daily",rate=900)
        day = Day.objects.create(employee=self.sales,date=on)
        month = on.replace(day=1)
        lines,amount = calculate(self.sales,month)
        self.assertEqual(amount,0)
        self.assertTrue(lines[0]["pending"])
        day.status="Admin present"
        day.reviewer=self.admin
        day.save()
        self.client.force_login(self.admin)
        path=f"/payroll/?employee={self.sales.pk}&month=2026-01"
        for action in ("draft","final"):
            self.assertRedirects(self.client.post(path,{"action":action}),path)
        record=Payroll.objects.get()
        self.assertTrue(record.final)
        self.assertEqual(record.amount,900)
        self.assertEqual(self.client.post(f"/review/{self.sales.pk}/",{"date":on,"status":"Absent","reason":"Test"}).status_code,400)
