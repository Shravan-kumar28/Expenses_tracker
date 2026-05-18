from fastmcp import FastMCP
import psycopg2
import psycopg2.extras
import os
from datetime import datetime

mcp = FastMCP("ExpenseTracker")

DATABASE_URL = os.environ["DATABASE_URL"]  # Neon connection string

# ── DB INIT ────────────────────────────────────────────────────────────────────

def get_conn():
    return psycopg2.connect(DATABASE_URL)

def init_db():
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS expenses (
                    id          SERIAL PRIMARY KEY,
                    date        TEXT NOT NULL,
                    amount      REAL NOT NULL,
                    category    TEXT NOT NULL,
                    subcategory TEXT DEFAULT '',
                    note        TEXT DEFAULT '',
                    for_home    BOOLEAN DEFAULT FALSE
                )
            """)
        conn.commit()

init_db()

# ── TOOLS ──────────────────────────────────────────────────────────────────────

@mcp.tool()
def add_expense(date: str, amount: float, category: str, subcategory: str = "", note: str = "", for_home: bool = False) -> dict:
    """Add a new expense. Date format: DD/MM/YYYY. Set for_home=True if this expense is for home."""
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO expenses(date, amount, category, subcategory, note, for_home) VALUES (%s,%s,%s,%s,%s,%s) RETURNING id",
                (date, amount, category.upper(), subcategory.upper(), note, for_home)
            )
            new_id = cur.fetchone()[0]
        conn.commit()
    return {"status": "ok", "id": new_id}


@mcp.tool()
def list_expenses(start_date: str, end_date: str) -> list:
    """List expenses between two dates (inclusive). Date format: DD/MM/YYYY"""
    with get_conn() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute("""
                SELECT id, date, amount, category, subcategory, note, for_home
                FROM expenses
                WHERE to_date(date, 'DD/MM/YYYY') BETWEEN to_date(%s, 'DD/MM/YYYY') AND to_date(%s, 'DD/MM/YYYY')
                ORDER BY to_date(date, 'DD/MM/YYYY') ASC
            """, (start_date, end_date))
            return [dict(r) for r in cur.fetchall()]


@mcp.tool()
def update_expense(expense_id: int, date: str = None, amount: float = None, category: str = None, subcategory: str = None, note: str = None, for_home: bool = None) -> dict:
    """Update one or more fields of an existing expense by ID."""
    fields = []
    values = []
    if date        is not None: fields.append("date = %s");        values.append(date)
    if amount      is not None: fields.append("amount = %s");      values.append(amount)
    if category    is not None: fields.append("category = %s");    values.append(category.upper())
    if subcategory is not None: fields.append("subcategory = %s"); values.append(subcategory.upper())
    if note        is not None: fields.append("note = %s");        values.append(note)
    if for_home    is not None: fields.append("for_home = %s");    values.append(for_home)

    if not fields:
        return {"status": "error", "message": "No fields provided to update"}

    values.append(expense_id)
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(f"UPDATE expenses SET {', '.join(fields)} WHERE id = %s", values)
            if cur.rowcount == 0:
                return {"status": "error", "message": f"No expense found with id {expense_id}"}
        conn.commit()
    return {"status": "ok", "updated_id": expense_id}


@mcp.tool()
def delete_expense(expense_id: int) -> dict:
    """Delete an expense by ID."""
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM expenses WHERE id = %s", (expense_id,))
            if cur.rowcount == 0:
                return {"status": "error", "message": f"No expense found with id {expense_id}"}
        conn.commit()
    return {"status": "ok", "deleted_id": expense_id}


@mcp.tool()
def summarize(start_date: str, end_date: str, category: str = None) -> list:
    """Summarize expenses by category between two dates. Date format: DD/MM/YYYY"""
    with get_conn() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            query = """
                SELECT category, SUM(amount) AS total_amount
                FROM expenses
                WHERE to_date(date, 'DD/MM/YYYY') BETWEEN to_date(%s, 'DD/MM/YYYY') AND to_date(%s, 'DD/MM/YYYY')
            """
            params = [start_date, end_date]
            if category:
                query += " AND category = %s"
                params.append(category.upper())
            query += " GROUP BY category ORDER BY category ASC"
            cur.execute(query, params)
            return [dict(r) for r in cur.fetchall()]


if __name__ == "__main__":
    mcp.run(transport="sse", host="0.0.0.0", port=8000)