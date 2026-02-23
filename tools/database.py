"""Database tools — real SQLAlchemy. Supports PostgreSQL, MySQL, SQLite."""
from config.validator import validate

REQUIRES = ["tools.database.connections.default"]

SCHEMAS = [
    {"name": "db_run_query", "description": "Execute a SQL query. SELECT returns markdown table (limit 100 rows). INSERT/UPDATE/DELETE returns rows affected.", "risk_level": "write",
     "input_schema": {"type": "object", "properties": {"query": {"type": "string", "description": "SQL query to execute"}, "connection_name": {"type": "string", "description": "Connection name from config. Default: 'default'"}}, "required": ["query"]}},
    {"name": "db_get_schema", "description": "Inspect table schema: columns, types, constraints, indexes.", "risk_level": "read",
     "input_schema": {"type": "object", "properties": {"table": {"type": "string", "description": "Table name to inspect"}, "connection_name": {"type": "string"}}, "required": ["table"]}},
    {"name": "db_explain_query", "description": "Run EXPLAIN ANALYZE on a query to show execution plan.", "risk_level": "read",
     "input_schema": {"type": "object", "properties": {"query": {"type": "string"}, "connection_name": {"type": "string"}}, "required": ["query"]}},
    {"name": "db_list_tables", "description": "List all tables in the database.", "risk_level": "read",
     "input_schema": {"type": "object", "properties": {"connection_name": {"type": "string"}}, "required": []}},
]

_engines = {}

def _get_engine(connection_name: str = "default"):
    if connection_name not in _engines:
        from sqlalchemy import create_engine
        from config.loader import load_config
        cfg = load_config()
        import os
        url = None
        if connection_name == "default":
            url = os.environ.get("DATABASE_URL", "") or cfg.get("tools", {}).get("database", {}).get("connections", {}).get("default", "")
        else:
            url = cfg.get("tools", {}).get("database", {}).get("connections", {}).get(connection_name, "")
        if not url:
            from config.validator import ConfigError
            raise ConfigError(f"Database connection '{connection_name}' not configured.\nSet tools.database.connections.{connection_name} in ~/.clawd/config.yaml or DATABASE_URL env var.")
        _engines[connection_name] = create_engine(url)
    return _engines[connection_name]

def _is_read_query(query: str) -> bool:
    stripped = query.strip().upper()
    return stripped.startswith("SELECT") or stripped.startswith("EXPLAIN") or stripped.startswith("SHOW") or stripped.startswith("DESCRIBE")

def execute_db_run_query(query: str, connection_name: str = "default") -> str:
    try:
        from sqlalchemy import text
        engine = _get_engine(connection_name)
        with engine.connect() as conn:
            result = conn.execute(text(query))
            if _is_read_query(query):
                rows = result.fetchmany(100)
                if not rows:
                    return "Query returned 0 rows."
                cols = list(result.keys())
                # Format as markdown table
                header = "| " + " | ".join(str(c) for c in cols) + " |"
                sep = "| " + " | ".join("---" for _ in cols) + " |"
                lines = [header, sep]
                for row in rows:
                    lines.append("| " + " | ".join(str(v)[:50] for v in row) + " |")
                total = f"\n({len(rows)} rows" + (", limited to 100)" if len(rows) == 100 else ")")
                return "\n".join(lines) + total
            else:
                conn.commit()
                return f"Query executed successfully. Rows affected: {result.rowcount}"
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"

def execute_db_get_schema(table: str, connection_name: str = "default") -> str:
    try:
        from sqlalchemy import inspect
        engine = _get_engine(connection_name)
        insp = inspect(engine)
        if table not in insp.get_table_names():
            return f"ERROR: Table '{table}' not found."
        cols = insp.get_columns(table)
        pk = insp.get_pk_constraint(table)
        indexes = insp.get_indexes(table)
        fks = insp.get_foreign_keys(table)
        lines = [f"Schema for table '{table}':\n", "Columns:"]
        for c in cols:
            nullable = "NULL" if c.get("nullable", True) else "NOT NULL"
            default = f" DEFAULT {c['default']}" if c.get("default") else ""
            lines.append(f"  {c['name']:25} {str(c['type']):20} {nullable}{default}")
        if pk and pk.get("constrained_columns"):
            lines.append(f"\nPrimary Key: {', '.join(pk['constrained_columns'])}")
        if indexes:
            lines.append("\nIndexes:")
            for idx in indexes:
                unique = "UNIQUE " if idx.get("unique") else ""
                lines.append(f"  {unique}{idx['name']}: ({', '.join(idx['column_names'])})")
        if fks:
            lines.append("\nForeign Keys:")
            for fk in fks:
                lines.append(f"  {', '.join(fk['constrained_columns'])} → {fk['referred_table']}.{', '.join(fk['referred_columns'])}")
        return "\n".join(lines)
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"

def execute_db_explain_query(query: str, connection_name: str = "default") -> str:
    try:
        from sqlalchemy import text
        engine = _get_engine(connection_name)
        dialect = engine.dialect.name
        if dialect == "postgresql":
            explain_query = f"EXPLAIN ANALYZE {query}"
        elif dialect == "mysql":
            explain_query = f"EXPLAIN {query}"
        else:
            explain_query = f"EXPLAIN QUERY PLAN {query}"
        with engine.connect() as conn:
            result = conn.execute(text(explain_query))
            rows = result.fetchall()
            return "\n".join(str(row[0]) if len(row) == 1 else " | ".join(str(v) for v in row) for row in rows)
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"

def execute_db_list_tables(connection_name: str = "default") -> str:
    try:
        from sqlalchemy import inspect
        engine = _get_engine(connection_name)
        insp = inspect(engine)
        tables = insp.get_table_names()
        if not tables:
            return "No tables found."
        return "Tables:\n" + "\n".join(f"  • {t}" for t in sorted(tables))
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"
