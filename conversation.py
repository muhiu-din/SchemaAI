
import json
import re

from ollama import chat

from text_to_sql import ask_database
from backend.services.database_service import get_database_schema


MODEL_NAME = "qwen3:4b"

# Used by the standalone terminal interface.
# API sessions provide their own separate history.
conversation_history = []

active_database_name = None

MAX_HISTORY_MESSAGES = 10
MAX_CONTEXT_ROWS = 100
MAX_DISPLAY_ROWS = 20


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

    history_text = get_history_context(history)

    system_prompt = """
You are the intent router for SchemaAI.

Classify the latest user message into exactly one category:

1. database_query:
   Questions about retrieving, filtering, counting,
   or analyzing actual database records.

2. schema_query:
   Questions about tables, columns, data types,
   primary keys, foreign keys, indexes, or database structure.

3. database_change:
   Requests to create, modify, insert, update, delete,
   drop, backup, or restore database objects or records.

4. chat:
   Greetings, general conversation, or questions
   unrelated to retrieving database information.

Use conversation history to understand follow-up questions.

For database_query and schema_query, rewrite the latest
question into a complete standalone question.

Do not generate SQL.
Do not answer the user's question.

Return valid JSON in this exact structure:

{
    "intent": "database_query",
    "standalone_question": "Show all students."
}

The intent must be one of:
database_query, schema_query, database_change, chat.
"""

    user_prompt = f"""
Selected database: {database_name}

Previous conversation:
{history_text}

Latest user message:
{question}
"""

    response = chat(
        model=MODEL_NAME,
        messages=[
            {
                "role": "system",
                "content": system_prompt
            },
            {
                "role": "user",
                "content": user_prompt
            }
        ],
        format="json",
        options={"temperature": 0}
    )

    content = clean_model_response(
        response.message.content
    )

    try:
        result = json.loads(content)

    except json.JSONDecodeError:

        match = re.search(
            r"\{.*\}",
            content,
            re.DOTALL
        )

        if not match:
            raise ValueError(
                "Could not understand the question intent."
            )

        result = json.loads(match.group())

    allowed_intents = {
        "database_query",
        "schema_query",
        "database_change",
        "chat"
    }

    intent = result.get("intent")

    if intent not in allowed_intents:
        raise ValueError("Invalid intent returned by AI.")

    standalone_question = result.get(
        "standalone_question",
        question
    )

    if not isinstance(standalone_question, str):
        standalone_question = question

    return {
        "intent": intent,
        "standalone_question": standalone_question
    }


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
