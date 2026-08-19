#!/usr/bin/env python
"""
Script to set PostgreSQL password and create mlorch database.
Run this AFTER PostgreSQL is started.
"""
import psycopg2
from psycopg2 import sql

# Connect with trust authentication (no password)
# Since pg_hba.conf should have trust for localhost
try:
    conn = psycopg2.connect(
        host='127.0.0.1',  # Use IPv4 explicitly
        port=5432,
        user='postgres',
        password=None,
        dbname='postgres',
    )
    cur = conn.cursor()
    
    # Set password for postgres user
    # Using md5 encoding for password storage (PostgreSQL standard)
    password = 'mlorch'
    cur.execute(
        "ALTER USER postgres WITH PASSWORD %s",
        (password,)
    )
    print(f"Password set for postgres user: {password}")
    
    # Create mlorch database if it doesn't exist
    cur.execute("SELECT 1 FROM pg_database WHERE datname = 'mlorch';")
    if not cur.fetchone():
        cur.execute("CREATE DATABASE mlorch OWNER postgres;")
        print("Database 'mlorch' created.")
    else:
        print("Database 'mlorch' already exists.")
    
    # Grant permissions
    cur.execute("GRANT ALL PRIVILEGES ON DATABASE mlorch TO postgres;")
    print("Privileges granted on mlorch database.")
    
    conn.commit()
    cur.close()
    conn.close()
    
    print("\nPostgreSQL configured successfully!")
    print(f"Connection string: postgresql://postgres:{password}@localhost:5432/mlorch")
    
except Exception as e:
    print(f"Error: {e}")
    print("\nMake sure PostgreSQL is running with trust authentication enabled.")
    print("Check pg_hba.conf has: host    all    all    127.0.0.1/32    trust")