#!/usr/bin/env python3
"""
MessLess — Tornado Web Server
Run:  python3 server.py
"""

import json
import os
import uuid
import tornado.ioloop
import tornado.web
import tornado.escape
from datetime import datetime, timedelta, date

from database import get_db, init_db, row_to_dict, rows_to_list
from auth import (
    hash_password, verify_password, create_token,
    decode_token, get_token_from_request, new_id
)
from pricing import calculate_price, price_breakdown

PORT = int(os.environ.get("PORT", 8000))

SPANISH_CITIES = [
    "Madrid", "Barcelona", "Valencia", "Sevilla",
    "Málaga", "Bilbao", "Zaragoza", "Alicante",
    "Granada", "Segovia", "Other"
]

# ─────────────────────────────────────────────
# Base Handler
# ─────────────────────────────────────────────

class BaseHandler(tornado.web.RequestHandler):
    def set_default_headers(self):
        self.set_header("Content-Type", "application/json; charset=UTF-8")
        self.set_header("Access-Control-Allow-Origin", "*")
        self.set_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.set_header("Access-Control-Allow-Methods", "GET, POST, PUT, PATCH, DELETE, OPTIONS")

    def options(self, *args, **kwargs):
        self.set_status(204)
        self.finish()

    def json(self, data, status=200):
        self.set_status(status)
        self.write(json.dumps(data, default=str))
        self.finish()

    def error(self, message, status=400):
        self.set_status(status)
        self.write(json.dumps({"error": message}))
        self.finish()

    def body(self):
        try:
            return json.loads(self.request.body or "{}")
        except Exception:
            return {}

    def current_user_data(self):
        token = get_token_from_request(self)
        if not token:
            return None
        return decode_token(token)

    def require_auth(self):
        user = self.current_user_data()
        if not user:
            self.error("Unauthorized", 401)
            return None
        return user

    def require_flat_member(self, flat_id):
        user = self.require_auth()
        if not user:
            return None, None
        db = get_db()
        member = db.execute(
            "SELECT * FROM flat_members WHERE flat_id=? AND user_id=?",
            (flat_id, user["sub"])
        ).fetchone()
        db.close()
        if not member:
            self.error("Not a member of this flat", 403)
            return user, None
        return user, row_to_dict(member)


# ─────────────────────────────────────────────
# Static / SPA handler
# ─────────────────────────────────────────────

class IndexHandler(tornado.web.RequestHandler):
    def get(self, *args):
        self.set_header("Content-Type", "text/html; charset=UTF-8")
        with open(os.path.join(os.path.dirname(__file__), "static", "index.html")) as f:
            self.write(f.read())


# ─────────────────────────────────────────────
# Auth Routes
# ─────────────────────────────────────────────

class RegisterHandler(BaseHandler):
    def post(self):
        data = self.body()
        name = (data.get("name") or "").strip()
        email = (data.get("email") or "").strip().lower()
        password = data.get("password") or ""
        role = data.get("role", "ROOMMATE").upper()

        if not name or not email or not password:
            return self.error("Name, email and password are required")
        if role not in ("ROOMMATE", "CLEANER"):
            role = "ROOMMATE"
        if len(password) < 6:
            return self.error("Password must be at least 6 characters")

        db = get_db()
        existing = db.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone()
        if existing:
            db.close()
            return self.error("Email already registered")

        user_id = new_id()
        pw_hash = hash_password(password)
        db.execute(
            "INSERT INTO users (id, name, email, password_hash, role) VALUES (?,?,?,?,?)",
            (user_id, name, email, pw_hash, role)
        )
        db.commit()
        db.close()

        token = create_token(user_id, email, role)
        self.json({"token": token, "user": {"id": user_id, "name": name, "email": email, "role": role}})


class LoginHandler(BaseHandler):
    def post(self):
        data = self.body()
        email = (data.get("email") or "").strip().lower()
        password = data.get("password") or ""

        if not email or not password:
            return self.error("Email and password required")

        db = get_db()
        user = row_to_dict(db.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone())
        db.close()

        if not user or not verify_password(password, user["password_hash"]):
            return self.error("Invalid email or password", 401)

        token = create_token(user["id"], user["email"], user["role"])
        self.json({
            "token": token,
            "user": {"id": user["id"], "name": user["name"], "email": user["email"], "role": user["role"]}
        })


class MeHandler(BaseHandler):
    def get(self):
        user = self.require_auth()
        if not user:
            return
        db = get_db()
        u = row_to_dict(db.execute("SELECT id, name, email, role, created_at FROM users WHERE id=?", (user["sub"],)).fetchone())

        # Find user's flat
        flat_member = row_to_dict(db.execute(
            "SELECT fm.*, f.name as flat_name, f.city FROM flat_members fm "
            "JOIN flats f ON f.id = fm.flat_id WHERE fm.user_id=? ORDER BY fm.joined_at DESC LIMIT 1",
            (user["sub"],)
        ).fetchone())

        # Cleaner profile if role=CLEANER
        cleaner_profile = None
        if u and u.get("role") == "CLEANER":
            cleaner_profile = row_to_dict(db.execute(
                "SELECT * FROM cleaner_profiles WHERE user_id=?", (user["sub"],)
            ).fetchone())

        db.close()
        if not u:
            return self.error("User not found", 404)
        u["flat"] = flat_member
        u["cleaner_profile"] = cleaner_profile
        self.json(u)


# ─────────────────────────────────────────────
# Flat Routes
# ─────────────────────────────────────────────

class FlatHandler(BaseHandler):
    def get(self):
        user = self.require_auth()
        if not user:
            return
        db = get_db()
        flat_member = row_to_dict(db.execute(
            "SELECT * FROM flat_members WHERE user_id=? ORDER BY joined_at DESC LIMIT 1",
            (user["sub"],)
        ).fetchone())
        if not flat_member:
            db.close()
            return self.json(None)
        flat = row_to_dict(db.execute("SELECT * FROM flats WHERE id=?", (flat_member["flat_id"],)).fetchone())
        if flat:
            members_rows = db.execute(
                "SELECT fm.*, u.name, u.email, u.role FROM flat_members fm "
                "JOIN users u ON u.id = fm.user_id WHERE fm.flat_id=?",
                (flat["id"],)
            ).fetchall()
            flat["members"] = rows_to_list(members_rows)
        db.close()
        self.json(flat)

    def post(self):
        user = self.require_auth()
        if not user:
            return
        data = self.body()
        name = (data.get("name") or "").strip()
        city = (data.get("city") or "").strip()
        if not name or not city:
            return self.error("Name and city are required")

        flat_id = new_id()
        db = get_db()
        db.execute(
            "INSERT INTO flats (id, name, city, address_text, rooms_count, bathrooms_count, created_by_user_id) "
            "VALUES (?,?,?,?,?,?,?)",
            (flat_id, name, city, data.get("address_text"), data.get("rooms_count", 1),
             data.get("bathrooms_count", 1), user["sub"])
        )
        # Add creator as member
        db.execute(
            "INSERT INTO flat_members (id, flat_id, user_id) VALUES (?,?,?)",
            (new_id(), flat_id, user["sub"])
        )
        db.commit()
        flat = row_to_dict(db.execute("SELECT * FROM flats WHERE id=?", (flat_id,)).fetchone())
        db.close()
        self.json(flat, 201)


class FlatInviteHandler(BaseHandler):
    def post(self, flat_id):
        user, member = self.require_flat_member(flat_id)
        if not member:
            return
        token = str(uuid.uuid4()).replace("-", "")[:16]
        expires = (datetime.utcnow() + timedelta(days=7)).isoformat()
        invite_id = new_id()
        db = get_db()
        db.execute(
            "INSERT INTO invite_links (id, flat_id, token, expires_at, created_by_user_id) VALUES (?,?,?,?,?)",
            (invite_id, flat_id, token, expires, user["sub"])
        )
        db.commit()
        db.close()
        base_url = self.request.full_url().split("/api")[0]
        self.json({"token": token, "url": f"{base_url}/join/{token}", "expires_at": expires})

    def get(self, flat_id):
        """List all invite links for the flat."""
        user, member = self.require_flat_member(flat_id)
        if not member:
            return
        db = get_db()
        links = rows_to_list(db.execute(
            "SELECT * FROM invite_links WHERE flat_id=? ORDER BY created_at DESC",
            (flat_id,)
        ).fetchall())
        db.close()
        base_url = self.request.full_url().split("/api")[0]
        for link in links:
            link["url"] = f"{base_url}/join/{link['token']}"
        self.json(links)


class JoinFlatHandler(BaseHandler):
    def post(self, token):
        user = self.require_auth()
        if not user:
            return
        db = get_db()
        invite = row_to_dict(db.execute(
            "SELECT * FROM invite_links WHERE token=?", (token,)
        ).fetchone())
        if not invite:
            db.close()
            return self.error("Invalid invite link", 404)
        if invite["expires_at"] < datetime.utcnow().isoformat():
            db.close()
            return self.error("Invite link has expired", 410)

        existing = db.execute(
            "SELECT id FROM flat_members WHERE flat_id=? AND user_id=?",
            (invite["flat_id"], user["sub"])
        ).fetchone()
        if existing:
            db.close()
            flat = row_to_dict(db.execute("SELECT * FROM flats WHERE id=?", (invite["flat_id"],)).fetchone())
            return self.json({"message": "Already a member", "flat": flat})

        db.execute(
            "INSERT INTO flat_members (id, flat_id, user_id) VALUES (?,?,?)",
            (new_id(), invite["flat_id"], user["sub"])
        )
        db.commit()
        flat = row_to_dict(db.execute("SELECT * FROM flats WHERE id=?", (invite["flat_id"],)).fetchone())
        db.close()
        self.json({"message": "Joined successfully", "flat": flat})

    def get(self, token):
        """Preview the invite (flat name) without joining."""
        db = get_db()
        invite = row_to_dict(db.execute(
            "SELECT il.*, f.name as flat_name, f.city FROM invite_links il "
            "JOIN flats f ON f.id = il.flat_id WHERE il.token=?", (token,)
        ).fetchone())
        db.close()
        if not invite:
            return self.error("Invalid invite link", 404)
        self.json({"flat_name": invite["flat_name"], "city": invite["city"], "token": token})


# ─────────────────────────────────────────────
# Chores Routes
# ─────────────────────────────────────────────

class ChoresHandler(BaseHandler):
    def get(self, flat_id):
        user, member = self.require_flat_member(flat_id)
        if not member:
            return
        db = get_db()
        chores = rows_to_list(db.execute(
            "SELECT c.*, u.name as assigned_to_name FROM chores c "
            "LEFT JOIN users u ON u.id = c.assigned_to_user_id "
            "WHERE c.flat_id=? ORDER BY c.due_date ASC, c.created_at DESC",
            (flat_id,)
        ).fetchall())
        # Update overdue status
        today = date.today().isoformat()
        for c in chores:
            if c["status"] == "OPEN" and c["due_date"] and c["due_date"] < today:
                db.execute("UPDATE chores SET status='OVERDUE' WHERE id=?", (c["id"],))
                c["status"] = "OVERDUE"
        db.commit()
        db.close()
        self.json(chores)

    def post(self, flat_id):
        user, member = self.require_flat_member(flat_id)
        if not member:
            return
        data = self.body()
        title = (data.get("title") or "").strip()
        if not title:
            return self.error("Title required")

        chore_id = new_id()
        db = get_db()
        db.execute(
            "INSERT INTO chores (id, flat_id, title, description, assigned_to_user_id, due_date, recurrence, created_by_user_id) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (chore_id, flat_id, title, data.get("description"), data.get("assigned_to_user_id"),
             data.get("due_date"), data.get("recurrence", "NONE"), user["sub"])
        )
        db.commit()
        chore = row_to_dict(db.execute(
            "SELECT c.*, u.name as assigned_to_name FROM chores c "
            "LEFT JOIN users u ON u.id = c.assigned_to_user_id WHERE c.id=?", (chore_id,)
        ).fetchone())
        db.close()
        self.json(chore, 201)


class ChoreDetailHandler(BaseHandler):
    def get(self, flat_id, chore_id):
        user, member = self.require_flat_member(flat_id)
        if not member:
            return
        db = get_db()
        chore = row_to_dict(db.execute(
            "SELECT c.*, u.name as assigned_to_name FROM chores c "
            "LEFT JOIN users u ON u.id = c.assigned_to_user_id WHERE c.id=? AND c.flat_id=?",
            (chore_id, flat_id)
        ).fetchone())
        db.close()
        if not chore:
            return self.error("Chore not found", 404)
        self.json(chore)

    def patch(self, flat_id, chore_id):
        user, member = self.require_flat_member(flat_id)
        if not member:
            return
        data = self.body()
        db = get_db()
        chore = row_to_dict(db.execute(
            "SELECT * FROM chores WHERE id=? AND flat_id=?", (chore_id, flat_id)
        ).fetchone())
        if not chore:
            db.close()
            return self.error("Chore not found", 404)

        # Handle completion + recurrence
        new_status = data.get("status", chore["status"])
        if new_status == "DONE" and chore["recurrence"] != "NONE":
            # Create next occurrence
            old_due = chore["due_date"]
            if old_due:
                d = datetime.fromisoformat(old_due)
                rec = chore["recurrence"]
                if rec == "DAILY":
                    next_due = (d + timedelta(days=1)).date().isoformat()
                elif rec == "WEEKLY":
                    next_due = (d + timedelta(weeks=1)).date().isoformat()
                elif rec == "MONTHLY":
                    month = d.month + 1
                    year = d.year + (month - 1) // 12
                    month = (month - 1) % 12 + 1
                    next_due = d.replace(year=year, month=month).date().isoformat()
                else:
                    next_due = None
                if next_due:
                    db.execute(
                        "INSERT INTO chores (id, flat_id, title, description, assigned_to_user_id, due_date, recurrence, created_by_user_id) "
                        "VALUES (?,?,?,?,?,?,?,?)",
                        (new_id(), flat_id, chore["title"], chore["description"],
                         chore["assigned_to_user_id"], next_due, chore["recurrence"], chore["created_by_user_id"])
                    )

        fields = []
        vals = []
        for field in ["title", "description", "assigned_to_user_id", "due_date", "recurrence", "status"]:
            if field in data:
                fields.append(f"{field}=?")
                vals.append(data[field])
        if fields:
            vals.append(chore_id)
            db.execute(f"UPDATE chores SET {', '.join(fields)} WHERE id=?", vals)
            db.commit()

        updated = row_to_dict(db.execute(
            "SELECT c.*, u.name as assigned_to_name FROM chores c "
            "LEFT JOIN users u ON u.id = c.assigned_to_user_id WHERE c.id=?", (chore_id,)
        ).fetchone())
        db.close()
        self.json(updated)

    def delete(self, flat_id, chore_id):
        user, member = self.require_flat_member(flat_id)
        if not member:
            return
        db = get_db()
        db.execute("DELETE FROM chores WHERE id=? AND flat_id=?", (chore_id, flat_id))
        db.commit()
        db.close()
        self.json({"deleted": True})


# ─────────────────────────────────────────────
# Expenses Routes
# ─────────────────────────────────────────────

class ExpensesHandler(BaseHandler):
    def get(self, flat_id):
        user, member = self.require_flat_member(flat_id)
        if not member:
            return
        db = get_db()
        expenses = rows_to_list(db.execute(
            "SELECT e.*, u.name as paid_by_name FROM expenses e "
            "JOIN users u ON u.id = e.paid_by_user_id "
            "WHERE e.flat_id=? ORDER BY e.expense_date DESC, e.created_at DESC",
            (flat_id,)
        ).fetchall())
        db.close()
        self.json(expenses)

    def post(self, flat_id):
        user, member = self.require_flat_member(flat_id)
        if not member:
            return
        data = self.body()
        title = (data.get("title") or "").strip()
        amount = data.get("amount")
        paid_by = data.get("paid_by_user_id", user["sub"])

        if not title or not amount:
            return self.error("Title and amount required")
        try:
            amount = float(amount)
        except Exception:
            return self.error("Amount must be a number")

        # Get all flat members as default participants
        db = get_db()
        all_members = rows_to_list(db.execute(
            "SELECT user_id FROM flat_members WHERE flat_id=?", (flat_id,)
        ).fetchall())
        participant_ids = data.get("participant_ids") or [m["user_id"] for m in all_members]
        if isinstance(participant_ids, list):
            participant_ids_str = json.dumps(participant_ids)
        else:
            participant_ids_str = participant_ids

        expense_id = new_id()
        db.execute(
            "INSERT INTO expenses (id, flat_id, title, category, amount, paid_by_user_id, participant_ids, expense_date, created_by_user_id) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (expense_id, flat_id, title, data.get("category", "OTHER"), amount,
             paid_by, participant_ids_str, data.get("expense_date", date.today().isoformat()), user["sub"])
        )
        db.commit()
        expense = row_to_dict(db.execute(
            "SELECT e.*, u.name as paid_by_name FROM expenses e "
            "JOIN users u ON u.id = e.paid_by_user_id WHERE e.id=?", (expense_id,)
        ).fetchone())
        db.close()
        self.json(expense, 201)


class ExpenseDetailHandler(BaseHandler):
    def delete(self, flat_id, expense_id):
        user, member = self.require_flat_member(flat_id)
        if not member:
            return
        db = get_db()
        db.execute("DELETE FROM expenses WHERE id=? AND flat_id=?", (expense_id, flat_id))
        db.commit()
        db.close()
        self.json({"deleted": True})


class BalancesHandler(BaseHandler):
    def get(self, flat_id):
        user, member = self.require_flat_member(flat_id)
        if not member:
            return
        db = get_db()

        # Get all flat members
        members = rows_to_list(db.execute(
            "SELECT fm.user_id, u.name FROM flat_members fm JOIN users u ON u.id=fm.user_id WHERE fm.flat_id=?",
            (flat_id,)
        ).fetchall())

        # Get open expenses
        expenses = rows_to_list(db.execute(
            "SELECT * FROM expenses WHERE flat_id=? AND status='OPEN'", (flat_id,)
        ).fetchall())

        # Compute net balance: positive = owed TO you, negative = you owe
        balances = {m["user_id"]: {"user_id": m["user_id"], "name": m["name"], "net": 0.0} for m in members}

        for exp in expenses:
            participants = json.loads(exp["participant_ids"])
            if not participants:
                participants = [m["user_id"] for m in members]
            share = exp["amount"] / len(participants)
            payer = exp["paid_by_user_id"]
            if payer in balances:
                balances[payer]["net"] += exp["amount"]
            for pid in participants:
                if pid in balances:
                    balances[pid]["net"] -= share

        # Get completed payments this month
        month_key = datetime.utcnow().strftime("%Y-%m")
        payments = rows_to_list(db.execute(
            "SELECT * FROM payment_records WHERE flat_id=? AND status='COMPLETED'", (flat_id,)
        ).fetchall())
        for p in payments:
            if p["from_user_id"] in balances:
                balances[p["from_user_id"]]["net"] += p["amount"]
            if p["to_user_id"] in balances:
                balances[p["to_user_id"]]["net"] -= p["amount"]

        # Snapshot balances BEFORE mutation for display
        snapshot = {uid: round(info["net"], 2) for uid, info in balances.items()}

        # Compute pairwise debts on working copies so display balances are untouched
        work = {uid: info["net"] for uid, info in balances.items()}
        debtors = [(uid, name) for uid, info in balances.items() if work[uid] < -0.01
                   for name in [info["name"]]]
        # rebuild as mutable dicts
        work_balances = {uid: {"user_id": uid, "name": info["name"], "net": info["net"]}
                         for uid, info in balances.items()}
        debtors2 = [(uid, d) for uid, d in work_balances.items() if d["net"] < -0.01]
        creditors2 = [(uid, d) for uid, d in work_balances.items() if d["net"] > 0.01]
        settlements = []
        for d_id, d_info in debtors2:
            for c_id, c_info in creditors2:
                if c_info["net"] > 0.01 and d_info["net"] < -0.01:
                    amount = min(-d_info["net"], c_info["net"])
                    if amount > 0.01:
                        settlements.append({
                            "from_user_id": d_id,
                            "from_name": d_info["name"],
                            "to_user_id": c_id,
                            "to_name": c_info["name"],
                            "amount": round(amount, 2)
                        })
                        d_info["net"] += amount
                        c_info["net"] -= amount

        # Return original (unmutated) balances for display
        display_balances = [
            {"user_id": uid, "name": info["name"], "net": snapshot[uid]}
            for uid, info in balances.items()
        ]

        db.close()
        self.json({
            "balances": display_balances,
            "settlements": settlements,
            "month_key": month_key
        })


class PaymentsHandler(BaseHandler):
    def post(self, flat_id):
        user, member = self.require_flat_member(flat_id)
        if not member:
            return
        data = self.body()
        to_user_id = data.get("to_user_id")
        amount = data.get("amount")
        if not to_user_id or not amount:
            return self.error("to_user_id and amount required")

        month_key = datetime.utcnow().strftime("%Y-%m")
        payment_id = new_id()
        db = get_db()
        db.execute(
            "INSERT INTO payment_records (id, flat_id, from_user_id, to_user_id, amount, month_key, method, status) "
            "VALUES (?,?,?,?,?,?,'MOCK','COMPLETED')",
            (payment_id, flat_id, user["sub"], to_user_id, float(amount), month_key)
        )
        db.commit()
        payment = row_to_dict(db.execute("SELECT * FROM payment_records WHERE id=?", (payment_id,)).fetchone())
        db.close()
        self.json(payment, 201)


# ─────────────────────────────────────────────
# Cleaning Routes
# ─────────────────────────────────────────────

class CleaningHandler(BaseHandler):
    def get(self, flat_id):
        user, member = self.require_flat_member(flat_id)
        if not member:
            return
        db = get_db()
        bookings = rows_to_list(db.execute(
            "SELECT cb.*, u.name as created_by_name, cl.name as cleaner_name "
            "FROM cleaning_bookings cb "
            "JOIN users u ON u.id = cb.created_by_user_id "
            "LEFT JOIN users cl ON cl.id = cb.assigned_cleaner_id "
            "WHERE cb.flat_id=? ORDER BY cb.datetime_start DESC",
            (flat_id,)
        ).fetchall())
        db.close()
        self.json(bookings)

    def post(self, flat_id):
        user, member = self.require_flat_member(flat_id)
        if not member:
            return
        data = self.body()
        service_type = data.get("service_type", "STANDARD").upper()
        datetime_start = data.get("datetime_start")
        if not datetime_start:
            return self.error("datetime_start required")

        db = get_db()
        flat = row_to_dict(db.execute("SELECT * FROM flats WHERE id=?", (flat_id,)).fetchone())
        rooms = int(data.get("flat_rooms", flat["rooms_count"]))
        bathrooms = int(data.get("flat_bathrooms", flat["bathrooms_count"]))
        emergency = bool(data.get("emergency_clean", False))
        price = calculate_price(service_type, rooms, bathrooms, emergency)

        booking_id = new_id()
        db.execute(
            "INSERT INTO cleaning_bookings (id, flat_id, service_type, datetime_start, flat_rooms, flat_bathrooms, "
            "price_quote, created_by_user_id, emergency_clean) VALUES (?,?,?,?,?,?,?,?,?)",
            (booking_id, flat_id, service_type, datetime_start, rooms, bathrooms, price, user["sub"], int(emergency))
        )
        db.commit()
        booking = row_to_dict(db.execute("SELECT * FROM cleaning_bookings WHERE id=?", (booking_id,)).fetchone())
        db.close()
        self.json(booking, 201)


class CleaningDetailHandler(BaseHandler):
    def get(self, flat_id, booking_id):
        user, member = self.require_flat_member(flat_id)
        if not member:
            return
        db = get_db()
        booking = row_to_dict(db.execute(
            "SELECT cb.*, u.name as created_by_name, cl.name as cleaner_name "
            "FROM cleaning_bookings cb "
            "JOIN users u ON u.id = cb.created_by_user_id "
            "LEFT JOIN users cl ON cl.id = cb.assigned_cleaner_id "
            "WHERE cb.id=? AND cb.flat_id=?",
            (booking_id, flat_id)
        ).fetchone())
        if not booking:
            db.close()
            return self.error("Booking not found", 404)
        # Get reviews
        reviews = rows_to_list(db.execute(
            "SELECT r.*, u.name as reviewer_name FROM reviews r "
            "JOIN users u ON u.id = r.reviewer_user_id WHERE r.booking_id=?", (booking_id,)
        ).fetchall())
        booking["reviews"] = reviews
        db.close()
        self.json(booking)

    def patch(self, flat_id, booking_id):
        user, member = self.require_flat_member(flat_id)
        if not member:
            return
        data = self.body()
        db = get_db()
        fields = []
        vals = []
        for f in ["status"]:
            if f in data:
                fields.append(f"{f}=?")
                vals.append(data[f])
        if fields:
            vals.append(booking_id)
            db.execute(f"UPDATE cleaning_bookings SET {', '.join(fields)} WHERE id=?", vals)
            db.commit()
        booking = row_to_dict(db.execute("SELECT * FROM cleaning_bookings WHERE id=?", (booking_id,)).fetchone())
        db.close()
        self.json(booking)


class CleaningPriceHandler(BaseHandler):
    def post(self):
        user = self.require_auth()
        if not user:
            return
        data = self.body()
        service_type = data.get("service_type", "STANDARD").upper()
        rooms = int(data.get("rooms", 1))
        bathrooms = int(data.get("bathrooms", 1))
        emergency = bool(data.get("emergency", False))
        result = price_breakdown(service_type, rooms, bathrooms, emergency)
        self.json(result)


class BookingReviewHandler(BaseHandler):
    def post(self, flat_id, booking_id):
        user, member = self.require_flat_member(flat_id)
        if not member:
            return
        data = self.body()
        stars = int(data.get("stars", 0))
        if stars < 1 or stars > 5:
            return self.error("Stars must be 1-5")

        db = get_db()
        booking = row_to_dict(db.execute(
            "SELECT * FROM cleaning_bookings WHERE id=? AND flat_id=?", (booking_id, flat_id)
        ).fetchone())
        if not booking:
            db.close()
            return self.error("Booking not found", 404)
        if not booking["assigned_cleaner_id"]:
            db.close()
            return self.error("No cleaner assigned to this booking")

        review_id = new_id()
        db.execute(
            "INSERT INTO reviews (id, booking_id, flat_id, cleaner_id, reviewer_user_id, stars, comment) "
            "VALUES (?,?,?,?,?,?,?)",
            (review_id, booking_id, flat_id, booking["assigned_cleaner_id"],
             user["sub"], stars, data.get("comment"))
        )
        # Update cleaner rating
        ratings = db.execute(
            "SELECT AVG(stars) as avg, COUNT(*) as cnt FROM reviews WHERE cleaner_id=?",
            (booking["assigned_cleaner_id"],)
        ).fetchone()
        db.execute(
            "UPDATE cleaner_profiles SET rating_avg=?, rating_count=? WHERE user_id=?",
            (ratings["avg"], ratings["cnt"], booking["assigned_cleaner_id"])
        )
        db.commit()
        db.close()
        self.json({"message": "Review submitted", "id": review_id}, 201)


# ─────────────────────────────────────────────
# Cleaner Routes
# ─────────────────────────────────────────────

class CleanerProfileHandler(BaseHandler):
    def get(self):
        user = self.require_auth()
        if not user:
            return
        db = get_db()
        profile = row_to_dict(db.execute(
            "SELECT cp.*, u.name, u.email FROM cleaner_profiles cp "
            "JOIN users u ON u.id = cp.user_id WHERE cp.user_id=?", (user["sub"],)
        ).fetchone())
        db.close()
        self.json(profile)

    def post(self):
        user = self.require_auth()
        if not user:
            return
        if user.get("role") != "CLEANER":
            return self.error("Only cleaners can create a profile", 403)
        data = self.body()
        base_city = (data.get("base_city") or "").strip()
        if not base_city:
            return self.error("base_city required")

        db = get_db()
        existing = db.execute("SELECT id FROM cleaner_profiles WHERE user_id=?", (user["sub"],)).fetchone()
        profile_id = new_id()
        if existing:
            db.execute(
                "UPDATE cleaner_profiles SET bio=?, years_experience=?, languages=?, base_city=?, availability_json=? "
                "WHERE user_id=?",
                (data.get("bio"), data.get("years_experience", 0), data.get("languages", "Spanish"),
                 base_city, data.get("availability_json"), user["sub"])
            )
        else:
            db.execute(
                "INSERT INTO cleaner_profiles (id, user_id, bio, years_experience, languages, base_city, availability_json) "
                "VALUES (?,?,?,?,?,?,?)",
                (profile_id, user["sub"], data.get("bio"), data.get("years_experience", 0),
                 data.get("languages", "Spanish"), base_city, data.get("availability_json"))
            )
        db.commit()
        profile = row_to_dict(db.execute(
            "SELECT cp.*, u.name FROM cleaner_profiles cp JOIN users u ON u.id=cp.user_id WHERE cp.user_id=?",
            (user["sub"],)
        ).fetchone())
        db.close()
        self.json(profile)


class CleanerJobsHandler(BaseHandler):
    def get(self):
        """List available jobs in cleaner's city."""
        user = self.require_auth()
        if not user:
            return
        db = get_db()
        profile = row_to_dict(db.execute(
            "SELECT * FROM cleaner_profiles WHERE user_id=?", (user["sub"],)
        ).fetchone())
        if not profile:
            db.close()
            return self.json([])

        jobs = rows_to_list(db.execute(
            "SELECT cb.*, f.city, f.name as flat_name, u.name as booked_by_name "
            "FROM cleaning_bookings cb "
            "JOIN flats f ON f.id = cb.flat_id "
            "JOIN users u ON u.id = cb.created_by_user_id "
            "WHERE cb.status='REQUESTED' AND f.city=? "
            "ORDER BY cb.datetime_start ASC",
            (profile["base_city"],)
        ).fetchall())
        db.close()
        self.json(jobs)


class CleanerMyJobsHandler(BaseHandler):
    def get(self):
        """List jobs accepted by this cleaner."""
        user = self.require_auth()
        if not user:
            return
        db = get_db()
        jobs = rows_to_list(db.execute(
            "SELECT cb.*, f.city, f.name as flat_name, u.name as booked_by_name "
            "FROM cleaning_bookings cb "
            "JOIN flats f ON f.id = cb.flat_id "
            "JOIN users u ON u.id = cb.created_by_user_id "
            "WHERE cb.assigned_cleaner_id=? "
            "ORDER BY cb.datetime_start DESC",
            (user["sub"],)
        ).fetchall())
        db.close()
        self.json(jobs)


class CleanerAcceptJobHandler(BaseHandler):
    def post(self, booking_id):
        user = self.require_auth()
        if not user:
            return
        db = get_db()
        booking = row_to_dict(db.execute(
            "SELECT * FROM cleaning_bookings WHERE id=?", (booking_id,)
        ).fetchone())
        if not booking:
            db.close()
            return self.error("Booking not found", 404)
        if booking["status"] != "REQUESTED":
            db.close()
            return self.error("Booking is no longer available")

        # Record action
        db.execute(
            "INSERT INTO cleaner_job_actions (id, booking_id, cleaner_id, action) VALUES (?,?,?,'ACCEPTED')",
            (new_id(), booking_id, user["sub"])
        )
        db.execute(
            "UPDATE cleaning_bookings SET status='ACCEPTED', assigned_cleaner_id=? WHERE id=?",
            (user["sub"], booking_id)
        )
        db.commit()
        booking = row_to_dict(db.execute("SELECT * FROM cleaning_bookings WHERE id=?", (booking_id,)).fetchone())
        db.close()
        self.json(booking)


class CleanerCompleteJobHandler(BaseHandler):
    def post(self, booking_id):
        user = self.require_auth()
        if not user:
            return
        db = get_db()
        booking = row_to_dict(db.execute(
            "SELECT * FROM cleaning_bookings WHERE id=? AND assigned_cleaner_id=?",
            (booking_id, user["sub"])
        ).fetchone())
        if not booking:
            db.close()
            return self.error("Booking not found or not assigned to you", 404)
        db.execute("UPDATE cleaning_bookings SET status='COMPLETED' WHERE id=?", (booking_id,))
        db.commit()
        booking = row_to_dict(db.execute("SELECT * FROM cleaning_bookings WHERE id=?", (booking_id,)).fetchone())
        db.close()
        self.json(booking)


class CleanerEarningsHandler(BaseHandler):
    def get(self):
        user = self.require_auth()
        if not user:
            return
        db = get_db()
        completed = rows_to_list(db.execute(
            "SELECT cb.*, f.city FROM cleaning_bookings cb JOIN flats f ON f.id=cb.flat_id "
            "WHERE cb.assigned_cleaner_id=? AND cb.status='COMPLETED' ORDER BY cb.datetime_start DESC",
            (user["sub"],)
        ).fetchall())
        total = sum(j["price_quote"] for j in completed)
        this_month = datetime.utcnow().strftime("%Y-%m")
        month_total = sum(
            j["price_quote"] for j in completed
            if j["datetime_start"] and j["datetime_start"][:7] == this_month
        )
        db.close()
        self.json({
            "jobs": completed,
            "total_earnings": round(total, 2),
            "this_month": round(month_total, 2),
            "job_count": len(completed)
        })


# ─────────────────────────────────────────────
# Misc / Utility Routes
# ─────────────────────────────────────────────

class CitiesHandler(BaseHandler):
    def get(self):
        self.json(SPANISH_CITIES)


class ResetHandler(tornado.web.RequestHandler):
    """Clears localStorage and redirects to home — useful for demos."""
    def get(self):
        self.set_header("Content-Type", "text/html")
        self.write("""<!DOCTYPE html><html><head><title>Resetting…</title></head><body>
<script>
  localStorage.clear();
  sessionStorage.clear();
  if ('serviceWorker' in navigator) {
    navigator.serviceWorker.getRegistrations().then(regs => {
      Promise.all(regs.map(r => r.unregister())).then(() => {
        window.location.href = '/';
      });
    });
  } else {
    window.location.href = '/';
  }
</script>
<p>Resetting app… if nothing happens <a href="/">click here</a>.</p>
</body></html>""")


class DashboardHandler(BaseHandler):
    def get(self, flat_id):
        user, member = self.require_flat_member(flat_id)
        if not member:
            return
        db = get_db()
        today = date.today().isoformat()

        # Next chore
        next_chore = row_to_dict(db.execute(
            "SELECT c.*, u.name as assigned_to_name FROM chores c "
            "LEFT JOIN users u ON u.id=c.assigned_to_user_id "
            "WHERE c.flat_id=? AND c.status IN ('OPEN','OVERDUE') AND c.assigned_to_user_id=? "
            "ORDER BY c.due_date ASC LIMIT 1",
            (flat_id, user["sub"])
        ).fetchone())

        # Upcoming booking
        upcoming_booking = row_to_dict(db.execute(
            "SELECT * FROM cleaning_bookings WHERE flat_id=? AND status IN ('REQUESTED','ACCEPTED') "
            "ORDER BY datetime_start ASC LIMIT 1",
            (flat_id,)
        ).fetchone())

        # Balance summary
        members = rows_to_list(db.execute(
            "SELECT fm.user_id, u.name FROM flat_members fm JOIN users u ON u.id=fm.user_id WHERE fm.flat_id=?",
            (flat_id,)
        ).fetchall())
        expenses = rows_to_list(db.execute(
            "SELECT * FROM expenses WHERE flat_id=? AND status='OPEN'", (flat_id,)
        ).fetchall())
        balances = {m["user_id"]: 0.0 for m in members}
        for exp in expenses:
            participants = json.loads(exp["participant_ids"])
            if not participants:
                participants = [m["user_id"] for m in members]
            share = exp["amount"] / len(participants)
            if exp["paid_by_user_id"] in balances:
                balances[exp["paid_by_user_id"]] += exp["amount"]
            for pid in participants:
                if pid in balances:
                    balances[pid] -= share
        my_balance = balances.get(user["sub"], 0.0)

        # Overdue chores count
        overdue_count = db.execute(
            "SELECT COUNT(*) as cnt FROM chores WHERE flat_id=? AND status='OVERDUE'", (flat_id,)
        ).fetchone()["cnt"]

        db.close()
        self.json({
            "next_chore": next_chore,
            "upcoming_booking": upcoming_booking,
            "my_balance": round(my_balance, 2),
            "overdue_chores": overdue_count,
        })


# ─────────────────────────────────────────────
# App + Routes
# ─────────────────────────────────────────────

def make_app():
    settings = {
        "static_path": os.path.join(os.path.dirname(__file__), "static"),
        "debug": True,
        "xsrf_cookies": False,
    }
    return tornado.web.Application([
        # Static files
        (r"/static/(.*)", tornado.web.StaticFileHandler, {"path": os.path.join(os.path.dirname(__file__), "static")}),

        # Auth
        (r"/api/auth/register", RegisterHandler),
        (r"/api/auth/login", LoginHandler),
        (r"/api/auth/me", MeHandler),

        # Flat
        (r"/api/flat", FlatHandler),
        (r"/api/flat/([^/]+)/invite", FlatInviteHandler),
        (r"/api/join/([^/]+)", JoinFlatHandler),

        # Chores
        (r"/api/flat/([^/]+)/chores", ChoresHandler),
        (r"/api/flat/([^/]+)/chores/([^/]+)", ChoreDetailHandler),

        # Expenses + Balances
        (r"/api/flat/([^/]+)/expenses", ExpensesHandler),
        (r"/api/flat/([^/]+)/expenses/([^/]+)", ExpenseDetailHandler),
        (r"/api/flat/([^/]+)/balances", BalancesHandler),
        (r"/api/flat/([^/]+)/payments", PaymentsHandler),

        # Cleaning
        (r"/api/flat/([^/]+)/cleaning", CleaningHandler),
        (r"/api/flat/([^/]+)/cleaning/([^/]+)", CleaningDetailHandler),
        (r"/api/flat/([^/]+)/cleaning/([^/]+)/review", BookingReviewHandler),
        (r"/api/cleaning/price", CleaningPriceHandler),

        # Cleaner portal
        (r"/api/cleaner/profile", CleanerProfileHandler),
        (r"/api/cleaner/jobs", CleanerJobsHandler),
        (r"/api/cleaner/my-jobs", CleanerMyJobsHandler),
        (r"/api/cleaner/jobs/([^/]+)/accept", CleanerAcceptJobHandler),
        (r"/api/cleaner/jobs/([^/]+)/complete", CleanerCompleteJobHandler),
        (r"/api/cleaner/earnings", CleanerEarningsHandler),

        # Dashboard
        (r"/api/flat/([^/]+)/dashboard", DashboardHandler),

        # Utilities
        (r"/api/cities", CitiesHandler),
        (r"/reset", ResetHandler),

        # SPA fallback — serve index.html for all non-API routes
        (r"/(.*)", IndexHandler),
    ], **settings)


if __name__ == "__main__":
    print(f"🏠 MessLess starting on http://localhost:{PORT}")
    init_db()
    # Auto-seed demo data if the database is empty (e.g. first deploy on Railway)
    try:
        db = get_db()
        count = db.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        db.close()
        if count == 0:
            print("📦 Empty database — seeding demo data...")
            import seed as seed_module
            seed_module.seed()
            print("✅ Demo data seeded")
    except Exception as e:
        print(f"⚠️  Auto-seed skipped: {e}")
    app = make_app()
    app.listen(PORT, address="0.0.0.0")
    print(f"✅ Server ready on port {PORT}")
    tornado.ioloop.IOLoop.current().start()
