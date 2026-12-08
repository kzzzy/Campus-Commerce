import json
import os
import psycopg2


def _connect():
    db_url = os.environ.get("DATABASE_URL", "").strip()
    if not db_url:
        return None
    return psycopg2.connect(db_url, sslmode="require")


def init_db():
    conn = _connect()
    if not conn:
        return
    with conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    email TEXT PRIMARY KEY,
                    payload TEXT NOT NULL
                );
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS products (
                    item_id TEXT PRIMARY KEY,
                    payload TEXT NOT NULL
                );
                """
            )
    conn.close()


def fetch_users():
    conn = _connect()
    if not conn:
        return None
    with conn:
        with conn.cursor() as cur:
            cur.execute("SELECT email, payload FROM users;")
            rows = cur.fetchall()
    conn.close()
    return {email: json.loads(raw) for email, raw in rows}


def replace_users(users_dict):
    conn = _connect()
    if not conn:
        return False
    with conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM users;")
            for email, record in users_dict.items():
                cur.execute(
                    "INSERT INTO users (email, payload) VALUES (%s, %s);",
                    (email, json.dumps(record)),
                )
    conn.close()
    return True


def fetch_products():
    conn = _connect()
    if not conn:
        return None
    with conn:
        with conn.cursor() as cur:
            cur.execute("SELECT payload FROM products;")
            rows = cur.fetchall()
    conn.close()
    return [json.loads(raw) for (raw,) in rows]


def replace_products(product_records):
    conn = _connect()
    if not conn:
        return False
    with conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM products;")
            for item in product_records:
                cur.execute(
                    "INSERT INTO products (item_id, payload) VALUES (%s, %s);",
                    (item["item_id"], json.dumps(item)),
                )
    conn.close()
    return True
