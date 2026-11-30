"""Experiment data access operations."""
"""
OASIOS Experiment Repository.

Responsibilities:
    - Experiment creation and retrieval
    - Experiment metadata management
    - Experiment status management
    - Experiment lifecycle timestamps
    - Experiment deletion and counting
    - JSON configuration serialization
"""

import json
import uuid

from datetime import datetime, timezone
from typing import Any, Optional

from database.database import Database


class ExperimentRepository:
    """
    Repository responsible for experiment persistence.

    Database connections are managed externally through
    dependency injection.

    The repository does not create or close connections.
    """

    VALID_GENERATION_METHODS = {
        "speculative",
        "evidence_based",
        "genetic",
    }

    VALID_STATUSES = {
        "pending",
        "running",
        "completed",
        "failed",
        "cancelled",
    }

    ALLOWED_UPDATE_FIELDS = {
        "name",
        "description",
        "generation_method",
        "configuration",
        "random_seed",
    }

    def __init__(self, database: Database) -> None:

        if not isinstance(database, Database):
            raise TypeError(
                "database must be an instance of Database."
            )

        self.database = database

    # --------------------------------------------------------
    # INTERNAL UTILITIES
    # --------------------------------------------------------

    @staticmethod
    def _timestamp() -> str:
        """Return current UTC timestamp."""

        return (
            datetime.now(timezone.utc)
            .isoformat(timespec="milliseconds")
            .replace("+00:00", "Z")
        )

    @staticmethod
    def _serialize_configuration(
        configuration: Optional[dict],
    ) -> str:
        """Serialize experiment configuration."""

        if configuration is None:
            configuration = {}

        if not isinstance(configuration, dict):
            raise TypeError(
                "configuration must be a dictionary."
            )

        try:
            return json.dumps(
                configuration,
                ensure_ascii=False,
            )

        except (TypeError, ValueError) as exc:
            raise ValueError(
                f"Invalid experiment configuration: {exc}"
            ) from exc

    @staticmethod
    def _deserialize_experiment(row: Any) -> Optional[dict]:
        """Convert SQLite row into Python dictionary."""

        if row is None:
            return None

        experiment = dict(row)

        try:
            experiment["configuration"] = json.loads(
                experiment.pop("configuration_json")
            )

        except (json.JSONDecodeError, TypeError) as exc:
            raise ValueError(
                "Invalid configuration JSON in database."
            ) from exc

        return experiment

    def _validate_generation_method(
        self,
        generation_method: str,
    ) -> None:
        """Validate generation method."""

        if generation_method not in self.VALID_GENERATION_METHODS:
            raise ValueError(
                f"Invalid generation method: {generation_method}"
            )

    def _validate_status(self, status: str) -> None:
        """Validate experiment status."""

        if status not in self.VALID_STATUSES:
            raise ValueError(
                f"Invalid experiment status: {status}"
            )

    # --------------------------------------------------------
    # CREATE
    # --------------------------------------------------------

    def create(
        self,
        name: str,
        generation_method: str,
        description: Optional[str] = None,
        configuration: Optional[dict] = None,
        random_seed: Optional[int] = None,
    ) -> dict:
        """
        Create a new experiment.

        Returns:
            Created experiment as a dictionary.
        """

        if not isinstance(name, str) or not name.strip():
            raise ValueError(
                "Experiment name must be a non-empty string."
            )

        self._validate_generation_method(
            generation_method
        )

        configuration_json = self._serialize_configuration(
            configuration
        )

        experiment_id = str(uuid.uuid4())

        self.database.execute(
            """
            INSERT INTO experiments (
                id,
                name,
                description,
                generation_method,
                configuration_json,
                random_seed
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                experiment_id,
                name.strip(),
                description,
                generation_method,
                configuration_json,
                random_seed,
            ),
        )

        return self.get_by_id(experiment_id)

    # --------------------------------------------------------
    # READ
    # --------------------------------------------------------

    def get_by_id(
        self,
        experiment_id: str,
    ) -> Optional[dict]:
        """Retrieve experiment by ID."""

        row = self.database.fetchone(
            """
            SELECT *
            FROM experiments
            WHERE id = ?
            """,
            (experiment_id,),
        )

        return self._deserialize_experiment(row)

    def get_all(
        self,
        limit: Optional[int] = None,
        offset: int = 0,
    ) -> list:
        """Retrieve all experiments with optional pagination."""

        if limit is not None and limit <= 0:
            raise ValueError("limit must be positive.")

        if offset < 0:
            raise ValueError("offset cannot be negative.")

        query = """
            SELECT *
            FROM experiments
            ORDER BY created_at DESC, id
        """

        parameters = ()

        if limit is not None:
            query += " LIMIT ? OFFSET ?"
            parameters = (limit, offset)

        elif offset:
            query += " LIMIT -1 OFFSET ?"
            parameters = (offset,)

        rows = self.database.fetchall(
            query,
            parameters,
        )

        return [
            self._deserialize_experiment(row)
            for row in rows
        ]

    def get_by_status(
        self,
        status: str,
    ) -> list:
        """Retrieve experiments matching a status."""

        self._validate_status(status)

        rows = self.database.fetchall(
            """
            SELECT *
            FROM experiments
            WHERE status = ?
            ORDER BY created_at DESC, id
            """,
            (status,),
        )

        return [
            self._deserialize_experiment(row)
            for row in rows
        ]

    # --------------------------------------------------------
    # UPDATE
    # --------------------------------------------------------

    def update(
        self,
        experiment_id: str,
        **updates: Any,
    ) -> Optional[dict]:
        """
        Update experiment metadata.

        Supported fields:
            name
            description
            generation_method
            configuration
            random_seed
        """

        if not updates:
            return self.get_by_id(experiment_id)

        invalid_fields = (
            set(updates) - self.ALLOWED_UPDATE_FIELDS
        )

        if invalid_fields:
            raise ValueError(
                f"Unsupported update fields: "
                f"{sorted(invalid_fields)}"
            )

        if "name" in updates:
            name = updates["name"]

            if not isinstance(name, str) or not name.strip():
                raise ValueError(
                    "Experiment name must be a non-empty string."
                )

            updates["name"] = name.strip()

        if "generation_method" in updates:
            self._validate_generation_method(
                updates["generation_method"]
            )

        if "configuration" in updates:
            updates["configuration"] = (
                self._serialize_configuration(
                    updates["configuration"]
                )
            )

        column_mapping = {
            "name": "name",
            "description": "description",
            "generation_method": "generation_method",
            "configuration": "configuration_json",
            "random_seed": "random_seed",
        }

        assignments = []
        parameters = []

        for field, value in updates.items():

            column = column_mapping[field]

            assignments.append(f"{column} = ?")
            parameters.append(value)

        assignments.append("updated_at = ?")
        parameters.append(self._timestamp())

        parameters.append(experiment_id)

        query = f"""
            UPDATE experiments
            SET {", ".join(assignments)}
            WHERE id = ?
        """

        cursor = self.database.execute(
            query,
            tuple(parameters),
        )

        if cursor.rowcount == 0:
            return None

        return self.get_by_id(experiment_id)

    # --------------------------------------------------------
    # STATUS MANAGEMENT
    # --------------------------------------------------------

    def update_status(
        self,
        experiment_id: str,
        status: str,
    ) -> Optional[dict]:
        """
        Update experiment execution status.

        Lifecycle timestamps are maintained automatically.
        """

        self._validate_status(status)

        timestamp = self._timestamp()

        row = self.database.execute(
            """
            UPDATE experiments

            SET
                status = ?,

                updated_at = ?,

                started_at = CASE
                    WHEN ? = 'running'
                    THEN COALESCE(started_at, ?)
                    ELSE started_at
                END,

                completed_at = CASE
                    WHEN ? IN ('completed', 'failed', 'cancelled')
                    THEN ?
                    WHEN ? IN ('pending', 'running')
                    THEN NULL
                    ELSE completed_at
                END

            WHERE id = ?
            """,
            (
                status,
                timestamp,
                status,
                timestamp,
                status,
                timestamp,
                status,
                experiment_id,
            ),
        )

        if row.rowcount == 0:
            return None

        return self.get_by_id(experiment_id)

    def start(
        self,
        experiment_id: str,
    ) -> Optional[dict]:
        """Mark experiment as running."""

        return self.update_status(
            experiment_id,
            "running",
        )

    def complete(
        self,
        experiment_id: str,
    ) -> Optional[dict]:
        """Mark experiment as completed."""

        return self.update_status(
            experiment_id,
            "completed",
        )

    def fail(
        self,
        experiment_id: str,
    ) -> Optional[dict]:
        """Mark experiment as failed."""

        return self.update_status(
            experiment_id,
            "failed",
        )

    # --------------------------------------------------------
    # DELETE
    # --------------------------------------------------------

    def delete(
        self,
        experiment_id: str,
    ) -> bool:
        """
        Delete experiment.

        Foreign key constraints prevent deletion when
        dependent records exist.
        """

        cursor = self.database.execute(
            """
            DELETE FROM experiments
            WHERE id = ?
            """,
            (experiment_id,),
        )

        return cursor.rowcount > 0

    # --------------------------------------------------------
    # COUNT AND EXISTENCE
    # --------------------------------------------------------

    def count(
        self,
        status: Optional[str] = None,
    ) -> int:
        """Count all experiments or filter by status."""

        if status is not None:

            self._validate_status(status)

            row = self.database.fetchone(
                """
                SELECT COUNT(*) AS total
                FROM experiments
                WHERE status = ?
                """,
                (status,),
            )

        else:

            row = self.database.fetchone(
                """
                SELECT COUNT(*) AS total
                FROM experiments
                """
            )

        return row["total"]

    def exists(
        self,
        experiment_id: str,
    ) -> bool:
        """Check whether an experiment exists."""

        row = self.database.fetchone(
            """
            SELECT 1
            FROM experiments
            WHERE id = ?
            """,
            (experiment_id,),
        )

        return row is not None
