"""Who may sign in. Accounts are made here, on the server; nobody can sign themselves up, and the running app can only read them.

Run: ADMIN_DATABASE_URL=... python -m server.accounts someone@example.com
It asks for the password without showing it. For an account that exists, it changes the password and ends its sessions.
"""
import os
import secrets
import sys
from getpass import getpass
from hashlib import scrypt
from hmac import compare_digest
from threading import Semaphore

import psycopg

MIN_LENGTH, MAX_LENGTH = 12, 200
COST = {"n": 2**14, "r": 8, "p": 5}  # About 16 MB and a fraction of a second for each guess
AT_ONCE = Semaphore(2)  # So that many sign-ins together can't use up the server's memory


def _scrypt(password: str, salt: bytes) -> bytes:
    with AT_ONCE:
        return scrypt(password.encode(), salt=salt, maxmem=64 * 1024 * 1024, dklen=32, **COST)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    return f"{salt.hex()}:{_scrypt(password, salt).hex()}"


NOBODY = f"{'00' * 16}:{'00' * 32}"


def matches(password: str, stored: str) -> bool:
    salt, expected = (bytes.fromhex(part) for part in stored.split(":"))
    return compare_digest(_scrypt(password, salt), expected)


def check(conn: psycopg.Connection, email: str, password: str) -> int | None:
    """The account, if the password is right. An unknown address takes as long as a wrong password, so neither can be told apart."""
    row = conn.execute("SELECT id, password_hash FROM accounts WHERE email = %s", (email.strip().lower(),)).fetchone()
    right = matches(password, row["password_hash"] if row else NOBODY)
    return row["id"] if row and right else None


def save(admin_url: str, email: str, password: str) -> None:
    email = email.strip().lower()
    if "@" not in email or len(email) > MAX_LENGTH:
        raise ValueError("Give an email address.")
    if not MIN_LENGTH <= len(password) <= MAX_LENGTH:
        raise ValueError(f"Use a password of {MIN_LENGTH} to {MAX_LENGTH} characters.")
    with psycopg.connect(admin_url) as conn:
        (account,) = conn.execute("""
            INSERT INTO accounts (email, password_hash) VALUES (%s, %s)
            ON CONFLICT (email) DO UPDATE SET password_hash = excluded.password_hash RETURNING id""", (email, hash_password(password))).fetchone()
        conn.execute("UPDATE visitors SET token_hash = NULL WHERE account = %s", (account,))


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python -m server.accounts someone@example.com")
    password = getpass("New password: ")
    if password != getpass("Type it again: "):
        raise SystemExit("The two passwords are different. Nothing was saved.")
    try:
        save(os.environ["ADMIN_DATABASE_URL"], sys.argv[1], password)
    except ValueError as problem:
        raise SystemExit(f"{problem} Nothing was saved.") from None
    print("Saved.")


if __name__ == "__main__":
    main()
