# AureliaStay — Multi-Hotel Booking & Management Platform

**ADDIS ABABA SCIENCE AND TECHNOLOGY UNIVERSITY**  
**COLLEGE OF ENGINEERING**  
**PROJECT TITLE:** DESIGN AND DEVELOPMENT OF A MULTI-HOTEL BOOKING AND MANAGEMENT PLATFORM  
**GROUP 7**

## Group Members

| No. | Name | ID |
| :-: | :--- | :--- |
| 1 | BASLIEL MESFIN AMARE | ETS0200/15 |
| 2 | BEAMLAK DEREJE MANDEFRO | ETS0204/15 |
| 3 | BETELHEM WONDALE | ETS0261/15 |
| 4 | BEIMNET MELESE KEBEDE | ETS0219/15 |

---

## Overview
**AureliaStay** is a **Multi-Hotel Booking and Management Platform** built with **React + TypeScript + Tailwind CSS** on the frontend and **Django + Django REST Framework + PostgreSQL/SQLite** on the backend, engineered with defense-in-depth security controls.

## Technology Stack
- **Frontend:** React 19, TypeScript, Vite, Tailwind CSS, Lucide Icons
- **Backend:** Django 5.2, Django REST Framework, SimpleJWT, Argon2-CFFI, Cryptography (Fernet), PyOTP, Pillow, NH3
- **Database:** PostgreSQL (`psycopg[binary]`) for production, with zero-config SQLite fallback for local development & automated testing

## Security Controls Implemented
1. **Access Control & Authentication (RBAC + SoD):**
   - 6 hierarchical roles (`SUPER_ADMIN`, `HOTEL_ADMIN`, `HOTEL_MANAGER`, `RECEPTIONIST`, `HOTEL_STAFF`, `CUSTOMER`) with 17 granular permissions.
   - Strict **multi-hotel data isolation**: hotel staff/admins can only access or mutate data belonging to their assigned hotel; cross-hotel attempts are blocked (`403`) and generate `AuditLog` + `SecurityAlert` records.
   - **Dynamic Role Change Requests with Separation of Duties (SoD):** Requesters and target users are blocked from approving their own role change requests.
   - **Periodic Role Access Reviews:** Quarterly review workflow to confirm or revoke stale access.
2. **Registration, Passwords & Session Security:**
   - Server-signed HMAC CAPTCHA challenge on registration + email verification token before account activation.
   - **Argon2id** primary password hashing (`Argon2PasswordHasher`).
   - 12+ character password policy with complexity and breached/common password checks.
   - **Brute-force lockout:** 5 failed login attempts lock the account for 15 minutes and trigger a `HIGH` severity `SecurityAlert`.
   - **HttpOnly JWT Cookies + Refresh Token Rotation + Blacklisting** (no sensitive tokens in `localStorage`), CSRF token enforcement on all unsafe requests, and **30-minute idle session timeout** (`UserSession`).
   - **TOTP Multi-Factor Authentication (MFA):** QR code enrollment, 8 single-use hashed backup codes, and WebAuthn/biometric passkey enrollment support.
3. **Audit Trails, SIEM & Encrypted Backups:**
   - **Tamper-evident, append-only `AuditLog`** with SHA-256 cryptographic hash chaining (`previous_hash` -> `record_hash`) and Fernet-encrypted detail payloads.
   - **Hash-chain integrity verification** endpoint (`/api/security/audit-logs/verify-chain/`).
   - **Encrypted immutable backups:** Fernet-encrypted snapshots in `backend/backups/` with SHA-256 checksums and live **restore verification testing**.
4. **Application & Data Security:**
   - Server-side input validation & HTML sanitization (`nh3`), ORM parameterized queries, Pillow + extension allow-list image upload validation, Fernet-encrypted PII (`guest_id_number_encrypted`, `mfa_secret_encrypted`), security headers middleware (CSP, HSTS, X-Frame-Options, X-Content-Type-Options, Referrer-Policy), and generic safe error handling.

## Running Locally

### 1. Backend (Django + DRF)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_data
python manage.py runserver 8000
```
To use **PostgreSQL**, copy `backend/.env.example` to `backend/.env`, set `DB_ENGINE=postgresql` and your PostgreSQL credentials, then run `migrate` and `seed_data`.

### 2. Frontend (React + Vite + Tailwind CSS)
```powershell
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`.

### 3. Automated Security & Functional Tests
```powershell
cd backend
python manage.py test accounts
```

## Demo Accounts (Seeded)
| Role | Email | Password |
| :--- | :--- | :--- |
| **Super Administrator** | `superadmin@aureliastay.com` | `SuperAdmin!2026#` |
| **Hotel General Admin (Grand Aurelia)** | `admin.aurelia@aureliastay.com` | `HotelAdmin!2026#` |
| **Hotel Manager (Grand Aurelia)** | `manager.aurelia@aureliastay.com` | `Manager!2026#` |
| **Receptionist (Grand Aurelia)** | `desk.aurelia@aureliastay.com` | `Reception!2026#` |
| **Hotel Staff (Grand Aurelia)** | `staff.aurelia@aureliastay.com` | `StaffMember!2026#` |
| **Hotel General Admin (Azure Cliff)** | `admin.azure@aureliastay.com` | `HotelAdmin!2026#` |
| **Customer / Guest** | `guest@aureliastay.com` | `CustomerGuest!2026#` |
