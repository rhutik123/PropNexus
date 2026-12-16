<div align="center">

# 🏢 PropNexus

### Real Estate Management & Business Operations CRM

A centralized, role-based platform for managing real estate inventory, customer relationships, property bookings, employee attendance, payroll, financial documents and business operations.

<br>

![Python](https://img.shields.io/badge/Python-3.13-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Django](https://img.shields.io/badge/Django-5.2-092E20?style=for-the-badge&logo=django&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-Supported-4169E1?style=for-the-badge&logo=postgresql&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-Development-003B57?style=for-the-badge&logo=sqlite&logoColor=white)
![Tailwind CSS](https://img.shields.io/badge/Tailwind_CSS-4-06B6D4?style=for-the-badge&logo=tailwindcss&logoColor=white)
![HTMX](https://img.shields.io/badge/HTMX-2.0-3366CC?style=for-the-badge&logo=htmx&logoColor=white)

<br>

**Property Management · Sales CRM · Workforce Management · Document Processing**

</div>

---

# 📖 Table of Contents

- [Overview](#-overview)
- [The Problem](#-the-problem)
- [Key Features](#-key-features)
- [Technology Stack](#-technology-stack)
- [Application Architecture](#-application-architecture)
- [Project Structure](#-project-structure)
- [Installation and Setup](#-installation-and-setup)
- [Environment Configuration](#-environment-configuration)
- [Running the Application](#-running-the-application)
- [Initial Application Setup](#-initial-application-setup)
- [Core Business Workflows](#-core-business-workflows)
- [Database Configuration](#-database-configuration)
- [Background Processing](#-background-processing)
- [Testing](#-testing)
- [Backup and Recovery](#-backup-and-recovery)
- [Production Deployment](#-production-deployment)
- [Business Rules and Assumptions](#-business-rules-and-assumptions)
- [Security Considerations](#-security-considerations)
- [Future Improvements](#-future-improvements)
- [Developer](#-developer)

---

# 📌 Overview

**PropNexus** is a Django-based real estate CRM and business operations platform designed to centralize the day-to-day activities of a real estate business.

Real estate operations involve multiple interconnected processes:

- Property inventory management.
- Customer enquiries and lead tracking.
- Sales follow-ups.
- Property reservations and bookings.
- Employee management.
- Attendance monitoring.
- Payroll calculations.
- Financial documentation.
- Operational reporting.

Managing these processes through disconnected spreadsheets and applications can create data inconsistencies, inefficient workflows and limited operational visibility.

PropNexus brings these workflows together in a single application.

The platform uses a hierarchical property structure, scoped employee permissions, approval workflows, configurable business policies and centralized document management.

It is designed around the needs of administrators, sales employees, accounts personnel and attendance managers.

---

# 🎯 The Problem

Real estate businesses need to coordinate several departments while maintaining consistent information.

For example:

1. A customer enquires about a property.
2. A sales employee records the enquiry and schedules follow-ups.
3. The customer visits a project site.
4. The employee identifies a suitable property.
5. A reservation request is submitted.
6. An authorized manager reviews the request.
7. The property moves through the booking process.
8. Accounts personnel manage the associated financial documents.
9. Management reviews inventory, sales and operational reports.

PropNexus connects these workflows through shared records and controlled access.

The same platform also handles internal workforce operations, including employee attendance and payroll calculations.

---

# ✨ Key Features

## 🏗️ 1. Property and Inventory Management

Manage real estate projects through a structured hierarchy.

### Property hierarchy

```text
Organization
    |
    └── Project
          |
          └── Site
                |
                └── Tower
                      |
                      └── Floor
                            |
                            └── Unit
```

### Capabilities

- Create and manage multiple projects.
- Organize properties by site, tower and floor.
- Maintain individual unit records.
- Store property area and pricing information.
- Configure property-specific attributes.
- Track inventory availability.
- Import inventory using UTF-8 CSV files.
- Maintain project-specific working calendars.
- Configure project holidays and closing times.
- Control inventory status through authorized workflows.

### Inventory statuses

- Available
- On Hold
- Pending Approval
- Booked
- Sold
- Blocked

---

## 👥 2. Customer and Lead Management

Maintain customer information and track the sales enquiry lifecycle.

### Capabilities

- Create and manage customer records.
- Maintain customer contact information.
- Record enquiry sources.
- Associate leads with projects and sites.
- Assign leads to employees.
- Record customer budgets and property preferences.
- Schedule follow-up activities.
- Record calls, meetings and site visits.
- Maintain sales notes and activity history.
- Track follow-up dates and outcomes.
- Merge duplicate customer records.

---

## 📋 3. Reservation and Booking Management

Manage property reservations through structured workflows.

### Capabilities

- Create reservations for available properties.
- Place temporary holds on inventory.
- Submit reservation requests for approval.
- Track pending approvals.
- Configure project-specific hold periods.
- Extend reservations through controlled workflows.
- Record booking reasons and terms.
- Track booking milestones.
- Maintain reservation history.

Database-level constraints help prevent conflicting active reservations.

---

## 🔐 4. Employee Management and Access Control

PropNexus uses role-based permissions combined with project and site-level access restrictions.

### Capabilities

- Create employee accounts.
- Assign employee roles.
- Restrict access to selected projects.
- Restrict access to individual sites.
- Configure employee-specific permissions.
- Delegate booking approvals.
- Delegate attendance review.
- Delegate payroll management.
- Configure team-level customer access.
- Control access to sensitive financial information and exports.

Employees only receive access to the operations permitted by their assigned roles and scope.

---

## 📍 5. Attendance Management

Manage employee attendance through a submission and review workflow.

### Capabilities

- Capture live attendance photographs.
- Record geographical coordinates.
- Associate attendance with employees.
- Review attendance submissions.
- Approve or reject attendance records.
- Handle attendance exceptions.
- Maintain project-specific calendars.
- Account for working days and holidays.
- Review incomplete attendance records.

The attendance workflow uses browser camera and location capabilities.

**Important:** Camera and GPS access on mobile browsers requires HTTPS. Browser-based location capture does not guarantee location authenticity.

---

## 💰 6. Payroll Management

Calculate employee compensation using configurable payroll policies.

### Supported compensation models

- Monthly compensation.
- Daily compensation.
- Hourly compensation.

### Configurable payroll policies

- Working days.
- Working hours.
- Shift schedules.
- Grace periods.
- Break durations.
- Overtime multipliers.
- Late arrival deductions.
- Early departure deductions.
- Effective dates for policy changes.

Payroll calculations use approved attendance records and applicable employee policies.

---

## 📁 7. Document and Bill Management

Maintain business documents and financial records in a centralized repository.

### Capabilities

- Upload and manage bills.
- Organize documents using categories.
- Configure custom metadata fields.
- Attach documents to relevant business records.
- Preserve original uploaded documents.
- Maintain previous document versions.
- Store document extraction results.
- Control access to company bills and archived records.

---

## 🤖 8. OCR and Document Processing

PropNexus includes an OCR workflow for extracting text from uploaded documents.

### Technologies

- RapidOCR
- ONNX Runtime
- PyMuPDF
- pypdf

### Capabilities

- Extract text from supported documents.
- Process scanned documents using OCR.
- Queue document extraction requests.
- Process up to five pages per extraction request.
- Preserve original documents when extraction fails.
- Allow manual verification of extracted information.

OCR results should be reviewed before being used in business decisions.

---

## 📊 9. Reports and Analytics

Generate operational reports for management and business administration.

Available reporting areas include:

- Inventory reports.
- Sales and booking reports.
- Attendance reports.
- Payroll reports.
- Business summaries.

### Export capabilities

- PDF summary reports.
- Individual CSV exports.
- Date-based filtering.

Export permissions are controlled through employee access settings.

---

## 📝 10. Audit Logging

Maintain an audit trail of important business activities.

The application includes audit logging for operational accountability and administrative review.

Audit records are available through the administrative interface.

---

# 🛠️ Technology Stack

| Category | Technologies |
|---|---|
| Programming Language | Python |
| Backend Framework | Django 5.2 |
| Frontend | Django Templates |
| UI Styling | Tailwind CSS 4 |
| Dynamic Interactions | HTMX 2 |
| JavaScript | Vanilla JavaScript |
| Database | SQLite, PostgreSQL |
| Authentication | Django Authentication |
| Login Protection | Django Axes |
| MFA | django-otp |
| OCR | RapidOCR |
| Inference Runtime | ONNX Runtime |
| PDF Processing | PyMuPDF, pypdf |
| Image Processing | Pillow |
| Static File Middleware | WhiteNoise |
| Database URL Parsing | dj-database-url |
| Frontend Build | Node.js, npm |
| Testing | Django Test Framework |

---

# 🏛️ Application Architecture

PropNexus follows a server-rendered Django architecture.

Django handles:

- Request routing.
- Authentication.
- Business logic.
- Database operations.
- Template rendering.
- Permission enforcement.
- Document processing.
- Reporting.

Django Templates generate the HTML interface.

HTMX enables dynamic interactions without requiring a separate React frontend or a dedicated frontend API.

### High-level architecture

```text
                  USER
                    |
                    v
             Web Browser
                    |
                    v
          Django Templates
                    |
             HTML / HTMX
                    |
                    v
              Django Views
                    |
        +-----------+-----------+
        |           |           |
        v           v           v
       CRM       Workforce   Documents
      Module      Module      Module
        |           |           |
        +-----------+-----------+
                    |
                    v
                Django ORM
                    |
             +------+------+
             |             |
             v             v
           SQLite      PostgreSQL
```

### Background processing

```text
        Uploaded Bill
              |
              v
        Document Storage
              |
              v
        OCR Processing Queue
              |
              v
          RapidOCR
              |
              v
      Extracted Text Results
              |
              v
       Manual Verification
```

---

# 📂 Project Structure

```text
PropNexus/
│
├── config/
│   ├── __init__.py
│   ├── settings.py
│   ├── urls.py
│   ├── asgi.py
│   └── wsgi.py
│
├── crm/
│   ├── migrations/
│   ├── management/
│   │   └── commands/
│   │       ├── expire_reservations.py
│   │       ├── process_ocr.py
│   │       ├── snapshot_crm.py
│   │       └── restore_crm.py
│   │
│   ├── accounts.py
│   ├── admin.py
│   ├── apps.py
│   ├── audit_log.py
│   ├── documents.py
│   ├── forms.py
│   ├── models.py
│   ├── reports.py
│   ├── reservations.py
│   ├── security.py
│   ├── setup.py
│   ├── views.py
│   ├── workforce.py
│   ├── tests.py
│   └── test_races.py
│
├── templates/
│   ├── admin/
│   ├── dashboard.html
│   ├── inventory.html
│   ├── leads.html
│   ├── bookings.html
│   ├── attendance.html
│   ├── payroll.html
│   ├── bills.html
│   └── ...
│
├── static/
│   ├── app.css
│   ├── app.js
│   ├── htmx.min.js
│   ├── setup.css
│   ├── setup.js
│   └── theme.js
│
├── assets/
│   └── styles.css
│
├── backups/
│
├── manage.py
├── run_local.py
├── requirements.txt
├── package.json
├── package-lock.json
└── README.md
```

---

# ⚙️ Installation and Setup

This section explains how to set up PropNexus from a fresh repository checkout.

## 1. Prerequisites

Install the following tools before starting.

| Requirement | Version |
|---|---|
| Python | 3.13 |
| Node.js | Compatible with the installed Tailwind CSS toolchain |
| npm | Included with Node.js |
| Git | Latest stable version |
| Database | SQLite by default; PostgreSQL optional |

Verify the installations:

```powershell
python --version
node --version
npm --version
git --version
```

The application uses SQLite by default for local development, so a separate database server is not required.

## 2. Clone the Repository

```powershell
git clone https://github.com/your-username/PropNexus.git

cd PropNexus
```

Replace the repository URL with the actual repository address.

## 3. Create a Python Virtual Environment

A virtual environment keeps project dependencies isolated from other Python applications.

```powershell
python -m venv .venv
```

Activate it:

```powershell
.\.venv\Scripts\Activate.ps1
```

If PowerShell blocks script execution for the current session, use:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

Then activate the environment again.

## 4. Upgrade pip

```powershell
python -m pip install --upgrade pip
```

## 5. Install Python Dependencies

Install the packages specified in `requirements.txt`.

```powershell
pip install -r requirements.txt
```

The backend dependencies include:

- Django
- django-axes
- django-otp
- dj-database-url
- psycopg
- Pillow
- PyMuPDF
- pypdf
- RapidOCR
- ONNX Runtime
- WhiteNoise

## 6. Install Frontend Build Dependencies

PropNexus uses Tailwind CSS CLI and HTMX.

Install the Node.js dependencies:

```powershell
npm ci
```

This installs the exact dependency versions recorded in `package-lock.json`.

## 7. Build Frontend Assets

Run:

```powershell
npm run build
```

This command:

1. Compiles Tailwind CSS from `assets/styles.css`.
2. Generates the minified stylesheet at `static/app.css`.
3. Copies the HTMX distribution file into `static/htmx.min.js`.

The build output is used by Django templates.

**Run this command again whenever you modify the Tailwind source stylesheet or update the HTMX dependency.**

## 8. Apply Database Migrations

```powershell
python manage.py migrate
```

This creates the required database tables.

By default, the local configuration uses SQLite and creates:

```text
db.sqlite3
```

The database is local to your installation.

## 9. Create the First Administrator

Create an administrator account:

```powershell
python manage.py createsuperuser
```

Follow the prompts to configure:

- Username
- Email address
- Password

The initial administrator belongs to the database created on this machine.

## 10. Collect Static Files

```powershell
python manage.py collectstatic --noinput
```

This gathers static assets into the configured `STATIC_ROOT`.

## 11. Start PropNexus

Run:

```powershell
python run_local.py
```

The local launcher:

- Applies database migrations.
- Starts the OCR processing thread.
- Checks for expired reservations.
- Creates a daily backup if one does not already exist.
- Starts the Django development server.

Open the application:

**http://127.0.0.1:8000/**

Use `Ctrl + C` in the terminal to stop the application.

---

# 🔑 Environment Configuration

PropNexus uses environment variables to control its runtime configuration.

The following variables are read by `config/settings.py`.

| Variable | Purpose | Default |
|---|---|---|
| `SECRET_KEY` | Django cryptographic signing key | Generated locally |
| `CRM_PRODUCTION` | Enables production configuration | `0` |
| `CRM_DEBUG` | Enables Django debug mode outside production | `0` |
| `CRM_HOSTS` | Allowed hostnames | localhost addresses |
| `CRM_TIME_ZONE` | Application timezone | `Asia/Kolkata` |
| `DATABASE_URL` | Database connection URI | Local SQLite |
| `CRM_MEDIA_ROOT` | Private document storage directory | `private/` |

### Local development

PowerShell example:

```powershell
$env:CRM_DEBUG = "1"
$env:CRM_PRODUCTION = "0"
$env:CRM_HOSTS = "localhost,127.0.0.1,[::1]"
$env:CRM_TIME_ZONE = "Asia/Kolkata"
```

The local application can generate a secret key automatically and store it in `.secret`.

You do not need to manually configure a production secret key for ordinary local development.

### Production configuration

A hosted deployment must provide:

```text
SECRET_KEY=<strong-random-secret>
CRM_PRODUCTION=1
CRM_HOSTS=your-domain.com,www.your-domain.com
CRM_TIME_ZONE=Asia/Kolkata
DATABASE_URL=<postgresql-connection-uri>
CRM_MEDIA_ROOT=<persistent-private-storage-path>
```

Do not commit production credentials, private documents, database files or backup archives to GitHub.

---

# 🚀 Running the Application

## Local development

Activate the virtual environment:

```powershell
.\.venv\Scripts\Activate.ps1
```

Start the application:

```powershell
python run_local.py
```

Open:

```text
http://127.0.0.1:8000/
```

### Login entry points

| User type | URL |
|---|---|
| General login | `/login/` |
| Administrator | `/login/admin/` |
| Sales | `/login/sales/` |
| Accounts | `/login/accounts/` |
| Attendance | `/login/attendance/` |

Employee permissions determine the modules and operations available after login.

---

# 🧭 Initial Application Setup

After creating the first administrator, complete the following configuration steps.

## 1. Configure the administrator account

- Sign in as the administrator.
- Change the initial password if required.
- Enroll an authenticator.
- Assign a recovery administrator before relying on MFA.

## 2. Create a real estate project

Under Setup:

1. Create a project.
2. Configure its unique project code.
3. Set working weekdays.
4. Configure the closing time.
5. Add project holidays.
6. Configure required booking document names.

## 3. Configure property inventory

Complete the property hierarchy:

```text
Project
  └── Site
       └── Tower
            └── Floor
                 └── Units
```

Add individual units through Inventory or use the UTF-8 CSV importer.

## 4. Create employee accounts

Under Setup → Employees:

- Create employee accounts.
- Assign employee roles.
- Select accessible projects or sites.
- Configure permissions.
- Assign team access where applicable.

Whole-project access covers every site belonging to that project.

## 5. Configure payroll policies

Under Setup → Payroll Policies:

- Configure compensation models.
- Define working schedules.
- Configure grace periods.
- Set overtime multipliers.
- Configure late and early deductions.
- Set effective dates for policy changes.

Enable attendance for the relevant employees.

## 6. Configure bill categories

Under Setup → Bill Categories:

- Create bill categories.
- Define custom metadata fields.
- Configure the fields required for different document types.

Example field definitions:

```text
Invoice Number = text
Amount = number
Invoice Date = date
Vendor = text
```

The application also supports project-specific flat attributes.

---

# 🔄 Core Business Workflows

## Customer to Booking Workflow

```text
Customer Enquiry
       |
       v
    Lead Created
       |
       v
  Employee Assigned
       |
       v
  Follow-up Activities
       |
       v
   Site Visit
       |
       v
 Property Selection
       |
       v
 Reservation Request
       |
       v
 Approval Workflow
       |
       v
  Booking Management
       |
       v
   Sales Milestone
```

## Attendance to Payroll Workflow

```text
Employee
    |
    v
Attendance Submission
    |
    +---- Photograph
    |
    +---- Location
    |
    v
Attendance Review
    |
    v
Approval / Rejection
    |
    v
Approved Attendance
    |
    v
Payroll Calculation
    |
    v
Payroll Report
```

## Bill Processing Workflow

```text
Bill Upload
     |
     v
Document Storage
     |
     v
OCR Request
     |
     v
OCR Processing
     |
     v
Extracted Text
     |
     v
Manual Verification
```

---

# 🗄️ Database Configuration

PropNexus supports SQLite and PostgreSQL.

## SQLite

SQLite is the default database for local development.

No separate database installation is required.

The default database file is:

```text
db.sqlite3
```

## PostgreSQL

For hosted deployments, PostgreSQL can be configured through `DATABASE_URL`.

Example format:

```text
postgresql://username:password@host:5432/database_name
```

Set the environment variable before starting Django:

```powershell
$env:DATABASE_URL = "postgresql://username:password@host:5432/database_name"
```

Use credentials supplied by your PostgreSQL provider.

### Migrating from SQLite to PostgreSQL

Changing the database URL does not automatically transfer existing data.

A safe migration should include:

1. Pause application writes.
2. Create a fresh backup archive.
3. Configure a new PostgreSQL database.
4. Configure an empty persistent media directory.
5. Apply migrations.
6. Restore the CRM archive.
7. Verify records, permissions and documents.
8. Resume application access.

See the Backup and Recovery section.

---

# ⚙️ Background Processing

The local launcher starts background threads for recurring tasks.

## Reservation expiry

Command:

```powershell
python manage.py expire_reservations
```

Processes expired reservations.

The local launcher checks this task periodically.

## OCR processing

Command:

```powershell
python manage.py process_ocr
```

Processes queued document extraction requests.

The local launcher checks the OCR queue periodically.

## Database snapshots

Command:

```powershell
python manage.py snapshot_crm
```

Creates a backup archive.

The local launcher creates a daily archive while running.

For hosted deployments, these management commands should be scheduled independently.

---

# 🧪 Testing

PropNexus includes Django automated tests.

Run the full test suite:

```powershell
python manage.py test
```

Run Django configuration checks:

```powershell
python manage.py check
```

Run production deployment checks:

```powershell
python manage.py check --deploy
```

The production check should be executed with the actual production environment configured.

### Test database

When SQLite is used, the test configuration uses a separate database file:

```text
.test.sqlite3
```

PostgreSQL testing requires permission to create a disposable test database.

---

# 💾 Backup and Recovery

PropNexus includes management commands for creating and restoring CRM backups.

## Create a backup

```powershell
python manage.py snapshot_crm
```

The generated ZIP archive contains CRM records and associated files.

These archives contain sensitive information, including account hashes and authenticator secrets.

Store backups securely.

## Restore a backup

```powershell
python manage.py restore_crm "backups\your-backup-file.zip"
```

Before restoring:

- Confirm the target database.
- Confirm the media directory.
- Protect existing data.
- Use a controlled environment.
- Verify the restored records and original files.

Sessions, login throttling records and Django admin history are environment-local.

---

# 🌐 Production Deployment

PropNexus can be hosted using a production WSGI or ASGI application server.

The included `run_local.py` launcher is intended for local development, not production hosting.

### Production requirements

Before deployment:

- Configure PostgreSQL.
- Provide a strong `SECRET_KEY`.
- Set `CRM_PRODUCTION=1`.
- Configure `CRM_HOSTS`.
- Enable HTTPS.
- Configure persistent private media storage.
- Configure static file serving.
- Schedule reservation expiry processing.
- Schedule OCR processing.
- Schedule regular database backups.
- Review the HSTS configuration.
- Run `manage.py check --deploy`.

### Private media storage

Uploaded documents are stored under `CRM_MEDIA_ROOT`.

The default location is:

```text
private/
```

Hosted environments must provide persistent storage for these documents.

Do not expose the private media directory as a public static directory.

### Background task scheduling

Schedule the following commands independently:

```bash
python manage.py expire_reservations
python manage.py process_ocr
python manage.py snapshot_crm
```

Configure suitable execution intervals and failure monitoring.

---

# 📐 Business Rules and Assumptions

The application includes several default operational assumptions.

| Setting | Default |
|---|---|
| Timezone | Asia/Kolkata |
| Currency | INR |
| Default working days | Monday–Friday |
| Default closing time | 18:00 |
| Default sales hold | 24 hours |
| OCR processing limit | 5 pages per request |

Projects can override their working calendars and reservation periods.

### Payroll assumptions

- Monthly compensation uses the applicable monthly rate divided by scheduled working days.
- Hourly compensation uses approved minutes up to the shift length.
- Half days count at most half a shift.
- Overtime requires approved minutes and uses the configured multiplier.
- Late arrival and early departure deductions are configurable.

Payroll policies should be reviewed with business management before using calculations for actual salary payments.

### Attendance assumptions

- Attendance captures a live photograph and location.
- Administrators review attendance submissions.
- Browser-based GPS does not guarantee location authenticity.
- Camera and GPS access on mobile browsers requires HTTPS.

### Current scope limitations

The initial application scope defers:

- Automated business notifications.
- Payment execution.
- General ledger functionality.
- Construction stock management.
- External lead integrations.
- Public registration.
- Face recognition.

---

# 🔒 Security Considerations

PropNexus uses several Django security mechanisms.

- Django authentication.
- Custom employee user model.
- Role-based permissions.
- Project and site-level access restrictions.
- Django Axes login attempt protection.
- TOTP-based multi-factor authentication.
- Session security settings.
- CSRF protection.
- HTTPS-related production settings.
- Audit logging.
- Controlled document access.

Production deployments should additionally review:

- Secret management.
- Database permissions.
- File storage permissions.
- Backup encryption.
- Access recovery procedures.
- HTTPS and HSTS configuration.

---

# 🗺️ Future Improvements

Potential areas for further development:

- Automated business notifications.
- External lead management integrations.
- Advanced financial reporting.
- Payment gateway integrations.
- Enhanced analytics dashboards.
- Additional document verification workflows.
- Extended mobile experience.
- More advanced operational automation.

These are possible future enhancements, not claims about currently implemented functionality.

---

# 👨‍💻 Developer

<div align="center">

## Rhutik Bhoir

Full-Stack Developer | Python & Django

Interested in building practical software systems, backend architecture, automation and business applications.

<br>

[![GitHub](https://img.shields.io/badge/GitHub-rhutik123-181717?style=for-the-badge&logo=github)](https://github.com/rhutik123)

</div>

---

<div align="center">

### PropNexus

**Bringing real estate operations together in one platform.**

Built with Python and Django.

</div>
