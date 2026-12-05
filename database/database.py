"""
OASIOS SQLite Database Manager.

Responsibilities:
    - SQLite connection management
    - Database initialization
    - Foreign key enforcement
    - Transaction management
    - Query execution
    - Error handling
"""

import sqlite3

from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Optional, Sequence


class DatabaseError(Exception):
    """Base exception for database-related errors."""


class DatabaseConnectionError(DatabaseError):
    """Raised when a database connection fails."""


class DatabaseTransactionError(DatabaseError):
    """Raised when a transaction fails."""


class Database:
    """
    Centralized SQLite database manager.

    Supports:
        - File-based databases
        - In-memory databases
        - Foreign key enforcement
        - Transaction management
        - Row-based query results
        - Context manager functionality
    """

    def __init__(
        self,
        database_path: str = "data/oasios.db",
        schema_path: Optional[str] = None,
        timeout: float = 30.0,
    ) -> None:

        if (
            isinstance(timeout, bool)
            or not isinstance(timeout, (int, float))
            or timeout < 0
        ):
            raise ValueError(
                "timeout must be a non-negative number."
            )

        self.database_path = (
            ":memory:"
            if database_path == ":memory:"
            else Path(database_path)
        )

        self.timeout = float(timeout)

        self.connection: Optional[sqlite3.Connection] = None

        self.schema_path = (
            Path(schema_path)
            if schema_path is not None
            else Path(__file__).resolve().parent / "schema.sql"
        )

        self._connect()

    # --------------------------------------------------------
    # CONNECTION MANAGEMENT
    # --------------------------------------------------------

    def _connect(self) -> None:
        """Establish SQLite connection."""

        try:

            if self.database_path != ":memory:":
                self.database_path.parent.mkdir(
                    parents=True,
                    exist_ok=True,
                )

            self.connection = sqlite3.connect(
                str(self.database_path),
                timeout=self.timeout,
                isolation_level=None,
            )

            self.connection.row_factory = sqlite3.Row

            self.connection.execute(
                "PRAGMA foreign_keys = ON"
            )

            self.connection.execute(
                f"PRAGMA busy_timeout = {int(self.timeout * 1000)}"
            )

        except (sqlite3.Error, OSError) as exc:

            if self.connection is not None:
                try:
                    self.connection.close()
                except sqlite3.Error:
                    pass

                self.connection = None

            raise DatabaseConnectionError(
                f"Failed to connect to database: {exc}"
            ) from exc

    def _require_connection(self) -> sqlite3.Connection:
        """Return active connection."""

        if not self.is_connected():
            raise DatabaseConnectionError(
                "Database connection is closed or unavailable."
            )

        return self.connection

    def close(self) -> None:
        """Close database connection."""

        if self.connection is not None:

            self.connection.close()
            self.connection = None

    def is_connected(self) -> bool:
        """Check whether database connection is active."""

        if self.connection is None:
            return False

        try:
            self.connection.execute("SELECT 1")
            return True

        except sqlite3.Error:
            return False

    # --------------------------------------------------------
    # DATABASE INITIALIZATION
    # --------------------------------------------------------

    def initialize(self) -> None:
        """
        Initialize database using schema.sql.

        Creates missing tables and indexes.
        Existing tables are preserved.
        """

        connection = self._require_connection()

        if not self.schema_path.exists():
            raise DatabaseError(
                f"Database schema not found: {self.schema_path}"
            )

        try:

            schema = self.schema_path.read_text(
                encoding="utf-8"
            )

            connection.executescript(schema)

            connection.execute(
                "PRAGMA foreign_keys = ON"
            )

            self.migrate()

        except (sqlite3.Error, OSError) as exc:

            raise DatabaseError(
                f"Database initialization failed: {exc}"
            ) from exc


    def get_schema_version(self) -> int:
        """Return highest applied migration version, or 0 if unversioned."""
        connection = self._require_connection()
        row = connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='schema_migrations'"
        ).fetchone()
        if row is None:
            return 0
        ver_row = connection.execute(
            "SELECT COALESCE(MAX(version), 0) AS v FROM schema_migrations"
        ).fetchone()
        return int(ver_row["v"]) if ver_row is not None else 0

    def migrate(self, migrations_dir: Optional[str | Path] = None) -> list[int]:
        """Apply pending numbered SQL migrations in-place without data loss."""
        connection = self._require_connection()
        mig_root = (
            Path(migrations_dir)
            if migrations_dir is not None
            else Path(__file__).resolve().parent / "migrations"
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                applied_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
            )
            """
        )
        if not mig_root.exists():
            return []

        applied_rows = connection.execute("SELECT version FROM schema_migrations").fetchall()
        applied = {int(r["version"]) for r in applied_rows}

        candidates: list[tuple[int, Path]] = []
        for sql_file in sorted(mig_root.glob("*.sql")):
            prefix = sql_file.stem.split("_", 1)[0]
            if prefix.isdigit():
                candidates.append((int(prefix), sql_file))
        candidates.sort(key=lambda item: item[0])

        newly_applied: list[int] = []
        for version, sql_file in candidates:
            if version in applied:
                continue
            sql_text = sql_file.read_text(encoding="utf-8")
            # executescript commits any open transaction first, then runs statements atomically
            connection.executescript(sql_text)
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute(
                "INSERT INTO schema_migrations (version, name) VALUES (?, ?)",
                (version, sql_file.name),
            )
            newly_applied.append(version)
        self._ensure_schema_upgrades()
        return newly_applied

    def _ensure_schema_upgrades(self) -> None:
        """Apply idempotent column renames and additions for existing databases."""
        connection = self._require_connection()
        sig_cols = {r["name"] for r in connection.execute("PRAGMA table_info(signals)").fetchall()}
        if sig_cols:
            if "confidence_score" in sig_cols and "classification_confidence" not in sig_cols:
                connection.execute("ALTER TABLE signals RENAME COLUMN confidence_score TO classification_confidence")
                sig_cols.add("classification_confidence")
            if "review_status_at_collection" not in sig_cols:
                connection.execute("ALTER TABLE signals ADD COLUMN review_status_at_collection TEXT NOT NULL DEFAULT 'unreviewed'")
            if "excluded" not in sig_cols:
                connection.execute("ALTER TABLE signals ADD COLUMN excluded INTEGER NOT NULL DEFAULT 0")
            if "excluded_reason" not in sig_cols:
                connection.execute("ALTER TABLE signals ADD COLUMN excluded_reason TEXT")

        for tbl in ("parameter_sets", "scenarios"):
            t_cols = {r["name"] for r in connection.execute(f"PRAGMA table_info({tbl})").fetchall()}
            if t_cols:
                if "excluded" not in t_cols:
                    connection.execute(f"ALTER TABLE {tbl} ADD COLUMN excluded INTEGER NOT NULL DEFAULT 0")
                if "excluded_reason" not in t_cols:
                    connection.execute(f"ALTER TABLE {tbl} ADD COLUMN excluded_reason TEXT")


    # --------------------------------------------------------
    # QUERY EXECUTION
    # --------------------------------------------------------

    def execute(
        self,
        query: str,
        parameters: Sequence = (),
    ) -> sqlite3.Cursor:
        """Execute SQL statement."""

        connection = self._require_connection()

        try:

            return connection.execute(
                query,
                parameters,
            )

        except sqlite3.Error as exc:

            raise DatabaseError(
                f"Database query failed: {exc}"
            ) from exc

    def executemany(
        self,
        query: str,
        parameters: Sequence,
    ) -> sqlite3.Cursor:
        """Execute SQL statement for multiple parameter sets."""

        connection = self._require_connection()

        try:

            return connection.executemany(
                query,
                parameters,
            )

        except sqlite3.Error as exc:

            raise DatabaseError(
                f"Database batch operation failed: {exc}"
            ) from exc

    def fetchone(
        self,
        query: str,
        parameters: Sequence = (),
    ) -> Optional[sqlite3.Row]:
        """Retrieve a single database record."""

        cursor = self.execute(
            query,
            parameters,
        )

        return cursor.fetchone()

    def fetchall(
        self,
        query: str,
        parameters: Sequence = (),
    ) -> list:
        """Retrieve all matching database records."""

        cursor = self.execute(
            query,
            parameters,
        )

        return cursor.fetchall()

    # --------------------------------------------------------
    # TRANSACTION MANAGEMENT
    # --------------------------------------------------------

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """
        Execute multiple operations in one transaction.

        Automatically commits on success.
        Automatically rolls back on failure.

        Nested transactions are not supported.
        """

        connection = self._require_connection()

        if connection.in_transaction:
            raise DatabaseTransactionError(
                "Nested transactions are not supported."
            )

        try:

            connection.execute("BEGIN IMMEDIATE")

            yield connection

            connection.commit()

        except Exception as exc:

            if connection.in_transaction:
                connection.rollback()

            if isinstance(exc, DatabaseError):
                raise

            raise DatabaseTransactionError(
                f"Transaction failed: {exc}"
            ) from exc

    # --------------------------------------------------------
    # DATABASE UTILITIES
    # --------------------------------------------------------

    def table_exists(self, table_name: str) -> bool:
        """Check whether a table exists."""

        result = self.fetchone(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
            AND name = ?
            """,
            (table_name,),
        )

        return result is not None

    def get_tables(self) -> list:
        """Return all user-defined database tables."""

        results = self.fetchall(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
            AND name NOT LIKE 'sqlite_%'
            ORDER BY name
            """
        )

        return [
            row["name"]
            for row in results
        ]

    def foreign_keys_enabled(self) -> bool:
        """Check SQLite foreign key enforcement."""

        result = self.fetchone(
            "PRAGMA foreign_keys"
        )

        return bool(result[0])

    def integrity_check(self) -> bool:
        """Perform SQLite integrity check."""

        result = self.fetchone(
            "PRAGMA integrity_check"
        )

        return (
            result is not None
            and result[0] == "ok"
        )

    # --------------------------------------------------------
    # CONTEXT MANAGER
    # --------------------------------------------------------

    def __enter__(self):
        self._require_connection()
        return self

    def __exit__(
        self,
        exc_type,
        exc_value,
        traceback,
    ):

        self.close()

        return False
