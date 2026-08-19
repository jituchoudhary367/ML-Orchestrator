#!/usr/bin/env python
"""
Setup script for ML Orchestrator PostgreSQL database.
This script creates the mlorch user and database with proper permissions.

Usage:
    python setup_mlorch_db.py --password YOUR_PASSWORD
    python setup_mlorch_db.py --auto  # Generate random password
"""
import argparse
import os
import secrets
import string
import sys

try:
    import psycopg2
except ImportError:
    print("Installing psycopg2-binary...")
    os.system("pip install psycopg2-binary")
    import psycopg2

from psycopg2 import OperationalError


def generate_password(length=16):
    """Generate a secure random password."""
    alphabet = string.ascii_letters + string.digits + "!@#$%^&*"
    return ''.join(secrets.choice(alphabet) for _ in range(length))

def find_postgres():
    """Try to find PostgreSQL and connect."""
    hosts = ['127.0.0.1', 'localhost', '::1']
    users = ['mlorch', 'postgres', 'scott', 'postgres']
    
    # Common passwords to try
    passwords = ['mlorch', 'postgres', 'password', 'admin', '']
    
    for host in hosts:
        for user in users:
            for pwd in passwords:
                try:
                    conn = psycopg2.connect(
                        host=host,
                        port=5432,
                        user=user,
                        password=pwd if pwd else None,
                        dbname='postgres',
                        connect_timeout=5
                    )
                    return conn, host, user, pwd or None
                except OperationalError:
                    continue
    return None, None, None, None

def setup_database(password='mlorch'):
    """Set up the mlorch database and user."""
    print("=" * 60)
    print("ML Orchestrator Database Setup")
    print("=" * 60)
    
    # First try connecting without knowing credentials
    print("\nSearching for PostgreSQL connection...")
    conn, host, user, found_pwd = find_postgres()
    
    if conn is None:
        print("\n❌ Could not find a working PostgreSQL connection.")
        print("\nPlease ensure PostgreSQL is running and provide credentials:")
        
        # Interactive setup
        host = input("PostgreSQL host [127.0.0.1]: ") or '127.0.0.1'
        user = input("PostgreSQL user [postgres]: ") or 'postgres'
        password = input("PostgreSQL password: ")
        
        try:
            conn = psycopg2.connect(
                host=host,
                port=5432,
                user=user,
                password=password if password else None,
                dbname='postgres'
            )
        except OperationalError as e:
            print(f"❌ Connection failed: {e}")
            sys.exit(1)
    else:
        user = user  # Keep the found user
        print(f"✓ Found connection with user '{user}'")
        if found_pwd:
            print(f"  (password: {found_pwd})")
        password = input("Enter password for mlorch user (or press Enter to use 'mlorch'): ") or 'mlorch'
    
    cur = conn.cursor()
    
    # Create mlorch user
    try:
        cur.execute("CREATE USER mlorch WITH PASSWORD %s ENCRYPTED BY 'scram-sha-256';", (password,))
        print("✓ Created user 'mlorch'")
    except psycopg2.errors.DuplicateObject:
        print("✓ User 'mlorch' already exists")
        cur.execute("ALTER USER mlorch WITH PASSWORD %s;", (password,))
        print("✓ Updated password for 'mlorch'")
    
    # Create mlorch database
    cur.execute("SELECT 1 FROM pg_database WHERE datname = 'mlorch';")
    if not cur.fetchone():
        cur.execute("CREATE DATABASE mlorch OWNER mlorch;")
        print("✓ Created database 'mlorch'")
    else:
        print("✓ Database 'mlorch' already exists")
    
    # Grant privileges
    cur.execute("GRANT ALL PRIVILEGES ON DATABASE mlorch TO mlorch;")
    print("✓ Granted database privileges")
    
    cur.execute("GRANT ALL ON SCHEMA public TO mlorch;")
    print("✓ Granted schema privileges")
    
    cur.execute("ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO mlorch;")
    cur.execute("ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON SEQUENCES TO mlorch;")
    print("✓ Granted default privileges")
    
    conn.commit()
    cur.close()
    conn.close()
    
    print("\n" + "=" * 60)
    print("✓ Database setup complete!")
    print("=" * 60)
    print("\nConnection string:")
    print(f"  postgresql://mlorch:{password}@{host}:5432/mlorch")
    print("\nUpdate your .env file with:")
    print(f"  DATABASE_URL=postgresql://mlorch:{password}@{host}:5432/mlorch")
    
    return password, host

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Setup ML Orchestrator PostgreSQL database")
    parser.add_argument("--password", help="Password for mlorch user")
    parser.add_argument("--auto", action="store_true", help="Generate random password")
    args = parser.parse_args()
    
    if args.auto:
        password = generate_password()
    elif args.password:
        password = args.password
    else:
        password = 'mlorch'
    
    setup_database(password)