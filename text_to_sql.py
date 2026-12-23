
import json
import sqlite3
from ollama import chat

from query_executor import execute_query
from backend.services.database_service import (
    get_database_schema,
    get_database_path
)


MODEL_NAME = "qwen3:4b"


def generate_sql(question: str, database_name: str) -> str:

    if not question.strip():
        raise ValueError("Question cannot be empty.")

    # 1. Retrieve the selected database's actual schema.
    schema = get_database_schema(database_name)

    schema_description = json.dumps(
        schema,
        indent=2,
        ensure_ascii=False
    )

    # 2. Give the dynamic schema and question to Qwen3.
    prompt = f"""
You are an expert SQLite query generator.

Your task is to convert the user's question into
a valid SQLite SELECT query.

DATABASE SCHEMA:
{schema_description}

USER QUESTION:
{question}

RULES:
1. Generate only SELECT queries.
2. Use only tables and columns present in the schema.
3. Follow the foreign-key relationships.
4. Use appropriate JOIN operations when needed.
5. Never generate INSERT, UPDATE, DELETE, DROP,
   ALTER, CREATE, or other modification statements.
6. Do not invent table names or column names.
7. Return only the SQL query.
8. Do not include explanations or Markdown code fences.
9. Do not assume columns or relationships that are not in the schema.
10. Use SQLite-compatible syntax.

 /no_think
"""

    response = chat(
        model=MODEL_NAME,
        messages=[
            {
                "role": "user",
                "content": prompt
            }
        ],
        options={
            "temperature": 0
        }
    )

    sql = response.message.content.strip()

    # 3. Remove Markdown code fences if the model adds them.
    if sql.startswith("```"):
        lines = sql.splitlines()

        if lines[-1].strip() == "```":
            lines = lines[1:-1]
        else:
            lines = lines[1:]

        sql = "\n".join(lines).strip()

    return sql


def ask_database(question: str, database_name: str):

    # 1. Generate SQL using the selected database schema.
    generated_sql = generate_sql(
        question=question,
        database_name=database_name
    )

    # 2. Execute against the same selected database.
    database_path = get_database_path(database_name)

    # Models occasionally produce structurally invalid UNION queries. Check the
    # generated SELECT against SQLite and give the model one chance to repair it.
    for attempt in range(2):
        try:
            result = execute_query(
                sql=generated_sql,
                database_path=str(database_path)
            )
            break
        except (sqlite3.Error, ValueError) as error:
            if attempt:
                raise
            response = chat(
                model=MODEL_NAME,
                messages=[{
                    "role": "user",
                    "content": (
                        "Repair this SQLite query using only the supplied schema. "
                        "Return only one valid read-only SELECT query.\n"
                        f"Schema: {json.dumps(get_database_schema(database_name))}\n"
                        f"Query: {generated_sql}\nError: {error}"
                    )
                }],
                options={"temperature": 0}
            )
            generated_sql = response.message.content.strip()
            if generated_sql.startswith("```"):
                generated_sql = generated_sql.split("\n", 1)[1].rsplit("```", 1)[0].strip()

    return {
        "database": database_name,
        "question": question,
        "generated_sql": generated_sql,
        "columns": result["columns"],
        "rows": result["rows"],
        "row_count": len(result["rows"]),
        "truncated": result["truncated"]
    }


if __name__ == "__main__":

    selected_database = input(
        "\nEnter database name: "
    ).strip()

    question = input(
        "\nAsk your database a question: "
    ).strip()

    print("\nUSER QUESTION:")
    print(question)

    print("\nGENERATING SQL...")

    generated_sql = generate_sql(
        question,
        selected_database
    )

    print("\nGENERATED SQL:")
    print(generated_sql)

    print("\nEXECUTING QUERY...")

    database_path = get_database_path(selected_database)

    result = execute_query(
        generated_sql,
        database_path=str(database_path)
    )

    print("\nQUERY RESULTS:")
    print("Columns:", result["columns"])

    for row in result["rows"]:
        print(row)

    print("\nResults truncated:", result["truncated"])
