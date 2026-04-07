"""
MessLess Database Layer
SQLite via Python stdlib — no external dependencies beyond what's already installed.
"""

import sqlite3
import os
import json
from datetime import datetime

DB_PATH = os.environ.get("DB_PATH", "messless.db")


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db():
    conn = get_db()
    c = conn.cursor()

    c.executescript("""
    CREATE TABLE IF NOT EXISTS users (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        email TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'ROOMMATE',
        created_at TEXT NOT NULL DEFAULT (datetime('now'))
    );

    CREATE TABLE IF NOT EXISTS flats (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        city TEXT NOT NULL,
        address_text TEXT,
        rooms_count INTEGER NOT NULL DEFAULT 1,
        bathrooms_count INTEGER NOT NULL DEFAULT 1,
        created_by_user_id TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT (datetime('now')),
        FOREIGN KEY (created_by_user_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS flat_members (
        id TEXT PRIMARY KEY,
        flat_id TEXT NOT NULL,
        user_id TEXT NOT NULL,
        nickname TEXT,
        joined_at TEXT NOT NULL DEFAULT (datetime('now')),
        UNIQUE(flat_id, user_id),
        FOREIGN KEY (flat_id) REFERENCES flats(id),
        FOREIGN KEY (user_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS invite_links (
        id TEXT PRIMARY KEY,
        flat_id TEXT NOT NULL,
        token TEXT UNIQUE NOT NULL,
        expires_at TEXT NOT NULL,
        created_by_user_id TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT (datetime('now')),
        FOREIGN KEY (flat_id) REFERENCES flats(id),
        FOREIGN KEY (created_by_user_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS chores (
        id TEXT PRIMARY KEY,
        flat_id TEXT NOT NULL,
        title TEXT NOT NULL,
        description TEXT,
        assigned_to_user_id TEXT,
        due_date TEXT,
        recurrence TEXT NOT NULL DEFAULT 'NONE',
        status TEXT NOT NULL DEFAULT 'OPEN',
        created_by_user_id TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT (datetime('now')),
        FOREIGN KEY (flat_id) REFERENCES flats(id),
        FOREIGN KEY (assigned_to_user_id) REFERENCES users(id),
        FOREIGN KEY (created_by_user_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS expenses (
        id TEXT PRIMARY KEY,
        flat_id TEXT NOT NULL,
        title TEXT NOT NULL,
        category TEXT NOT NULL DEFAULT 'OTHER',
        amount REAL NOT NULL,
        paid_by_user_id TEXT NOT NULL,
        split_type TEXT NOT NULL DEFAULT 'EQUAL',
        participant_ids TEXT NOT NULL,
        expense_date TEXT NOT NULL DEFAULT (date('now')),
        status TEXT NOT NULL DEFAULT 'OPEN',
        created_by_user_id TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT (datetime('now')),
        FOREIGN KEY (flat_id) REFERENCES flats(id),
        FOREIGN KEY (paid_by_user_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS payment_records (
        id TEXT PRIMARY KEY,
        flat_id TEXT NOT NULL,
        from_user_id TEXT NOT NULL,
        to_user_id TEXT NOT NULL,
        amount REAL NOT NULL,
        month_key TEXT NOT NULL,
        method TEXT NOT NULL DEFAULT 'MOCK',
        status TEXT NOT NULL DEFAULT 'PENDING',
        created_at TEXT NOT NULL DEFAULT (datetime('now')),
        FOREIGN KEY (flat_id) REFERENCES flats(id),
        FOREIGN KEY (from_user_id) REFERENCES users(id),
        FOREIGN KEY (to_user_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS cleaning_bookings (
        id TEXT PRIMARY KEY,
        flat_id TEXT NOT NULL,
        service_type TEXT NOT NULL,
        datetime_start TEXT NOT NULL,
        flat_rooms INTEGER NOT NULL,
        flat_bathrooms INTEGER NOT NULL,
        price_quote REAL NOT NULL,
        status TEXT NOT NULL DEFAULT 'REQUESTED',
        created_by_user_id TEXT NOT NULL,
        assigned_cleaner_id TEXT,
        cost_split_mode TEXT NOT NULL DEFAULT 'EQUAL',
        emergency_clean INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL DEFAULT (datetime('now')),
        FOREIGN KEY (flat_id) REFERENCES flats(id),
        FOREIGN KEY (created_by_user_id) REFERENCES users(id),
        FOREIGN KEY (assigned_cleaner_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS cleaner_profiles (
        id TEXT PRIMARY KEY,
        user_id TEXT UNIQUE NOT NULL,
        bio TEXT,
        years_experience INTEGER NOT NULL DEFAULT 0,
        languages TEXT NOT NULL DEFAULT 'Spanish',
        base_city TEXT NOT NULL,
        availability_json TEXT,
        rating_avg REAL NOT NULL DEFAULT 0,
        rating_count INTEGER NOT NULL DEFAULT 0,
        FOREIGN KEY (user_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS cleaner_job_actions (
        id TEXT PRIMARY KEY,
        booking_id TEXT NOT NULL,
        cleaner_id TEXT NOT NULL,
        action TEXT NOT NULL,
        timestamp TEXT NOT NULL DEFAULT (datetime('now')),
        FOREIGN KEY (booking_id) REFERENCES cleaning_bookings(id),
        FOREIGN KEY (cleaner_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS reviews (
        id TEXT PRIMARY KEY,
        booking_id TEXT NOT NULL,
        flat_id TEXT NOT NULL,
        cleaner_id TEXT NOT NULL,
        reviewer_user_id TEXT NOT NULL,
        stars INTEGER NOT NULL,
        comment TEXT,
        created_at TEXT NOT NULL DEFAULT (datetime('now')),
        FOREIGN KEY (booking_id) REFERENCES cleaning_bookings(id),
        FOREIGN KEY (cleaner_id) REFERENCES users(id),
        FOREIGN KEY (reviewer_user_id) REFERENCES users(id)
    );
    """)

    conn.commit()
    conn.close()


def row_to_dict(row):
    if row is None:
        return None
    return dict(row)


def rows_to_list(rows):
    return [dict(r) for r in rows]
