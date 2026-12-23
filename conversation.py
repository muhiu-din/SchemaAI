
import json
import re
import socket

from ollama import chat
from ollama._types import RequestError, ResponseError

from text_to_sql import ask_database
from backend.services.database_service import get_database_schema, get_database_path
from query_executor import execute_query, MAX_ROWS


MODEL_NAME = "qwen3:4b"

# Used by the standalone terminal interface.
# API sessions provide their own separate history.
conversation_history = []

active_database_name = None

MAX_HISTORY_MESSAGES = 10
MAX_CONTEXT_ROWS = 100
MAX_DISPLAY_ROWS = 20


def is_complete_dump_request(question):
    text = re.sub(r"[^a-z0-9]+", " ", question.lower())
    whole_database = any(phrase in text for phrase in (
        "in the database", "from the database", "database contents",
        "whole database", "entire database", "everything in the database",
    ))
    asks_all_values = any(phrase in text for phrase in (
        "all data", "all values", "all records", "all rows", "every record",
        "every row", "complete dump", "all the data", "everything you have",
    ))
    all_tables = bool(re.search(r"\ball\b.{0,40}\btables?\b|\btables?\b.{0,40}\ball\b", text))
    return (all_tables and asks_all_values) or (whole_database and asks_all_values)


def retrieve_all_tables(database_name):
    schema = get_database_schema(database_name)
    database_path = str(get_database_path(database_name))
    sections = []
    for table in schema["tables"]:
        name = table["name"]
        quoted = '"' + name.replace('"', '""') + '"'
        columns = table["columns"]
        pk = sorted((column for column in columns if column["primary_key_position"]),
                    key=lambda column: column["primary_key_position"])
        order = ", ".join('"' + column["name"].replace('"', '""') + '"' for column in pk) if pk else "rowid"
        count_result = execute_query(f"SELECT COUNT(*) AS total_rows FROM {quoted}", database_path=database_path)
        total = count_result["rows"][0][0]
        batches = []
        offset = 0
        while offset < total:
            # Each table is queried independently, and every SELECT remains
            # subject to SQLGlot validation and query_executor's 1000-row cap.
            result = execute_query(
                f"SELECT * FROM {quoted} ORDER BY {order} LIMIT {MAX_ROWS} OFFSET {offset}",
                database_path=database_path,
            )
            page_rows = [dict(zip(result["columns"], row)) for row in result["rows"]]
            batches.append({"batch": len(batches) + 1, "offset": offset,
                            "retrieved_rows": len(page_rows), "rows": page_rows})
            if not page_rows:
                break
            offset += len(page_rows)
        retrieved = sum(batch["retrieved_rows"] for batch in batches)
        section = {"table": name, "columns": [column["name"] for column in columns],
                   "total_rows": total, "retrieved_rows": retrieved,
                   "complete": retrieved == total, "batches": batches}
        sections.append(f"### Table: {name}\n```json\n{json.dumps(section, indent=2, default=str)}\n```")
    return "Complete database retrieval from " + database_name + ":\n\n" + "\n\n".join(sections)


def clean_model_response(content):

    content = re.sub(
        r"<think>.*?</think>",
        "",
        content,
        flags=re.DOTALL
    )

    return content.strip()


def get_recent_messages(history):

    return [
        {
            "role": message["role"],
            "content": str(message["content"])[:3000]
        }
        for message in history[-MAX_HISTORY_MESSAGES:]
        if message.get("role") in {"user", "assistant"}
    ]


def get_history_context(history):

    recent_history = get_recent_messages(history)

    if not recent_history:
        return "No previous conversation."

    return "\n".join(
        f'{message["role"].upper()}: {message["content"]}'
        for message in recent_history
    )


def classify_question(question, database_name, history):
    allowed = {"database_query", "schema_query", "database_change", "chat"}
    aliases = {"database": "database_query", "query": "database_query", "data_query": "database_query",
               "schema": "schema_query", "change": "database_change", "general": "chat", "conversation": "chat"}
    output_format = {"type": "object", "properties": {
        "intent": {"type": "string", "enum": sorted(allowed)},
        "standalone_question": {"type": "string"}},
        "required": ["intent", "standalone_question"], "additionalProperties": False}

    def fallback():
        text = question.strip().lower()
        if re.fullmatch(r"(?:hi|hello|hey|hiya|good morning|good afternoon|good evening)[!. ]*", text):
            return {"intent": "chat", "standalone_question": question}
        if re.search(r"\b(create|insert|update|delete|drop|alter|modify|remove)\b", text):
            return {"intent": "database_change", "standalone_question": question}
        if re.search(r"\b(primary key|foreign key|schema|column types?|indexes?)\b", text):
            return {"intent": "schema_query", "standalone_question": question}
        if re.search(r"\b(how many tables|list tables|table names)\b", text):
            return {"intent": "schema_query", "standalone_question": question}
        if re.search(r"\b(show|list|find|count|calculate|compute|average|sum|total|retrieve|fetch|select)\b", text):
            return {"intent": "database_query", "standalone_question": question}
        return {"intent": "chat", "standalone_question": question}

    system_prompt = ("Classify the message. Return only JSON matching the required schema. "
                     "Use database_query for records/aggregations, schema_query for structure, "
                     "database_change for mutations, chat otherwise. Rewrite question standalone.")
    user_prompt = f"Database: {database_name}\nRecent context: {get_history_context(history)}\nMessage: {question}"
    try:
        response = chat(model=MODEL_NAME, messages=[{"role": "system", "content": system_prompt},
                      {"role": "user", "content": user_prompt}], format=output_format,
                      options={"num_predict": 80, "temperature": 0, "repeat_penalty": 1.1})
        result = json.loads(clean_model_response(response.message.content))
        raw_intent = result.get("intent")
        normalized = re.sub(r"[\s-]+", "_", raw_intent.strip().lower()) if isinstance(raw_intent, str) else ""
        intent = aliases.get(normalized, normalized)
        standalone = result.get("standalone_question", question)
        if intent not in allowed or not isinstance(standalone, str):
            raise ValueError("Intent classifier returned malformed or unsupported JSON.")
        return {"intent": intent, "standalone_question": standalone}
    except (ResponseError, RequestError, ConnectionError, TimeoutError, socket.timeout,
            json.JSONDecodeError, AttributeError, TypeError, ValueError):
        return fallback()


def answer_general_question(question, history):

    messages = [
        {
            "role": "system",
            "content": """
You are SchemaAI, an AI-powered database assistant.

Your current capabilities are:

1. Execute read-only SELECT queries.
2. Retrieve and explain database records.
3. Inspect database schemas and table structures.
4. Explain SQL and database concepts.
5. Answer general questions.

You cannot directly create, modify, insert, update,
or delete database records through conversational SQL.

Never claim to perform an unsupported operation.
Answer naturally and helpfully.
"""
        }
    ]

    messages.extend(get_recent_messages(history))

    messages.append({
        "role": "user",
        "content": question
    })

    response = chat(
        model=MODEL_NAME,
        messages=messages,
        options={"temperature": 0}
    )

    return clean_model_response(
        response.message.content
    )


def answer_schema_question(question, database_name):

    schema = get_database_schema(database_name)

    schema_context = {
        "database": schema["database"],
        "table_count": schema["table_count"],
        "tables": [
            {
                "name": table["name"],
                "columns": table["columns"],
                "foreign_keys": table["foreign_keys"],
                "indexes": table["indexes"]
            }
            for table in schema["tables"]
        ]
    }

    messages = [
        {
            "role": "system",
            "content": """
You are SchemaAI's database schema assistant.

Answer questions using only the supplied database schema.

You can explain:
- Table names
- Column names and data types
- Primary and foreign keys
- Indexes
- Table and column counts

If the requested scope is ambiguous, ask the user
to clarify rather than guessing.

Do not invent tables or columns.
Schema information does not tell you how many
data records a table contains.
"""
        },
        {
            "role": "user",
            "content": f"""
Database schema:

{json.dumps(schema_context, indent=2, default=str)}

User question:
{question}
"""
        }
    ]

    response = chat(
        model=MODEL_NAME,
        messages=messages,
        options={"temperature": 0}
    )

    return clean_model_response(
        response.message.content
    )


def answer_database_question(question, database_name, history):

    result = ask_database(
        question=question,
        database_name=database_name
    )

    columns = result["columns"]
    rows = result["rows"]

    rows_as_dict = [
        dict(zip(columns, row))
        for row in rows[:MAX_CONTEXT_ROWS]
    ]

    result_context = {
        "columns": columns,
        "rows": rows_as_dict,
        "row_count": result["row_count"],
        "truncated": result["truncated"]
    }

    messages = [
        {
            "role": "system",
            "content": """
You are SchemaAI, a conversational database assistant.

Answer using the actual SQL query results provided.

Rules:
- Never invent database records or values.
- Never claim records exist if the result is empty.
- Explain results clearly and naturally.
- Mention if the results are truncated.
- If the results do not answer the question,
  explain why.
"""
        }
    ]

    messages.extend(get_recent_messages(history))

    messages.append({
        "role": "user",
        "content": f"""
Database question:
{question}

Executed SQL:
{result["generated_sql"]}

Actual database results:
{json.dumps(result_context, indent=2, default=str)}

Explain these results to the user.
"""
    })

    response = chat(
        model=MODEL_NAME,
        messages=messages,
        options={"temperature": 0}
    )

    answer = clean_model_response(
        response.message.content
    )

    output = (
        f"{answer}\n\n"
        f"Generated SQL:\n"
        f"```sql\n{result['generated_sql']}\n```"
    )

    if rows_as_dict:

        output += (
            "\n\nQuery results:\n"
            f"```json\n"
            f"{json.dumps(rows_as_dict[:MAX_DISPLAY_ROWS], indent=2, default=str)}\n"
            f"```"
        )

    else:
        output += "\n\nNo records returned."

    if result["truncated"]:
        output += (
            "\n\nNote: The query result was truncated "
            "by the configured row limit."
        )

    if len(rows) > MAX_CONTEXT_ROWS:
        output += (
            f"\n\nThe AI explanation used the first "
            f"{MAX_CONTEXT_ROWS} returned rows."
        )

    if len(rows) > MAX_DISPLAY_ROWS:
        output += (
            f"\n\nShowing the first {MAX_DISPLAY_ROWS} "
            f"records in the displayed preview."
        )

    return output


def reset_conversation(history=None):

    global active_database_name

    if history is None:
        conversation_history.clear()
        active_database_name = None

    else:
        history.clear()


def ask_model(question, database_name, history=None):

    global active_database_name

    if not question.strip():
        return ""

    # The standalone CLI uses its own global history.
    # API callers provide independent session histories.
    if history is None:

        if active_database_name != database_name:
            reset_conversation()
            active_database_name = database_name

        history = conversation_history

    if is_complete_dump_request(question):
        answer = retrieve_all_tables(database_name)
    else:
        routing = classify_question(
            question=question,
            database_name=database_name,
            history=history
        )
        intent = routing["intent"]
        standalone_question = routing["standalone_question"]

        if intent == "database_query":

            answer = answer_database_question(
                question=standalone_question,
                database_name=database_name,
                history=history
            )

        elif intent == "schema_query":

            answer = answer_schema_question(
                question=standalone_question,
                database_name=database_name
            )

        elif intent == "database_change":

            answer = (
                "This request requires modifying the database.\n\n"
                "The conversational SQL pipeline currently "
                "supports read-only SELECT queries only. "
                "Database modifications must go through "
                "SchemaAI's dedicated database management operations."
            )

        else:

            answer = answer_general_question(
                question=question,
                history=history
            )

    history.append({
        "role": "user",
        "content": question
    })

    history.append({
        "role": "assistant",
        "content": answer
    })

    return answer


if __name__ == "__main__":

    print("\nSchemaAI Conversational Database Agent")
    print("--------------------------------------")

    selected_database = input(
        "\nEnter database name: "
    ).strip()

    if not selected_database:
        print("Database name cannot be empty.")
        raise SystemExit(1)

    try:
        get_database_schema(selected_database)

    except (FileNotFoundError, ValueError) as error:
        print(f"\nDatabase error: {error}")
        raise SystemExit(1)

    print(f"\nConnected to: {selected_database}")
    print("\nType 'exit' to stop.")
    print("Type 'reset' to clear conversation memory.\n")

    while True:

        question = input("You: ").strip()

        if question.lower() in {"exit", "quit"}:
            print("\nConversation ended.")
            break

        if question.lower() == "reset":
            reset_conversation()
            print("\nConversation memory cleared.\n")
            continue

        if not question:
            continue

        try:

            answer = ask_model(
                question=question,
                database_name=selected_database
            )

            print(f"\nSchemaAI:\n{answer}\n")

        except Exception as error:
            print(f"\nError: {error}\n")
