"""Export a Neo4j graph snapshot without changing the database.

Install the official Neo4j Python driver first: python -m pip install neo4j
Pass connection details through environment variables or command-line options.
The exporter preserves graph properties, labels, relationship types and direction.
Neo4j element IDs are used only to join nodes and relationships within one export.
"""

import argparse
import json
import os
from pathlib import Path

from neo4j import GraphDatabase, READ_ACCESS


def json_value(value):
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, list):
        return [json_value(item) for item in value]
    if isinstance(value, dict):
        return {key: json_value(item) for key, item in value.items()}
    if hasattr(value, "isoformat"):
        return value.isoformat()
    raise TypeError(f"Unsupported Neo4j property value: {type(value).__name__}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--uri", default=os.environ.get("NEO4J_URI", "bolt://localhost:7687"))
    parser.add_argument("--database", default=os.environ.get("NEO4J_DATABASE", "neo4j"))
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()

    username = os.environ.get("NEO4J_USER")
    password = os.environ.get("NEO4J_PASSWORD")
    if bool(username) != bool(password):
        parser.error("Set both NEO4J_USER and NEO4J_PASSWORD, or neither for an auth-disabled local database.")
    auth = (username, password) if username else None

    with GraphDatabase.driver(args.uri, auth=auth) as driver:
        with driver.session(database=args.database, default_access_mode=READ_ACCESS) as session:
            nodes = [json_value(dict(record)) for record in session.run(
                "MATCH (n) RETURN elementId(n) AS id, labels(n) AS labels, properties(n) AS properties ORDER BY id"
            )]
            edges = [json_value(dict(record)) for record in session.run(
                "MATCH (a)-[r]->(b) RETURN elementId(r) AS id, elementId(a) AS source, "
                "elementId(b) AS target, type(r) AS type, properties(r) AS properties ORDER BY id"
            )]

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8", newline="\n") as out:
        json.dump({"database": args.database, "nodes": nodes, "relationships": edges}, out,
                  ensure_ascii=False, indent=2)
        out.write("\n")
    print(f"Exported {len(nodes)} nodes and {len(edges)} relationships to {args.output}")


if __name__ == "__main__":
    main()
