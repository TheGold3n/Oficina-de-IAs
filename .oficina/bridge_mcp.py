"""Buzón MCP compartido por canal. Requiere: pip install fastmcp."""

import sqlite3
from contextlib import closing
from pathlib import Path

from fastmcp import FastMCP


DB_PATH = Path(__file__).with_name("bridge_messages.db")
mcp = FastMCP("Shared Message Bridge")


def connect():
    connection = sqlite3.connect(DB_PATH, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute(
        """CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY,
            channel TEXT NOT NULL,
            from_agent TEXT NOT NULL,
            text TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            is_read INTEGER NOT NULL DEFAULT 0
        )"""
    )
    return connection


@mcp.tool
def post_message(channel: str, from_agent: str, text: str) -> dict:
    """Publica un mensaje en un canal y devuelve su identificador."""
    if not channel.strip() or not from_agent.strip() or not text.strip():
        raise ValueError("channel, from_agent y text no pueden estar vacíos")
    with closing(connect()) as connection, connection:
        cursor = connection.execute(
            "INSERT INTO messages (channel, from_agent, text) VALUES (?, ?, ?)",
            (channel, from_agent, text),
        )
        return {"message_id": cursor.lastrowid}


@mcp.tool
def check_inbox(channel: str) -> list[dict]:
    """Devuelve los mensajes sin leer del canal, en orden de llegada."""
    if not channel.strip():
        raise ValueError("channel no puede estar vacío")
    with closing(connect()) as connection:
        rows = connection.execute(
            """SELECT id, channel, from_agent, text, created_at
               FROM messages WHERE channel = ? AND is_read = 0 ORDER BY id""",
            (channel,),
        ).fetchall()
        return [dict(row) for row in rows]


@mcp.tool
def mark_read(message_id: int) -> dict:
    """Marca un mensaje como leído; indica si se actualizó."""
    with closing(connect()) as connection, connection:
        cursor = connection.execute(
            "UPDATE messages SET is_read = 1 WHERE id = ? AND is_read = 0",
            (message_id,),
        )
        return {"updated": cursor.rowcount == 1}


if __name__ == "__main__":
    mcp.run()
