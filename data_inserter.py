
import sqlite3


def insert_sample_data():

    connection = sqlite3.connect("university.db")

    try:
        # Enable foreign key enforcement
        connection.execute("PRAGMA foreign_keys = ON")

        cursor = connection.cursor()

        # 1. Insert departments
        cursor.executemany(
            """
            INSERT INTO departments (department_id, name)
            VALUES (?, ?)
            """,
            [
                (1, "Computer Science"),
                (2, "Artificial Intelligence"),
                (3, "Software Engineering")
            ]
        )

        # 2. Insert teachers
        cursor.executemany(
            """
            INSERT INTO teachers
            (teacher_id, name, department_id)
            VALUES (?, ?, ?)
            """,
            [
                (1, "Ali Ahmed", 1),
                (2, "Sara Khan", 2),
                (3, "Usman Malik", 3),
                (4, "Ayesha Noor", 1),
                (5, "Hamza Tariq", 2)
            ]
        )

        # 3. Insert courses
        cursor.executemany(
            """
            INSERT INTO courses
            (course_id, name, department_id, teacher_id)
            VALUES (?, ?, ?, ?)
            """,
            [
                (1, "Database Systems", 1, 1),
                (2, "Machine Learning", 2, 2),
                (3, "Web Development", 3, 3),
                (4, "Data Structures", 1, 4),
                (5, "Deep Learning", 2, 5)
            ]
        )

        # 4. Insert students
        cursor.executemany(
            """
            INSERT INTO students
            (student_id, name, email)
            VALUES (?, ?, ?)
            """,
            [
                (1, "Ahmed Raza", "ahmed@example.com"),
                (2, "Fatima Ali", "fatima@example.com"),
                (3, "Bilal Hassan", "bilal@example.com"),
                (4, "Zainab Shah", "zainab@example.com"),
                (5, "Hassan Akram", "hassan@example.com")
            ]
        )

        # 5. Insert enrollments
        cursor.executemany(
            """
            INSERT INTO enrollments
            (enrollment_id, student_id, course_id)
            VALUES (?, ?, ?)
            """,
            [
                (1, 1, 1),
                (2, 1, 2),
                (3, 2, 1),
                (4, 2, 3),
                (5, 3, 2),
                (6, 3, 5),
                (7, 4, 3),
                (8, 5, 4)
            ]
        )

        connection.commit()

        print("SAMPLE DATA INSERTED SUCCESSFULLY!")

    except sqlite3.Error as error:

        connection.rollback()

        print("DATA INSERTION FAILED!")
        print("Error:", error)

        raise

    finally:
        connection.close()


if __name__ == "__main__":
    insert_sample_data()
