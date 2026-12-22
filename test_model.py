
from ollama import chat
from pydantic import BaseModel, Field, model_validator
import json

# 1. Define a database column
class Column(BaseModel):
    name: str
    data_type: str

    nullable: bool
    primary_key: bool
    unique: bool

    references_table: str | None
    references_column: str | None

    @model_validator(mode="after")
    def validate_foreign_key(self):
        # A foreign key must specify both its table and column.
        if bool(self.references_table) != bool(self.references_column):
            raise ValueError(
                "Foreign key must specify both referenced table and column"
            )

        # A primary key should not reference another table.
        if self.primary_key and self.references_table:
            raise ValueError(
                "A primary key cannot be a foreign key in this project"
            )

        return self


# 2. Define a database table
class Table(BaseModel):
    name: str
    columns: list[Column]

    # Supports constraints involving multiple columns.
    unique_constraints: list[list[str]] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_table(self):
        column_names = [column.name for column in self.columns]

        if len(column_names) != len(set(column_names)):
            raise ValueError(f"Duplicate columns in table: {self.name}")

        primary_keys = [
            column for column in self.columns if column.primary_key
        ]

        if len(primary_keys) != 1:
            raise ValueError(
                f"Table {self.name} must have exactly one primary key"
            )

        for constraint in self.unique_constraints:
            if not constraint or not set(constraint).issubset(column_names):
                raise ValueError(
                    f"Invalid unique constraint in table: {self.name}"
                )

        return self


# 3. Define the complete database schema
class DatabaseSchema(BaseModel):
    tables: list[Table]

    @model_validator(mode="after")
    def validate_relationships(self):
        table_names = [table.name for table in self.tables]

        if len(table_names) != len(set(table_names)):
            raise ValueError("Duplicate table names found")

        tables_by_name = {
            table.name: table for table in self.tables
        }

        # Check every foreign key against the actual schema.
        for table in self.tables:
            for column in table.columns:

                if column.references_table is None:
                    continue

                target_table = tables_by_name.get(
                    column.references_table
                )

                if target_table is None:
                    raise ValueError(
                        f"Referenced table does not exist: "
                        f"{column.references_table}"
                    )

                target_columns = [
                    c.name for c in target_table.columns
                ]

                if column.references_column not in target_columns:
                    raise ValueError(
                        f"Referenced column does not exist: "
                        f"{column.references_table}."
                        f"{column.references_column}"
                    )

        return self
def validate_required_tables(database, required_tables):

    generated_tables = {
        table.name for table in database.tables
    }

    missing_tables = required_tables - generated_tables

    if missing_tables:
        raise ValueError(
            f"Missing required tables: {missing_tables}"
        )

    print("All required tables are present.")

# 4. Describe the database we want
prompt = """
You are an expert database architect.

Design a complete university management database.

IMPORTANT:
You MUST generate exactly these 5 tables:
1. departments
2. teachers
3. courses
4. students
5. enrollments

Do not omit any table.

Requirements:

1. Every table must have exactly one primary key.
2. Primary keys must not reference other tables.
3. Foreign keys must use separate references_table
   and references_column fields.
4. Teachers belong to departments.
5. Courses belong to departments and are taught by teachers.
6. Students can enroll in multiple courses.
7. Enrollments connect students and courses.
8. A student must not have duplicate enrollment
   records for the same course.
9. Use appropriate data types and nullable values.
10. Use an empty list for unique_constraints when
    no multi-column unique constraint is required.

Return all five tables with their columns,
relationships, and constraints.
"""

# 5. Ask Ollama for structured output
print("Generating database schema...")

response = chat(
    model="qwen3:4b",
    messages=[
        {
            "role": "user",
            "content": prompt
        }
    ],
    format=DatabaseSchema.model_json_schema(),
    options={
        "temperature": 0
    }
)


# 6. Validate the generated JSON
database = DatabaseSchema.model_validate_json(
    response.message.content
)
required_tables = {
    "departments",
    "teachers",
    "courses",
    "students",
    "enrollments"
}

validate_required_tables(database, required_tables)

# 7. Display the result
with open("schema.json", "w", encoding="utf-8") as file:
    json.dump(database.model_dump(), file, indent=2)

print("Schema saved successfully to schema.json")
