#!/usr/bin/env python
"""
Setup PostgreSQL password for local development.
Run this script to configure PostgreSQL with a known password.

Usage:
    python setup_postgres_password.py --password your_password
    python setup_postgres_password.py --auto  # Generates a random password
"""

import argparse
import os
import secrets
import string
import sys

try:
    import psycopg2
except ImportError:
    print("psycopg2 not installed. Installing...")
    os.system("pip install psycopg2-binary")
    import psycopg2

def generate_password(length=16):
    """Generate a secure random password."""
    alphabet = string.ascii_letters + string.digits + "!@#$%^&*"
    return ''.join(secrets.choice(alphabet) for _ in range(length))

def setup_postgres(password, host='127.0.0.1', port=5432, dbname='mlorch'):
    """Set up PostgreSQL with the given password."""
    
    # First, try to connect without password (trust auth)
    try:
        conn = psycopg2.connect(
            host=host,
            port=port,
            user='postgres',
            password=None,
            dbname='postgres',
        )
        print("Connected with trust authentication!")
    except psycopg2.OperationalError as e:
        if "password" in str(e).lower() or "auth" in str(e).lower():
            print(f"PostgreSQL requires password authentication. Error: {e}")
            print("\nTo fix this, you need to either:")
            print("1. Find the existing password (check pg_hba.conf or init scripts)")
            print("2. Restart PostgreSQL with trust authentication")
            print("3. Use the existing password that might be stored somewhere")
            return False
        raise
    
    cur = conn.cursor()
    
    # Set the password
    cur.execute("ALTER USER postgres WITH PASSWORD %s", (password,))
    print("Password set for postgres user")
    
    # Create database if needed
    cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (dbname,))
    if not cur.fetchone():
        cur.execute("CREATE DATABASE mlorch OWNER postgres;")
        print(f"Database '{dbname}' created")
    
    conn.commit()
    cur.close()
    conn.close()
    
    print(f"\nConnection string: postgresql://postgres:{password}@{host}:{port}/{dbname}")
    return True

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Setup PostgreSQL password")
    parser.add_argument("--password", help="Password to set for postgres user")
    parser.add_argument("--auto", action="store_true", help="Generate a random password")
    args = parser.parse_args()
    
    if args.auto:
        password = generate_password()
    elif args.password:
        password = args.password
    else:
        print("Please provide --password or use --auto to generate one")
        sys.exit(1)
    
    success = setup_postgres(password)
    if success:
        print("\n✓ PostgreSQL configured successfully!")
    else:
        sys.exit(1)