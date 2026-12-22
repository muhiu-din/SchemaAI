
import sqlite3

connection = sqlite3.connect("university.db")

tables = [
    "departments",
    "teachers",
    "courses",
    "students",
    "enrollments"
]

print("\nDATABASE RECORD COUNTS\n")

for table in tables:

    result = connection.execute(
        f'SELECT COUNT(*) FROM "{table}"'
    ).fetchone()

    print(f"{table}: {result[0]} records")


print("\nSTUDENT ENROLLMENTS\n")

results = connection.execute(
    """
    SELECT
        students.name,
        courses.name
    FROM enrollments
    JOIN students
        ON enrollments.student_id = students.student_id
    JOIN courses
        ON enrollments.course_id = courses.course_id
    ORDER BY students.name
    """
).fetchall()

for student, course in results:
    print(f"{student} -> {course}")


connection.close()
