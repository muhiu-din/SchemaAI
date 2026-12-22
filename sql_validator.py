
import sqlglot
from sqlglot import exp


def validate_sql(sql):

    try:
        # 1. Parse the SQL using SQLite syntax
        statements = sqlglot.parse(
            sql,
            read="sqlite"
        )

        # 2. Reject empty SQL
        if not statements or statements[0] is None:
            raise ValueError("SQL query cannot be empty")

        # 3. Allow only one SQL statement
        if len(statements) != 1:
            raise ValueError(
                "Only one SQL statement is allowed"
            )

        # 4. Get the parsed SQL expression
        expression = statements[0]

        # 5. Allow only SELECT queries
        if not isinstance(expression, exp.Query):
            raise ValueError(
                "Only SELECT queries are allowed"
            )

        # 6. Reject SELECT INTO
        if expression.find(exp.Into):
            raise ValueError(
                "SELECT INTO is not allowed"
            )

        return True

    except sqlglot.errors.ParseError as error:

        raise ValueError(
            f"Invalid SQL syntax: {error}"
        )


if __name__ == "__main__":

    test_queries = [
        "SELECT * FROM students",
        "SELECT name FROM teachers",
        "DROP TABLE students",
        "DELETE FROM students",
        "UPDATE students SET name = 'Test'",
        "SELECT * FROM students; DROP TABLE students"
    ]

    for query in test_queries:

        print("\nQuery:", query)

        try:
            validate_sql(query)
            print("Status: ALLOWED")

        except ValueError as error:
            print("Status: REJECTED")
            print("Reason:", error)
