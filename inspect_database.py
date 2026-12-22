
import sqlite3


connection = sqlite3.connect("university.db")


# 1. Get all database tables
tables = connection.execute(
    """
    SELECT name
    FROM sqlite_master
    WHERE type = 'table'
    AND name NOT LIKE 'sqlite_%'
    ORDER BY name
    """
).fetchall()


print("\nDATABASE TABLES\n")


for table in tables:

    table_name = table[0]

    print(f"\nTable: {table_name}")

    # 2. Inspect columns
    columns = connection.execute(
        f'PRAGMA table_info("{table_name}")'
    ).fetchall()

    print("\nColumns:")

    for column in columns:

        print(
            f"  {column[1]}, "
            f"Type: {column[2]}, "
            f"Not Null: {bool(column[3])}, "
            f"Default: {column[4]}, "
            f"Primary Key: {column[5]}"
        )

    # 3. Inspect foreign keys
    foreign_keys = connection.execute(
        f'PRAGMA foreign_key_list("{table_name}")'
    ).fetchall()

    print("\nForeign Keys:")

    if foreign_keys:

        for fk in foreign_keys:

            print(
                f"  {fk[3]} -> "
                f"{fk[2]}.{fk[4]}"
            )

    else:
        print("  None")

    # 4. Inspect unique indexes
    indexes = connection.execute(
        f'PRAGMA index_list("{table_name}")'
    ).fetchall()

    unique_indexes = [
        index for index in indexes if index[2]
    ]

    print("\nUnique Constraints:")

    if unique_indexes:

        for index in unique_indexes:

            index_name = index[1]

            index_columns = connection.execute(
                f'PRAGMA index_info("{index_name}")'
            ).fetchall()

            column_names = [
                item[2] for item in index_columns
            ]

            print(
                f"  {', '.join(column_names)}"
            )

    else:
        print("  None")


# 5. Check foreign key integrity
print("\nFOREIGN KEY INTEGRITY CHECK\n")

errors = connection.execute(
    "PRAGMA foreign_key_check"
).fetchall()

if errors:
    print("Foreign key violations found:")

    for error in errors:
        print(error)

else:
    print("No foreign key violations found.")


connection.close()
