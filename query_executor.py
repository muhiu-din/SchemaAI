
import sqlite3
from pathlib import Path

from sql_validator import validate_sql


DATABASE_NAME = "university.db"
MAX_ROWS = 1000


def execute_query(sql, parameters=(), database_path=DATABASE_NAME):

    # 1. Validate SQL before connecting
    validate_sql(sql)

    # 2. Resolve the selected database path
    database_uri = (
        Path(database_path).resolve().as_uri() + "?mode=ro"
    )

    # 3. Open the database in read-only mode
    connection = sqlite3.connect(
        database_uri,
        uri=True,
        timeout=5
    )

    try:
        # 4. Enable additional read-only protection
        connection.execute("PRAGMA query_only = ON")

        cursor = connection.cursor()

        # 5. Execute the validated query
        cursor.execute(sql, parameters)

        # 6. Get column names
        columns = [
            description[0]
            for description in cursor.description
        ] if cursor.description else []

        # 7. Limit returned records
        rows = cursor.fetchmany(MAX_ROWS + 1)

        truncated = len(rows) > MAX_ROWS
        rows = rows[:MAX_ROWS]

        return {
            "columns": columns,
            "rows": rows,
            "truncated": truncated
        }

    finally:
        connection.close()


if __name__ == "__main__":

    query = """
    SELECT
        students.name AS student,
        courses.name AS course
    FROM enrollments
    JOIN students
        ON enrollments.student_id = students.student_id
    JOIN courses
        ON enrollments.course_id = courses.course_id
    """

    result = execute_query(query)

    print("\nQUERY RESULTS\n")
    print("Columns:", result["columns"])

    for row in result["rows"]:
        print(row)

    print("\nResults truncated:", result["truncated"])
