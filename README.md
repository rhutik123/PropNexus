# PropNexus CRM

Run in PowerShell from the CRM folder using the prepared virtual environment.

```powershell
.\.venv\Scripts\python.exe run_local.py
```

Open [Admin](http://127.0.0.1:8000/login/admin/), [Sales](http://127.0.0.1:8000/login/sales/) or [Accounts](http://127.0.0.1:8000/login/accounts/). The theme selector follows your system by default and remembers a light or dark choice in this browser. Attendance users can also open [Attendance](http://127.0.0.1:8000/login/attendance/). The username menu includes password changes and administrator authenticator setup. The local launcher uses SQLite by default. It applies migrations, checks for expiring reservations every minute and creates a daily archive while running. Stop a foreground launcher with Ctrl+C.

## Initial setup

1. Sign in as the administrator. Change the temporary password and enroll an authenticator. Assign a recovery administrator before relying on MFA.
2. Under Setup, create a project with its unique code, working weekdays, closing time, holidays and required booking document names. Complete the hierarchy through site, tower and floor. Add units in Inventory or use its UTF-8 CSV importer.
3. Create employee accounts under Setup → Employees. Give each person a role and select whole projects or specific sites. Whole-project access covers every site in the selected project. Roles combine under the same assigned scope. Team access broadens the employee's customer access within that scope. Grant pricing, loan, hold management, company bill, archive and export rights as appropriate.
4. For attendance, enable attendance on the employee and add a policy under Setup → Payroll policies. Use additional effective dates for changes. Month-end calculations run in Payroll. Resolve missing days and incomplete submissions in Review.
5. In Setup, use Bill categories for custom metadata. For bill categories and project flat attributes, enter one definition per line, such as `Parking = number` or `Facing = North | South`. Bills retain original files and earlier versions. Read text is optional and processes up to five pages per request. Verify results manually.

## Administration and reporting

- Use Setup for active lockouts, employee access and project configuration. Advanced administration includes administrator designation, password resets, policy history and audit records. Administrators can grant approval rights for other employees’ requests in assigned sites. Delegate attendance review and payroll separately and select the people each manager may manage. Delegates use the Admin sign-in.
- The review date and recorded decisions take precedence over the project calendar. With no attendance record, scheduled holidays shared by all assigned projects count as paid days. Resolve differences between project calendars in Review. Recalculate open drafts after calendar changes.
- Under Inventory, open a flat and select Correct flat status to apply a reasoned correction. Releasing or blocking a reserved unit also cancels the linked reservation. New reservations and approvals use their own workflows.
- Report dates are inclusive. Inventory is current. Payroll uses whole months, other sections use their labeled dates. Download a PDF summary or individual CSV files with export permission.
- Check the background extraction option on bill upload to queue OCR. The local launcher processes this queue. For hosted deployments schedule `manage.py process_ocr` regularly. Failure preserves the original and manual extraction remains available.

## Business assumptions

- Default timezone Asia/Kolkata, INR, 24-hour sales holds, Monday through Friday closing at 18:00. Each project can override its calendar and hold length. A submitted request reserves the flat through the next working day's close. Extensions add one review working day or one project hold interval. An administrator records the sold milestone and reason manually.
- Policies support same-day shifts. Monthly pay uses the applicable monthly rate divided by scheduled working days for that month. Hourly pay uses approved minutes up to the shift length. Half days count at most half a shift. Manual presence, holidays and paid leave default to a full shift. Overtime requires an approved minute count and uses the policy multiplier. Late and early deductions are configurable. Review these choices with management before using payroll for actual salaries.
- Attendance captures a live photo and location. Admin decides each day, including exceptions. Map links open OpenStreetMap with the selected coordinates. Camera and GPS need HTTPS on phones. Browser capture cannot guarantee location authenticity.
- The initial scope defers automated alerts, payment execution, ledgers, construction stock, external lead integrations, public registration and face recognition.

## Reproducible setup

For a fresh checkout with Python 3.13 and Node installed, use these commands. The initial administrator belongs to the local database. Create one on a new installation or restore an existing archive.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm.cmd ci
npm.cmd run build
.\.venv\Scripts\python.exe manage.py collectstatic --noinput
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py createsuperuser
.\.venv\Scripts\python.exe run_local.py
```

After stylesheet changes, repeat build and collectstatic. Run automated tests with `.\.venv\Scripts\python.exe manage.py test`. The test database uses a separate file on SQLite. PostgreSQL tests need permission to create a disposable test database.

## Backup and PostgreSQL migration

Use `manage.py snapshot_crm` with the virtual environment interpreter. The dated ZIP in backups contains account hashes, authenticator secrets, sensitive records and original files. Protect this directory with OS access controls and encrypted storage. Decide retention and arrange separate off-device copies. A local archive alone cannot protect against device loss.

For a cutover, pause writes and capture a fresh archive. Use a fresh database and an empty directory for CRM_MEDIA_ROOT. Set DATABASE_URL in the process environment using the PostgreSQL connection URI supplied by your provider. Set CRM_MEDIA_ROOT to the new file directory. Run the following commands with the selected archive path.

```powershell
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py restore_crm 'backups\propnexus-YYYYMMDD-HHMMSS-ffffff.zip'
```

Check account permissions, overall counts and a sample of original files before resuming writes. Restore imports CRM and authenticator records. Sessions, login throttling records and Django admin history are environment-local. CRM audit records travel with the archive.

## Deployment

The local launcher binds to loopback. For a hosted deployment, provide a production WSGI or ASGI service, trusted HTTP host names in CRM_HOSTS, CRM_PRODUCTION=1, a high-entropy SECRET_KEY and HTTPS. Review the HSTS policy including subdomains before deploying. Serve collected static assets, keep private media outside public routes, and schedule expire_reservations and snapshot_crm independently. Run manage.py check --deploy with the actual deployment environment. Set file retention, recovery responsibilities and payroll rules for the business before live use.
