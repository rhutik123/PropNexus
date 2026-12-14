from django.contrib import admin
from django.contrib.auth.views import LogoutView
from django.urls import path
from crm import views as v, documents as d, workforce as w, accounts as a, reports as r

from crm import setup, audit_log

urlpatterns = [
    path("audit/", audit_log.index, name="audit_log"),
    path("audit/<int:pk>/", audit_log.detail, name="audit_detail"),
    path("settings/", setup.settings_home, name="settings_home"),
    path("settings/unlock/<int:pk>/", setup.unlock, name="unlock"),
    path("settings/<str:module>/", setup.configure, name="configure"),
    path("settings/<str:module>/<int:pk>/", setup.configure, name="configure_edit"),
    path("views/<str:module>/", v.save_view, name="save_view"),
    path("", v.home, name="home"),
    path("setup/", admin.site.urls),
    path("login/", a.signin, name="login"),
    path("login/<str:role>/", a.signin, name="signin"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("password/", a.password, name="password"),
    path("mfa/", a.mfa, name="mfa"),
    path("leads/", v.lead_list, name="leads"),
    path("leads/new/", v.lead_form, name="new_lead"),
    path("leads/<int:pk>/", v.lead_detail, name="lead"),
    path("leads/<int:pk>/merge/", v.merge_customer, name="merge"),
    path("leads/<int:pk>/edit/", v.lead_form, name="edit_lead"),
    path(
        "leads/<int:pk>/contact/", v.edit_related, {"kind": "contact"}, name="contact"
    ),
    path(
        "leads/<int:pk>/activity/",
        v.edit_related,
        {"kind": "activity"},
        name="activity",
    ),
    path(
        "leads/<int:pk>/activity/<int:child>/",
        v.edit_related,
        {"kind": "activity"},
        name="edit_activity",
    ),
    path("inventory/fields/", v.flat_fields, name="flat_fields"),
    path("inventory/", v.inventory, name="inventory"),
    path("inventory/new/", v.edit_flat, name="new_flat"),
    path("inventory/import/", v.import_flats, name="import_flats"),
    path("inventory/<int:pk>/", v.flat_detail, name="flat"),
    path("inventory/<int:pk>/edit/", v.edit_flat, name="edit_flat"),
    path("bookings/", v.booking_list, name="bookings"),
    path("bookings/<int:pk>/", v.booking, name="booking"),
    path("bookings/<int:pk>/loan/", v.edit_related, {"kind": "loan"}, name="loan"),
    path(
        "bookings/<int:pk>/loan/<int:child>/",
        v.edit_related,
        {"kind": "loan"},
        name="edit_loan",
    ),
    path("bookings/<int:pk>/attach/<str:kind>/", d.attach, name="attach"),
    path("files/<int:pk>/", d.download, name="file"),
    path("files/<int:pk>/extract/", d.extract, name="extract"),
    path("bills/", d.repository, name="bills"),
    path("bills/new/", d.bill_form, name="new_bill"),
    path("bills/<int:pk>/", d.bill, name="bill"),
    path("bills/<int:pk>/edit/", d.bill_form, name="edit_bill"),
    path("attendance/", w.attendance, name="attendance"),
    path("review/", w.review, name="review"),
    path("review/bulk/", w.bulk_review, name="bulk_review"),
    path("review/<int:pk>/", w.decide, name="decide"),
    path("evidence/<int:pk>/", d.evidence, name="evidence"),
    path("payroll/", w.payroll, name="payroll"),
    path("reports/", r.reports, name="reports"),
    path("export/<str:kind>/", r.export, name="export"),
]
