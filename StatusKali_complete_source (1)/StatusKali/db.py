import sqlite3, os
def connect(path):
    c=sqlite3.connect(path)
    c.row_factory=sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    c.execute("PRAGMA journal_mode=WAL")
    return c
def init_db(path):
    os.makedirs(os.path.dirname(path),exist_ok=True)
    with connect(path) as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS admin_config(id INTEGER PRIMARY KEY CHECK(id=1),password_hash TEXT NOT NULL,updated_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,username TEXT UNIQUE NOT NULL,display_name TEXT NOT NULL,email TEXT UNIQUE NOT NULL,password_hash TEXT NOT NULL,created_at TEXT NOT NULL,premium_until TEXT);
        CREATE TABLE IF NOT EXISTS payments(id INTEGER PRIMARY KEY,user_id INTEGER NOT NULL REFERENCES users(id),kind TEXT NOT NULL,amount INTEGER NOT NULL,phone TEXT NOT NULL,payment_code TEXT NOT NULL,status TEXT NOT NULL,provider_note TEXT,created_at TEXT NOT NULL,reviewed_at TEXT);
        CREATE TABLE IF NOT EXISTS entitlements(id INTEGER PRIMARY KEY,user_id INTEGER NOT NULL REFERENCES users(id),kind TEXT NOT NULL,payment_id INTEGER UNIQUE REFERENCES payments(id),created_at TEXT NOT NULL,UNIQUE(user_id,kind,payment_id));
        CREATE TABLE IF NOT EXISTS bios(user_id INTEGER PRIMARY KEY REFERENCES users(id),name TEXT NOT NULL,bio TEXT NOT NULL,color TEXT NOT NULL DEFAULT '#b7ff35');
        CREATE TABLE IF NOT EXISTS bio_links(id INTEGER PRIMARY KEY,user_id INTEGER NOT NULL REFERENCES users(id),label TEXT NOT NULL,url TEXT NOT NULL,position INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS link_clicks(id INTEGER PRIMARY KEY,link_id INTEGER NOT NULL REFERENCES bio_links(id) ON DELETE CASCADE,clicked_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS templates(id INTEGER PRIMARY KEY,name TEXT NOT NULL,category TEXT NOT NULL,created_at TEXT NOT NULL);
        """)
        c.execute("INSERT OR IGNORE INTO templates(name,category,created_at) VALUES('Birthday Glow','Birthday',datetime('now'))")
        c.execute("INSERT OR IGNORE INTO templates(name,category,created_at) VALUES('Product Offer','Business',datetime('now'))")
