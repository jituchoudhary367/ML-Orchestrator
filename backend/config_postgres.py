#!/usr/bin/env python
"""
Configure local PostgreSQL for ML Orchestrator.
This script sets up the mlorch user and database.

Run this after starting PostgreSQL service.
"""
import sys

import psycopg2
from psycopg2 import OperationalError


def find_postgres_password():
    """
    Try to find the PostgreSQL superuser password.
    Common defaults: 'postgres', 'password', '', or check .pgpass file.
    """
    import os
    
    # Check for .pgpass file
    pgpass_paths = [
        os.path.expanduser('~/.pgpass'),
        os.path.expanduser('c:/Users/Jitendra Chaudhary/.pgpass'),
        './.pgpass',
        '.pgpass',
    ]
    
    for pgpass in pgpass_paths:
        if os.path.exists(pgpass):
            with open(pgpass) as f:
                for line in f:
                    if 'localhost' in line and '5432' in line:
                        parts = line.strip().split(':')
                        if len(parts) >= 4:
                            return parts[3]
    
    return None

def setup_mlorch():
    """Set up mlorch user and database."""
    print("=" * 60)
    print("ML Orchestrator PostgreSQL Setup")
    print("=" * 60)
    
    # Known password for mlorch user (from docker-compose.yml)
    password = 'mlorch'
    
    # Try connecting as postgres user first
    print("\nAttempting to connect to PostgreSQL...")
    
    # Try various connection methods
    connection_methods = [
        {'host': '127.0.0.1', 'user': 'postgres', 'password': None, 'note': 'trust auth (no password)'},
        {'host': 'localhost', 'user': 'postgres', 'password': None, 'note': 'trust auth via localhost'},
        {'host': '127.0.0.1', 'user': 'postgres', 'password': 'postgres', 'note': 'superuser:postgres'},
        {'host': '127.0.0.1', 'user': 'postgres', 'password': 'password', 'note': 'superuser:password'},
        {'host': '127.0.0.1', 'user': 'mlorch', 'password': password, 'note': 'mlorch user with known password'},
    ]
    
    conn = None
    for method in connection_methods:
        try:
            print(f"  Trying {method['note']}...", end=' ')
            conn = psycopg2.connect(
                host=method['host'],
                port=5432,
                user=method['user'],
                password=method['password'],
                dbname='postgres'
            )
            print("✓ Connected!")
            break
        except OperationalError as e:
            print(f"✗ Failed: {str(e)[:50]}...")
            continue
    
    if conn is None:
        print("\nCould not connect to PostgreSQL with any method.")
        print("\nPlease ensure PostgreSQL is running and you know the superuser password.")
        print("Common passwords: 'postgres', 'password', or check your pgAdmin credentials.")
        password = input("Enter PostgreSQL superuser password: ")
        try:
            conn = psycopg2.connect(
                host='127.0.0.1',
                port=5432,
                user='postgres',
                password=password,
                dbname='postgres'
            )
            print("✓ Connected with provided password!")
        except OperationalError as e:
            print(f"Connection failed: {e}")
            sys.exit(1)
    
    cur = conn.cursor()
    
    # Create mlorch database if it doesn't exist
    cur.execute("SELECT 1 FROM pg_database WHERE datname = 'mlorch';")
    if not cur.fetchone():
        cur.execute("CREATE DATABASE mlorch;")
        print("✓ Database 'mlorch' created")
    else:
        print("✓ Database 'mlorch' already exists")
    
    # Create mlorch user if it doesn't exist
    try:
        cur.execute("CREATE USER mlorch WITH PASSWORD %s;", (password,))
        print("✓ User 'mlorch' created")
    except psycopg2.errors.DuplicateObject:
        print("✓ User 'mlorch' already exists")
        # Update password to ensure it's correct
        cur.execute("ALTER USER mlorch WITH PASSWORD %s;", (password,))
        print("✓ Password updated for user 'mlorch'")
    
    # Grant privileges
    cur.execute("GRANT ALL PRIVILEGES ON DATABASE mlorch TO mlorch;")
    print("✓ Privileges granted")
    
    # Set search_path for mlorch user
    cur.execute("GRANT ALL ON SCHEMA public TO mlorch;")
    cur.execute("ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO mlorch;")
    
    conn.commit()
    cur.close()
    conn.close()
    
    print("\n" + "=" * 60)
    print("PostgreSQL setup complete!")
    print("=" * 60)
    print(f"\nConnection string: postgresql://mlorch:{password}@localhost:5432/mlorch")
    print("\nYou can now use this connection string in your .env file:")
    print(f"  DATABASE_URL=postgresql://mlorch:{password}@localhost:5432/mlorch")
    
    return password

if __name__ == "__main__":
    setup_mlorch()