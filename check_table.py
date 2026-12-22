import sqlite3

connection = sqlite3.connect("university.db")

tables = connection.execute("""
    SELECT name, sql
    FROM sqlite_master
    WHERE type = 'table'
    AND name NOT LIKE 'sqlite_%'
    ORDER BY name
""").fetchall()

print("\nACTUAL DATABASE TABLE DEFINITIONS\n")

for table_name, sql in tables:
    print(f"\nTable: {table_name}")
    print(sql)

connection.close()