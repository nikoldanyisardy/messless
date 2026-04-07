# 🏠 MessLess

**Shared living, made simple.** A mobile-first PWA for student flatmates in Spain — manage chores, split expenses, and book professional cleaners together.

---

## Quick Start

```bash
# 1. Navigate to project folder
cd MessLess

# 2. Install dependencies (only needed once)
pip install -r requirements.txt

# 3. Seed the database with demo data (only needed once)
python3 seed.py

# 4. Start the server
python3 server.py
```

Then open **http://localhost:8000** in your browser.
Best experienced in **Chrome mobile emulation** (DevTools → Toggle device toolbar) or on an actual phone.

---

## Requirements

- **Python 3.10+**
- Install dependencies with: `pip install -r requirements.txt`
  - `tornado` — async web framework
  - `PyJWT` — JWT authentication tokens
  - `bcrypt` — password hashing

No npm, no build step, no Docker — pure Python + Vanilla JS.

> **If `pip install` installs to the wrong Python**, use:
> `python3 -m pip install -r requirements.txt`
> then run with `python3 server.py`

---

## Demo Accounts

| Email | Password | Role |
|---|---|---|
| ana@example.com | password123 | Roommate |
| carlos@example.com | password123 | Roommate |
| sofia@example.com | password123 | Roommate |
| maria@example.com | password123 | Cleaner |

Demo flat: **Calle Mayor 15** in Madrid (Ana, Carlos, and Sofía are members)

Invite token: `demo-invite-2024`

---

## Architecture

```
MessLess/
├── server.py        # Tornado web server — all API routes + static serving
├── database.py      # SQLite schema + connection helper
├── auth.py          # JWT tokens + bcrypt password hashing
├── pricing.py       # Cleaning price calculation logic
├── seed.py          # Demo data seed script
├── static/
│   ├── index.html   # Single-page app shell
│   ├── app.js       # All frontend logic (vanilla JS SPA)
│   ├── styles.css   # Mobile-first CSS
│   ├── manifest.json # PWA manifest
│   ├── sw.js        # Service worker (offline shell caching)
│   └── icon-*.png   # PWA icons
└── messless.db      # SQLite database (created on first run)
```

**Stack:** Python Tornado + SQLite + Vanilla JS (no build step needed)

---

## Features

### For Roommates
- ✅ **Auth** — Register/login with email + password (JWT-based)
- 🏠 **Flat management** — Create a flat, generate invite links, roommates join
- 📋 **Chore management** — Create chores with due dates, assignments, recurrence (Daily/Weekly/Monthly), mark complete
- 💰 **Expense splitting** — Add expenses, auto-split equally, view balances, record settlements
- 🧹 **Booking cleaners** — Book with real-time price quote, auto-matches cleaner by city

### For Cleaners
- 👤 **Cleaner profile** — Bio, city, experience, languages
- 🔍 **Available jobs** — Browse open bookings in their city
- ✅ **Accept/complete jobs** — First to accept gets the booking
- ⭐ **Ratings** — Roommates rate after completion
- 💶 **Earnings summary** — Total and monthly breakdown

---

## API Routes

### Auth
- `POST /api/auth/register` — Create account
- `POST /api/auth/login` — Get JWT token
- `GET  /api/auth/me` — Get current user + flat info

### Flat
- `GET  /api/flat` — Get current user's flat
- `POST /api/flat` — Create a flat
- `POST /api/flat/:id/invite` — Generate invite link
- `GET  /api/join/:token` — Preview invite
- `POST /api/join/:token` — Join flat via invite

### Chores
- `GET  /api/flat/:id/chores` — List chores
- `POST /api/flat/:id/chores` — Create chore
- `PATCH /api/flat/:id/chores/:cid` — Update/complete chore (auto-generates next occurrence for recurring)
- `DELETE /api/flat/:id/chores/:cid` — Delete chore

### Expenses
- `GET  /api/flat/:id/expenses` — List expenses
- `POST /api/flat/:id/expenses` — Add expense
- `DELETE /api/flat/:id/expenses/:eid` — Delete expense
- `GET  /api/flat/:id/balances` — Compute balances + suggested settlements
- `POST /api/flat/:id/payments` — Record a payment (mock)

### Cleaning
- `GET  /api/flat/:id/cleaning` — List bookings
- `POST /api/flat/:id/cleaning` — Create booking
- `GET  /api/flat/:id/cleaning/:bid` — Booking detail
- `PATCH /api/flat/:id/cleaning/:bid` — Update booking status
- `POST /api/flat/:id/cleaning/:bid/review` — Submit review
- `POST /api/cleaning/price` — Calculate price quote

### Cleaner Portal
- `GET  /api/cleaner/profile` — Get profile
- `POST /api/cleaner/profile` — Create/update profile
- `GET  /api/cleaner/jobs` — Available jobs in cleaner's city
- `GET  /api/cleaner/my-jobs` — Accepted/completed jobs
- `POST /api/cleaner/jobs/:id/accept` — Accept a job
- `POST /api/cleaner/jobs/:id/complete` — Mark job complete
- `GET  /api/cleaner/earnings` — Earnings summary

---

## Pricing Formula

| Service | Base Price |
|---|---|
| Standard clean | €30 |
| Deep clean | €50 |
| Kitchen clean | €25 |
| Bathroom clean | €25 |

**Extras:**
- +€5 per additional room (beyond 1)
- +€5 per additional bathroom (beyond 1)
- +€15 same-day emergency surcharge

**Example:** Deep clean, 3 rooms, 2 bathrooms = €50 + €10 (2 extra rooms) + €5 (1 extra bath) = **€65 total**

Cost is split equally among all flat members.

---

## Cleaner Matching Logic

Cleaners are matched to bookings by **city**. When a booking is created:
1. Status is set to `REQUESTED`
2. Any cleaner with `base_city` matching the flat's `city` can see the job in their "Available Jobs" feed
3. The **first cleaner to accept** gets assigned (`status → ACCEPTED`)
4. After the job is done, the cleaner marks it `COMPLETED`
5. Roommates can then submit reviews (1–5 stars)

---

## PWA Installation

On mobile (Chrome/Safari):
- **Android:** Chrome → Menu → "Add to Home Screen"
- **iPhone:** Safari → Share → "Add to Home Screen"

The app works offline for the UI shell. API calls require network.

---

## Environment Variables

Create a `.env` file (optional — defaults work for dev):

```
DB_PATH=messless.db
SECRET_KEY=your-secret-key-here
PORT=8000
```

Or set via shell:
```bash
export SECRET_KEY="your-secret" PORT=8000 && python3 server.py
```

---

## Reseed Database

```bash
python3 seed.py --reset
```

---

## Notes

- **Payments** are mock/recorded — no real Stripe integration (easily addable)
- **Notifications** are in-app (badge counts, toast messages) — no push notifications
- **Balance computation** is real-time from open expenses + completed payments
- The app mentions **Bizum** (Spain's popular P2P payment app) as a suggested payment method in the profile page
- Spanish cities pre-loaded: Madrid, Barcelona, Valencia, Sevilla, Málaga, Bilbao, Zaragoza, Alicante, Granada, Segovia, Other
