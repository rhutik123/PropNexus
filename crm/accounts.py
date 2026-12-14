import base64
import io
import segno
from django.contrib import messages
from django.contrib.auth import login, update_session_auth_hash
from django.contrib.auth.forms import AuthenticationForm, PasswordChangeForm
from django.shortcuts import render, redirect
from django_otp import login as verify
from django_otp.plugins.otp_totp.models import TOTPDevice
from .security import require, audit


def signin(request, role="sales"):
    require(role in ("admin", "sales", "accounts", "attendance"))
    if request.user.is_authenticated:
        return redirect("home")
    form = AuthenticationForm(request, data=request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.get_user()
        if (
            user.is_superuser
            or (
                role == "admin"
                and (
                    user.approve_bookings
                    or user.review_attendance
                    or user.manage_payroll
                )
            )
            or (role == "accounts" and user.accounts)
            or (role == "sales" and user.sales)
            or (role == "attendance" and user.attendance)
        ):
            login(request, user)
            return redirect(
                {"accounts": "bills", "attendance": "attendance"}.get(role, "home")
            )
        form.add_error(None, "Choose a workspace assigned to your account.")
    return render(request, "login.html", {"form": form, "role": role})


def password(request):
    form = PasswordChangeForm(request.user, request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        user.change_password = False
        user.save(update_fields=["change_password"])
        audit(user, user, "Password changed")
        update_session_auth_hash(request, user)
        return redirect("home")
    return render(request, "form.html", {"form": form, "title": "Change password"})


def mfa(request):
    require(request.user.is_superuser)
    devices = TOTPDevice.objects.filter(user=request.user)
    device = devices.order_by("-confirmed", "id").first()
    if device is None:
        device = devices.create(user=request.user, name="PropNexus", confirmed=False)
    if request.method == "POST":
        if device.verify_token(request.POST.get("token", "")):
            device.confirmed = True
            device.save()
            verify(request, device)
            return redirect("home")
        messages.error(request, "Code invalid or throttled. Wait for the next code.")
    qr = None
    if not device.confirmed:
        stream = io.BytesIO()
        segno.make(device.config_url).save(stream, kind="png", scale=5)
        qr = base64.b64encode(stream.getvalue()).decode()
    return render(request, "mfa.html", {"qr": qr})
