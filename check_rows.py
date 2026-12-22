import sqlite3

connection = sqlite3.connect("university.db")

tables = connection.execute("""
    SELECT name
    FROM sqlite_master
    WHERE type = 'table'
    AND name NOT LIKE 'sqlite_%'
""").fetchall()

print("\nDATABASE ROW COUNTS\n")

for table in tables:
    table_name = table[0]

    result = connection.execute(
        f'SELECT COUNT(*) FROM "{table_name}"'
    ).fetchone()

    print(f"{table_name}: {result[0]} rows")

connection.close()