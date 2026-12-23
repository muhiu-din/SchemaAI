import unittest
import json
import sqlite3
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import conversation


def model_response(content):
    return SimpleNamespace(message=SimpleNamespace(content=content))


class ClassifyQuestionTests(unittest.TestCase):
    def classify(self, content, question="hello"):
        with patch.object(conversation, "chat", return_value=model_response(content)):
            return conversation.classify_question(question, "bitcoin_analytics", [])

    def test_supported_intents(self):
        for intent in ("database_query", "schema_query", "database_change", "chat"):
            with self.subTest(intent=intent):
                result = self.classify('{"intent":"' + intent + '"}')
                self.assertEqual(result["intent"], intent)

    def test_intent_alias_does_not_raise_unbound_local(self):
        result = self.classify('{"intent":"database query", "standalone_question":"Show blocks"}')
        self.assertEqual(result, {"intent": "database_query", "standalone_question": "Show blocks"})

    def test_invalid_intent_retries_and_accepts_alias(self):
        responses = [model_response('{"intent":"unknown"}'), model_response('{"intent":"general"}')]
        with patch.object(conversation, "chat", side_effect=responses):
            result = conversation.classify_question("hello", "bitcoin_analytics", [])
        self.assertEqual(result["intent"], "chat")

    def test_unsupported_intent_falls_back(self):
        with patch.object(conversation, "chat", return_value=model_response('{"intent":"unknown"}')):
            result = conversation.classify_question("hello", "bitcoin_analytics", [])
        self.assertEqual(result["intent"], "chat")

    def test_empty_response_falls_back(self):
        with patch.object(conversation, "chat", return_value=model_response("")):
            result = conversation.classify_question("hello", "bitcoin_analytics", [])
        self.assertEqual(result["intent"], "chat")

    def test_ollama_failures_use_deterministic_fallback(self):
        from ollama._types import ResponseError
        failures = [ResponseError("prediction aborted", 500), ConnectionError("offline"), TimeoutError("timeout")]
        questions = ["hello", "How many tables are in this database?", "Show all transactions",
                     "Calculate average transaction fees", "Explain what a primary key is"]
        expected = ["chat", "schema_query", "database_query", "database_query", "schema_query"]
        for failure, question, intent in zip(failures + [failures[0], failures[1]], questions, expected):
            with self.subTest(question=question), patch.object(conversation, "chat", side_effect=failure):
                self.assertEqual(conversation.classify_question(question, "bitcoin_analytics", [])['intent'], intent)

    def test_full_database_request_wording(self):
        self.assertTrue(conversation.is_complete_dump_request("Show me all data and values you have in the database."))

    def test_bitcoin_tables_retrieved_independently(self):
        from backend.services.database_service import get_database_path, connect_database
        expected_tables = {"blocks", "transactions", "transaction_inputs", "transaction_outputs"}
        source = connect_database("bitcoin_analytics", read_only=True)
        try:
            expected = {name: source.execute(f' SELECT COUNT(*) FROM "{name}"').fetchone()[0]
                        for name in expected_tables}
        finally:
            source.close()
        output = conversation.retrieve_all_tables("bitcoin_analytics")
        self.assertNotIn("UNION ALL", output.upper())
        sections = [json.loads(part.split("```json\n", 1)[1].split("\n```", 1)[0])
                    for part in output.split("### Table: ")[1:]]
        self.assertEqual({section["table"] for section in sections}, expected_tables)
        for section in sections:
            self.assertEqual(section["total_rows"], expected[section["table"]])
            self.assertEqual(section["retrieved_rows"], expected[section["table"]])
            self.assertTrue(section["complete"])
            ids = [json.dumps(row, sort_keys=True) for batch in section["batches"] for row in batch["rows"]]
            self.assertEqual(len(ids), len(set(ids)))

    def test_pagination_over_1000_rows_has_no_gaps(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "fixture.db"
            connection = sqlite3.connect(path)
            connection.execute("CREATE TABLE sample (id INTEGER PRIMARY KEY, value TEXT)")
            connection.executemany("INSERT INTO sample VALUES (?, ?)", ((i, str(i)) for i in range(1005)))
            connection.commit()
            connection.close()
            schema = {"tables": [{"name": "sample", "columns": [
                {"name": "id", "primary_key_position": 1},
                {"name": "value", "primary_key_position": 0}]}]}
            with patch.object(conversation, "get_database_schema", return_value=schema), \
                 patch.object(conversation, "get_database_path", return_value=path):
                output = conversation.retrieve_all_tables("fixture")
            section = json.loads(output.split("```json\n", 1)[1].split("\n```", 1)[0])
            self.assertEqual([batch["retrieved_rows"] for batch in section["batches"]], [1000, 5])
            ids = [row["id"] for batch in section["batches"] for row in batch["rows"]]
            self.assertEqual(ids, list(range(1005)))


if __name__ == "__main__":
    unittest.main()
