#!/usr/bin/env python3
"""
MessLess Seed Data
Run: python3 seed.py
"""

import json
import os
import sys
from datetime import datetime, timedelta, date

# Ensure the app's modules are importable
sys.path.insert(0, os.path.dirname(__file__))

from database import get_db, init_db
from auth import hash_password, new_id

def seed():
    print("🌱 Seeding MessLess database...")
    init_db()
    db = get_db()

    # Check if already seeded
    existing = db.execute("SELECT COUNT(*) as cnt FROM users").fetchone()
    if existing["cnt"] > 0:
        print("⚠️  Database already has data. Run 'python3 seed.py --reset' to re-seed.")
        if "--reset" not in sys.argv:
            db.close()
            return
        # Reset all tables
        db.executescript("""
            DELETE FROM reviews;
            DELETE FROM cleaner_job_actions;
            DELETE FROM cleaning_bookings;
            DELETE FROM cleaner_profiles;
            DELETE FROM payment_records;
            DELETE FROM expenses;
            DELETE FROM chores;
            DELETE FROM invite_links;
            DELETE FROM flat_members;
            DELETE FROM flats;
            DELETE FROM users;
        """)
        db.commit()
        print("🗑️  Database cleared.")

    pw_hash = hash_password("password123")
    today = date.today()

    # ── Users ──────────────────────────────────────────────
    ana_id = new_id()
    carlos_id = new_id()
    sofia_id = new_id()
    maria_id = new_id()  # cleaner

    db.execute(
        "INSERT INTO users (id, name, email, password_hash, role) VALUES (?,?,?,?,?)",
        (ana_id, "Ana García", "ana@example.com", pw_hash, "ROOMMATE")
    )
    db.execute(
        "INSERT INTO users (id, name, email, password_hash, role) VALUES (?,?,?,?,?)",
        (carlos_id, "Carlos López", "carlos@example.com", pw_hash, "ROOMMATE")
    )
    db.execute(
        "INSERT INTO users (id, name, email, password_hash, role) VALUES (?,?,?,?,?)",
        (sofia_id, "Sofía Martín", "sofia@example.com", pw_hash, "ROOMMATE")
    )
    db.execute(
        "INSERT INTO users (id, name, email, password_hash, role) VALUES (?,?,?,?,?)",
        (maria_id, "María Fernández", "maria@example.com", pw_hash, "CLEANER")
    )

    # ── Flat ───────────────────────────────────────────────
    flat_id = new_id()
    db.execute(
        "INSERT INTO flats (id, name, city, address_text, rooms_count, bathrooms_count, created_by_user_id) "
        "VALUES (?,?,?,?,?,?,?)",
        (flat_id, "Calle Mayor 15", "Madrid", "Calle Mayor 15, 2ºA, Madrid 28013", 3, 2, ana_id)
    )

    # ── Flat Members ───────────────────────────────────────
    for uid in [ana_id, carlos_id, sofia_id]:
        db.execute(
            "INSERT INTO flat_members (id, flat_id, user_id) VALUES (?,?,?)",
            (new_id(), flat_id, uid)
        )

    # ── Invite Link ────────────────────────────────────────
    expires = (datetime.utcnow() + timedelta(days=7)).isoformat()
    db.execute(
        "INSERT INTO invite_links (id, flat_id, token, expires_at, created_by_user_id) VALUES (?,?,?,?,?)",
        (new_id(), flat_id, "demo-invite-2024", expires, ana_id)
    )

    # ── Chores ─────────────────────────────────────────────
    chores = [
        {
            "title": "Vacuuming living room",
            "description": "Vacuum and mop the living room floor",
            "assigned_to": carlos_id,
            "due_date": today.isoformat(),
            "recurrence": "WEEKLY",
            "status": "OPEN"
        },
        {
            "title": "Clean bathroom",
            "description": "Scrub sink, toilet, and shower",
            "assigned_to": ana_id,
            "due_date": (today + timedelta(days=2)).isoformat(),
            "recurrence": "WEEKLY",
            "status": "OPEN"
        },
        {
            "title": "Take out trash",
            "description": "Both kitchen and bathroom bins",
            "assigned_to": sofia_id,
            "due_date": (today + timedelta(days=1)).isoformat(),
            "recurrence": "DAILY",
            "status": "OPEN"
        },
        {
            "title": "Buy dish soap and sponges",
            "description": None,
            "assigned_to": carlos_id,
            "due_date": (today - timedelta(days=2)).isoformat(),
            "recurrence": "NONE",
            "status": "OVERDUE"
        },
        {
            "title": "Clean kitchen stovetop",
            "description": "Deep clean the gas stove",
            "assigned_to": ana_id,
            "due_date": (today - timedelta(days=5)).isoformat(),
            "recurrence": "MONTHLY",
            "status": "DONE"
        },
        {
            "title": "Wash common area windows",
            "description": None,
            "assigned_to": sofia_id,
            "due_date": (today + timedelta(days=7)).isoformat(),
            "recurrence": "MONTHLY",
            "status": "OPEN"
        },
    ]
    for c in chores:
        db.execute(
            "INSERT INTO chores (id, flat_id, title, description, assigned_to_user_id, due_date, recurrence, status, created_by_user_id) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (new_id(), flat_id, c["title"], c["description"], c["assigned_to"],
             c["due_date"], c["recurrence"], c["status"], ana_id)
        )

    # ── Expenses ───────────────────────────────────────────
    members_json = json.dumps([ana_id, carlos_id, sofia_id])
    expenses_data = [
        {
            "title": "Monthly Rent",
            "category": "RENT",
            "amount": 1200.0,
            "paid_by": ana_id,
            "date": today.replace(day=1).isoformat(),
            "status": "OPEN"
        },
        {
            "title": "Electricity + Gas (March)",
            "category": "UTILITIES",
            "amount": 87.50,
            "paid_by": carlos_id,
            "date": (today - timedelta(days=10)).isoformat(),
            "status": "OPEN"
        },
        {
            "title": "Weekly groceries",
            "category": "GROCERIES",
            "amount": 65.30,
            "paid_by": sofia_id,
            "date": (today - timedelta(days=3)).isoformat(),
            "status": "OPEN"
        },
        {
            "title": "Cleaning products (Mercadona)",
            "category": "HOUSEHOLD",
            "amount": 23.80,
            "paid_by": ana_id,
            "date": (today - timedelta(days=7)).isoformat(),
            "status": "OPEN"
        },
        {
            "title": "Internet bill (Feb)",
            "category": "UTILITIES",
            "amount": 39.99,
            "paid_by": carlos_id,
            "date": (today - timedelta(days=30)).isoformat(),
            "status": "SETTLED"
        },
    ]
    for e in expenses_data:
        db.execute(
            "INSERT INTO expenses (id, flat_id, title, category, amount, paid_by_user_id, participant_ids, expense_date, status, created_by_user_id) "
            "VALUES (?,?,?,?,?,?,?,?,?,?)",
            (new_id(), flat_id, e["title"], e["category"], e["amount"],
             e["paid_by"], members_json, e["date"], e["status"], ana_id)
        )

    # ── Cleaner Profile ────────────────────────────────────
    cp_id = new_id()
    db.execute(
        "INSERT INTO cleaner_profiles (id, user_id, bio, years_experience, languages, base_city, rating_avg, rating_count) "
        "VALUES (?,?,?,?,?,?,?,?)",
        (cp_id, maria_id,
         "Professional cleaner with 5 years experience in Madrid. Specialized in deep cleaning and eco-friendly products.",
         5, "Spanish, English", "Madrid", 4.8, 24)
    )

    # ── Cleaning Booking ───────────────────────────────────
    booking_dt = (datetime.utcnow() + timedelta(days=3)).strftime("%Y-%m-%dT10:00:00")
    booking_id = new_id()
    price = 30 + (3-1)*5 + (2-1)*5  # STANDARD + 2 extra rooms + 1 extra bathroom = 50
    db.execute(
        "INSERT INTO cleaning_bookings (id, flat_id, service_type, datetime_start, flat_rooms, flat_bathrooms, "
        "price_quote, status, created_by_user_id) VALUES (?,?,?,?,?,?,?,?,?)",
        (booking_id, flat_id, "STANDARD", booking_dt, 3, 2, price, "REQUESTED", ana_id)
    )

    # ── Past completed booking with review ─────────────────
    past_booking_dt = (datetime.utcnow() - timedelta(days=14)).strftime("%Y-%m-%dT10:00:00")
    past_booking_id = new_id()
    db.execute(
        "INSERT INTO cleaning_bookings (id, flat_id, service_type, datetime_start, flat_rooms, flat_bathrooms, "
        "price_quote, status, created_by_user_id, assigned_cleaner_id) VALUES (?,?,?,?,?,?,?,?,?,?)",
        (past_booking_id, flat_id, "DEEP", past_booking_dt, 3, 2, 70, "COMPLETED", ana_id, maria_id)
    )
    db.execute(
        "INSERT INTO reviews (id, booking_id, flat_id, cleaner_id, reviewer_user_id, stars, comment) VALUES (?,?,?,?,?,?,?)",
        (new_id(), past_booking_id, flat_id, maria_id, ana_id, 5,
         "María was fantastic! The flat was spotless. Very professional and thorough.")
    )
    db.execute(
        "INSERT INTO reviews (id, booking_id, flat_id, cleaner_id, reviewer_user_id, stars, comment) VALUES (?,?,?,?,?,?,?)",
        (new_id(), past_booking_id, flat_id, maria_id, carlos_id, 5, "Excellent job, very punctual!")
    )

    db.commit()
    db.close()

    print("✅ Seed data created!")
    print()
    print("─────────────────────────────────────────")
    print("  Demo Accounts (password: password123)")
    print("─────────────────────────────────────────")
    print("  Roommates:")
    print("    ana@example.com     (Ana García)")
    print("    carlos@example.com  (Carlos López)")
    print("    sofia@example.com   (Sofía Martín)")
    print()
    print("  Cleaner:")
    print("    maria@example.com   (María Fernández)")
    print("─────────────────────────────────────────")
    print()
    print("  Flat: 'Calle Mayor 15' in Madrid")
    print("  Join token: demo-invite-2024")
    print()

if __name__ == "__main__":
    seed()
