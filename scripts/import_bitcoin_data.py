import sys
from pathlib import Path

# Support direct execution from the repository root or scripts directory.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

import json
import urllib.error
import urllib.request

from backend.services.database_service import connect_database, get_database_path

DATABASE_NAME = "bitcoin_analytics"
BASE_URL = "https://mempool.space/api"

SCHEMA = """
CREATE TABLE IF NOT EXISTS blocks (
    hash TEXT PRIMARY KEY,
    height INTEGER NOT NULL UNIQUE,
    timestamp INTEGER NOT NULL,
    transaction_count INTEGER NOT NULL,
    size INTEGER NOT NULL,
    weight INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS transactions (
    txid TEXT PRIMARY KEY,
    block_hash TEXT NOT NULL REFERENCES blocks(hash),
    fee_sats INTEGER NOT NULL,
    size INTEGER NOT NULL,
    weight INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS transaction_inputs (
    txid TEXT NOT NULL REFERENCES transactions(txid),
    input_index INTEGER NOT NULL,
    prev_txid TEXT,
    prev_vout INTEGER,
    value_sats INTEGER,
    address TEXT,
    PRIMARY KEY (txid, input_index)
);
CREATE TABLE IF NOT EXISTS transaction_outputs (
    txid TEXT NOT NULL REFERENCES transactions(txid),
    output_index INTEGER NOT NULL,
    value_sats INTEGER NOT NULL,
    address TEXT,
    PRIMARY KEY (txid, output_index)
);
"""


def fetch(path):
    request = urllib.request.Request(BASE_URL + path, headers={"User-Agent": "SchemaAI Bitcoin importer/1.0"})
    with urllib.request.urlopen(request, timeout=30) as response:
        body = response.read()
    # Hash and height endpoints return plain text; block and transaction
    # endpoints return JSON.
    if path in ("/blocks/tip/height",) or path.startswith("/block-height/"):
        return body.decode("utf-8").strip()
    return json.loads(body)


def main():
    # Use SchemaAI's canonical database path and connection service. Creating this
    # dedicated analytics database is safe to repeat; tables and rows are idempotent.
    get_database_path(DATABASE_NAME).touch(exist_ok=True)
    connection = connect_database(DATABASE_NAME, read_only=False)
    counts = {"blocks": 0, "transactions": 0, "transaction_inputs": 0, "transaction_outputs": 0}
    try:
        connection.executescript(SCHEMA)
        tip = fetch("/blocks/tip/height")
        for height in range(int(tip) - 9, int(tip) + 1):
            block_hash = fetch(f"/block-height/{height}")
            block = fetch(f"/block/{block_hash}")
            txids = fetch(f"/block/{block_hash}/txids")[:25]
            cursor = connection.execute(
                "INSERT OR IGNORE INTO blocks VALUES (?, ?, ?, ?, ?, ?)",
                (block_hash, block["height"], block["timestamp"], block["tx_count"], block["size"], block["weight"]),
            )
            counts["blocks"] += cursor.rowcount
            for txid in txids:
                tx = fetch(f"/tx/{txid}")
                status = tx.get("status", {})
                # Skip a transaction if the API response does not confirm its block.
                if status.get("block_hash") != block_hash:
                    continue
                cursor = connection.execute(
                    "INSERT OR IGNORE INTO transactions VALUES (?, ?, ?, ?, ?)",
                    (txid, block_hash, tx.get("fee", 0), tx["size"], tx["weight"]),
                )
                counts["transactions"] += cursor.rowcount
                for i, vin in enumerate(tx.get("vin", [])):
                    prev = vin.get("prevout") or {}
                    cursor = connection.execute(
                        "INSERT OR IGNORE INTO transaction_inputs VALUES (?, ?, ?, ?, ?, ?)",
                        (txid, i, vin.get("txid"), vin.get("vout"), prev.get("value"), prev.get("scriptpubkey_address")),
                    )
                    counts["transaction_inputs"] += cursor.rowcount
                for i, vout in enumerate(tx.get("vout", [])):
                    cursor = connection.execute(
                        "INSERT OR IGNORE INTO transaction_outputs VALUES (?, ?, ?, ?)",
                        (txid, i, vout["value"], vout.get("scriptpubkey_address")),
                    )
                    counts["transaction_outputs"] += cursor.rowcount
            connection.commit()
        print(f"Database: {DATABASE_NAME}")
        for table, count in counts.items():
            print(f"{table}: {count} imported")
    except (urllib.error.URLError, TimeoutError, ValueError, KeyError) as exc:
        connection.rollback()
        raise RuntimeError(f"Bitcoin API import failed: {exc}") from exc
    finally:
        connection.close()


if __name__ == "__main__":
    main()
