
import json
import re

# 2. Convert SQL data types to SQLite-compatible types
def convert_data_type(data_type):

    data_type = data_type.upper().strip()

    if data_type.startswith("INT"):
        return "INTEGER"

    elif data_type.startswith("VARCHAR"):
        return "TEXT"

    elif data_type.startswith("CHAR"):
        return "TEXT"

    elif data_type.startswith("DECIMAL"):
        return "NUMERIC"

    elif data_type == "DATE":
        return "TEXT"

    elif data_type == "DATETIME":
        return "TEXT"

    elif data_type == "BOOLEAN":
        return "INTEGER"

    elif data_type == "TEXT":
        return "TEXT"

    elif data_type == "REAL":
        return "REAL"

    else:
        raise ValueError(f"Unsupported SQL data type: {data_type}")


# 3. Validate and quote SQL identifiers
def quote_identifier(name):

    if not isinstance(name, str) or not re.fullmatch(
        r"[A-Za-z_][A-Za-z0-9_]*", name
    ):
        raise ValueError(f"Invalid SQL identifier: {name}")

    return f'"{name}"'


# 4. Generate SQL for one table
def generate_table_sql(table):

    table_name = quote_identifier(table["name"])

    columns = table["columns"]

    column_definitions = []
    foreign_keys = []

    # Process each column
    for column in columns:

        column_name = quote_identifier(column["name"])

        data_type = convert_data_type(column["data_type"])

        definition = f"{column_name} {data_type}"

        # Primary key
        if column["primary_key"]:
            definition += " PRIMARY KEY"

        # Required column
        if not column["nullable"] :
            definition += " NOT NULL"

        # Unique column
        if column["unique"] and not column["primary_key"]:
            definition += " UNIQUE"

        column_definitions.append(definition)

        # Foreign key
        reference_table = column["references_table"]
        reference_column = column["references_column"]

        if reference_table is not None or reference_column is not None:

            if not reference_table or not reference_column:
                raise ValueError(
                    f"Incomplete foreign key in {table['name']}.{column['name']}"
                )

            foreign_key = (
                f"FOREIGN KEY ({column_name}) "
                f"REFERENCES {quote_identifier(reference_table)}"
                f"({quote_identifier(reference_column)})"
            )

            foreign_keys.append(foreign_key)

    # Composite unique constraints
    unique_constraints = []

    for constraint in table.get("unique_constraints", []):

        quoted_columns = [
            quote_identifier(column_name)
            for column_name in constraint
        ]

        unique_constraints.append(
            f"UNIQUE ({', '.join(quoted_columns)})"
        )

    # Combine all constraints
    all_definitions = (
        column_definitions
        + foreign_keys
        + unique_constraints
    )

    sql = (
        f"CREATE TABLE {table_name} (\n    "
        + ",\n    ".join(all_definitions)
        + "\n);"
    )

    return sql


# 5. Generate SQL for the complete database
def generate_database_sql(database_schema):

    sql_statements = []

    for table in database_schema["tables"]:

        sql = generate_table_sql(table)

        sql_statements.append(sql)

    return sql_statements


if __name__ == "__main__":

    with open("schema.json", "r", encoding="utf-8") as file:
        database_schema = json.load(file)

    sql_statements = generate_database_sql(database_schema)

    print("\nGENERATED SQL STATEMENTS\n")

    for sql in sql_statements:
        print(sql)
        print()