
import sqlite3

from sql_generator import generate_database_sql

# 1. Database file name
DATABASE_NAME = "university.db"


# 2. Create database and execute SQL
def create_database(schema):

    connection = sqlite3.connect(DATABASE_NAME)

    try:
        # Enable foreign key enforcement
        connection.execute("PRAGMA foreign_keys = ON")

        # Generate SQL statements
        sql_statements = generate_database_sql(schema)

        # Execute each CREATE TABLE statement
        for sql in sql_statements:
            print("\nExecuting SQL:")
            print(sql)

            connection.execute(sql)

        # Verify foreign key integrity
        errors = connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()

        if errors:
            raise ValueError(f"Foreign key errors: {errors}")

        connection.commit()

        print("\nDATABASE CREATED SUCCESSFULLY!")

        # Display created tables
        tables = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
            AND name NOT LIKE 'sqlite_%'
            ORDER BY name
            """
        ).fetchall()

        print("\nCreated Tables:")

        for table in tables:
            print("-", table[0])

    except Exception as error:

        connection.rollback()

        print("\nDATABASE CREATION FAILED!")
        print("Error:", error)

        raise

    finally:
        connection.close()


# 3. Read the generated schema
import json

with open("schema.json", "r", encoding="utf-8") as file:
    database_schema = json.load(file)


# 4. Build the database
create_database(database_schema)
