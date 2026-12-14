# CRM implementation log

## 1 · Workspace
- Initialized a local Git repository for the Django, HTMX and Tailwind application.
- Target SQLite locally with a DATABASE_URL option for PostgreSQL. Keep credentials, database, uploads and backups outside Git.
- Build order: access and project structure, sales and reservations, attendance and payroll, bill storage, reports and verification.
- Planning assumptions: India time and INR, 18:00 working-day close, configurable working days. Sales holds end on submission and admin review expires at close of the next working day. Sample screen data is for tests only.
- Open management decisions include payroll formulas, data retention, mandatory documents, sold milestone and deployment infrastructure.

## Add portable data model and access controls
SQLite migrated. Local admin created. Added versioned policies, account permissions, MFA enrollment, login throttling and database uniqueness for active reservations. Web routes and UI pending.

## Implement scoped lead and reservation workflows
Added enquiry and customer handling, follow-ups, imports, pricing visibility, loan tracking, locked flat transitions and automatic expiry on access. Scheduled expiry command available. Routes, rendering and tests pending.

## Add private documents and workforce workflows
Stored originals separately from optional OCR. Implemented attendance capture and review, effective-dated policy calculation, frozen payroll inputs and reopening. Draft business defaults need management validation. UI and tests pending.

## Connect Django and HTMX workspaces with compiled Tailwind assets
Dashboards, reports, camera capture and workflow screens integrated. Twelve authenticated pages responded HTTP 200. Deployment settings check, pip check and direct dependency audit passed. Full flow testing next.

## Verify core flows and add local backup and restore
Eight Django tests passed. Chrome validated admin sign-in, project/site/tower/floor creation, inventory, enquiry, reservation, approval and employee creation on a disposable instance. Checked nine pages at 375px. Tested portable backup restore in fresh SQLite. Added local launcher, daily backups, per-minute expiry and granular access flags. Debug mode defaults off.

## Complete cross-project reporting, review queues and reservation safeguards
Saved filters, role-specific admin metrics, customer activity across permitted sites, loan history, countdown and bulk attendance decisions. 13 tests on SQLite including two concurrent reservation attempts. Tested OCR with generated invoice text. Verified PostgreSQL 18 migration and restore with the earlier 12-test suite.

## Finish customer linking, file validation and operational handoff
Final local verification
- 13 tests passed on SQLite and temporary PostgreSQL 18, including a real two-connection hold race. Restored the current SQLite archive to an empty PostgreSQL instance.
- Chrome checked login, account setup, project through confirmed booking, simulated webcam and GPS check-in/out, bulk review and bill upload. Real employee phones and production HTTPS remain unverified.
- Django deployment check passed against production-mode settings. Installed Python and npm dependency audits found no known vulnerabilities. These checks cover specific controls and cannot certify every deployment.
- Local instance running at http://127.0.0.1:8000/login/admin/ with no sample business records. See README.md for defaults, daily backups, restore, and rollout details.
- Management decisions remain for actual payroll rules, holiday calendars, required booking files, retention and recovery administrators. OCR provides reviewable text, limited to five pages. Map evidence opens through an external map link.

## Rename CRM to PropNexus and preserve workflow context
Added light, dark and system modes, matching setup preferences, backwards-compatible backup reads, dedicated attendance login, optional loan labels, and form recovery for review, booking and payroll. Existing 13 tests passed. Backup administrator assignment remains with the owner.

## Add scoped delegation, company settings, flat attributes and audit improvements
Implemented company configuration, scoped approval and HR access, project holiday pay, audited corrections, lockouts, filtered PDF and CSV reports and optional queued OCR. Tested existing suite against pending migration. Additional regression and browser verification in progress.

## Verify PropNexus audit fixes and restrict delegated access
22 tests passed on file-backed SQLite and a temporary PostgreSQL 18 instance. Verified old and renamed archives restore 139 records, including original file references. Chrome checked dark mode persistence, mobile widths, PDF download, loan display, HTMX flat fields and failed submission recovery using a restored copy. Live SQLite migrated after a backup. Confirmed existing MFA and kept backup administrator assignment with the owner. Delegated approvers receive pending bookings for assigned sites while loan and export scope remain separate.

## Soften dark mode and group role-aware navigation by task
Added a charcoal theme, grouped sidebar with section highlights and parent links, clearer settings and account menus. Verified with 22 Django tests and isolated Chrome checks for the dashboard, account dismissal, settings navigation and theme switching.

## Adapt navigation, filters and CRM forms to mobile screens
Added a modal drawer, touch-friendly actions, responsive dashboard cards and collapsible filters. Clearing inventory filters preserves the selected lead. Checked 18 screens across six Chrome viewport widths from 320 to 1360 px with an isolated database, including detail navigation and HTMX searches. All 22 Django tests passed.

## Keep report data out of the navigation sidebar
Separated sidebar groups from report sections to fix the missing links on Reports. Regression test passed for administrator, sales and accounts users with valid and invalid dates.

## Refresh PropNexus themes, dashboards and interactive reports
Added a brand mark, account avatar, light, dark and system buttons, dashboard icons, report totals, comparison bars, date presets and grouped exports. Verified the PDF download, date validation, menu behavior and theme switching in isolated Chrome. Checked 18 screens at six widths, fixed narrow date fields and ran all 23 Django tests successfully.

## Modernize sales lists and detail pages across desktop and mobile
Updated Leads, Flat inventory and Bookings with consistent search, scoped status counts, saved views, responsive cards, deadlines and clearer record details. All 25 Django tests passed. Verified both themes on six list and detail pages in Chrome at eight widths from 320 to 1360 px, including saved searches, status tabs and lead matching after clearing filters.

## Refresh attendance, daily reviews and payroll for both themes and mobile
Added shift and punch cards, camera close controls, compact attendance review filters, evidence panels and eligible bulk selection. Added a permission-scoped monthly payroll roster, total breakdown and outstanding-day filter. All 27 Django tests passed. Checked light and dark themes at seven widths from 320 to 1360 px using Chrome and a temporary database, including simulated camera and location capture, single and bulk decisions, and draft calculation.

## Modernize bills, company settings and read-only audit history
Refreshed bill lists, uploads and version details, grouped settings and access forms, and added an admin-only audit viewer with pagination, filters and before/after comparisons. All 30 Django tests passed. Verified light and dark modes at seven Chrome widths from 320 to 1360 px and tested uploads, archiving, restore, audit comparisons and category creation in an isolated database.

## Modernize sign-in, password changes and authenticator setup
Added an illustrated workspace selector, accessible password reveal controls, dedicated password and lockout screens, and distinct enrollment, verification and verified-session views. Setup supports QR and manual key entry. All 32 Django tests passed. Checked both themes in Chrome at seven widths from 320 to 1360 px using temporary accounts, including enrollment, code reuse rejection and required password changes.

## Modernize advanced administration with searchable tools and responsive forms
Grouped 14 permission-aware tools, added shared theme controls, improved employee fieldsets and added search and filters for property and payroll lists. Mobile tables use labeled cards and collapsible sorting and filters. All 34 Django tests passed. Checked 24 administration links and related pages at seven Chrome widths in isolated tests, including form validation, creation, updates, property assignment controls and change history.
