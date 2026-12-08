"""Parameter storage and retrieval."""

"""
OASIOS Parameter Repository.

Responsibilities:
    - Parameter set creation and retrieval
    - Parameter configuration management
    - Generation metadata management
    - Parameter-to-experiment relationships
    - Parameter-to-signal relationships
    - Parameter set deletion and counting
    - JSON serialization and deserialization
"""

import json
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from database.database import Database


class ParameterRepository:
    """
    Repository responsible for parameter set persistence.

    Database connections are managed externally through
    dependency injection.

    The repository does not create or close connections.
    """

    VALID_GENERATION_METHODS = {
        "speculative",
        "evidence_based",
        "genetic",
    }

    ALLOWED_UPDATE_FIELDS = {
        "parameters",
        "generation_metadata",
        "generation_method",
        "random_seed",
    }

    def __init__(self, database: Database) -> None:

        if not isinstance(database, Database):
            raise TypeError("database must be an instance of Database.")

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
    def _serialize_json(
        data: Optional[dict],
        field_name: str,
    ) -> str:
        """Serialize a dictionary into JSON."""

        if data is None:
            data = {}

        if not isinstance(data, dict):
            raise TypeError(f"{field_name} must be a dictionary.")

        try:
            return json.dumps(
                data,
                ensure_ascii=False,
                allow_nan=False,
            )

        except (TypeError, ValueError) as exc:
            raise ValueError(f"Invalid {field_name}: {exc}") from exc

    @staticmethod
    def _deserialize_parameter_set(
        row: Any,
    ) -> Optional[dict]:
        """Convert SQLite row into Python dictionary."""

        if row is None:
            return None

        parameter_set = dict(row)

        try:
            parameter_set["parameters"] = json.loads(
                parameter_set.pop("parameters_json")
            )

            parameter_set["generation_metadata"] = json.loads(
                parameter_set.pop("generation_metadata_json")
            )
            raw_m = parameter_set.pop("multi_asi_json", None)
            if raw_m:
                parameter_set["multi_asi"] = json.loads(raw_m)

        except (json.JSONDecodeError, TypeError) as exc:
            raise ValueError("Invalid JSON data in parameter set.") from exc

        return parameter_set

    def _validate_generation_method(
        self,
        generation_method: str,
    ) -> None:
        """Validate parameter generation method."""

        if (
            not isinstance(generation_method, str)
            or generation_method not in self.VALID_GENERATION_METHODS
        ):
            raise ValueError(f"Invalid generation method: {generation_method}")

    # --------------------------------------------------------
    # CREATE
    # --------------------------------------------------------

    def create(
        self,
        experiment_id: str,
        generation_method: str,
        parameters: dict,
        generation_metadata: Optional[dict] = None,
        random_seed: Optional[int] = None,
        schema_version: Optional[str] = None,
        multi_asi: Optional[dict] = None,
    ) -> dict:
        """
        Create a new parameter set.

        Returns:
            Created parameter set as a dictionary.
        """

        if not isinstance(experiment_id, str) or not experiment_id.strip():
            raise ValueError("experiment_id must be a non-empty string.")

        self._validate_generation_method(generation_method)

        parameters_json = self._serialize_json(
            parameters,
            "parameters",
        )

        metadata_json = self._serialize_json(
            generation_metadata,
            "generation_metadata",
        )

        if random_seed is not None and (
            isinstance(random_seed, bool) or not isinstance(random_seed, int)
        ):
            raise TypeError("random_seed must be an integer or None.")

        parameter_set_id = str(uuid.uuid4())
        eff_multi_asi = (
            multi_asi
            if multi_asi is not None
            else (
                parameters.get("multi_asi")
                if isinstance(parameters.get("multi_asi"), dict)
                else None
            )
        )
        eff_schema = str(
            schema_version or ("2.0" if isinstance(eff_multi_asi, dict) else "1.0")
        )
        multi_asi_json = (
            self._serialize_json(eff_multi_asi, "multi_asi")
            if isinstance(eff_multi_asi, dict)
            else None
        )

        self.database.execute(
            """
            INSERT INTO parameter_sets (
                id,
                experiment_id,
                generation_method,
                parameters_json,
                generation_metadata_json,
                random_seed,
                schema_version,
                multi_asi_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                parameter_set_id,
                experiment_id,
                generation_method,
                parameters_json,
                metadata_json,
                random_seed,
                eff_schema,
                multi_asi_json,
            ),
        )

        return self.get_by_id(parameter_set_id)

    # --------------------------------------------------------
    # READ
    # --------------------------------------------------------

    def get_by_id(
        self,
        parameter_set_id: str,
    ) -> Optional[dict]:
        """Retrieve parameter set by ID."""

        row = self.database.fetchone(
            """
            SELECT *
            FROM parameter_sets
            WHERE id = ?
            """,
            (parameter_set_id,),
        )

        return self._deserialize_parameter_set(row)

    def get_by_experiment(
        self,
        experiment_id: str,
    ) -> list:
        """Retrieve parameter sets belonging to an experiment."""

        rows = self.database.fetchall(
            """
            SELECT *
            FROM parameter_sets
            WHERE experiment_id = ?
            ORDER BY created_at DESC, id
            """,
            (experiment_id,),
        )

        return [self._deserialize_parameter_set(row) for row in rows]

    def get_all(
        self,
        limit: Optional[int] = None,
        offset: int = 0,
        include_excluded: bool = False,
    ) -> list:
        """Retrieve all parameter sets with optional pagination."""

        if limit is not None:
            if isinstance(limit, bool) or not isinstance(limit, int):
                raise TypeError("limit must be an integer.")

            if limit <= 0:
                raise ValueError("limit must be positive.")

        if isinstance(offset, bool) or not isinstance(offset, int):
            raise TypeError("offset must be an integer.")

        if offset < 0:
            raise ValueError("offset cannot be negative.")

        where_sql = "" if include_excluded else " WHERE COALESCE(excluded, 0) = 0"
        query = f"""
            SELECT *
            FROM parameter_sets{where_sql}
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

        return [self._deserialize_parameter_set(row) for row in rows]

    # --------------------------------------------------------
    # UPDATE
    # --------------------------------------------------------

    def update(
        self,
        parameter_set_id: str,
        **updates: Any,
    ) -> Optional[dict]:
        """
        Update parameter set information.

        Supported fields:
            parameters
            generation_metadata
            generation_method
            random_seed
        """

        if not updates:
            return self.get_by_id(parameter_set_id)

        invalid_fields = set(updates) - self.ALLOWED_UPDATE_FIELDS

        if invalid_fields:
            raise ValueError(f"Unsupported update fields: " f"{sorted(invalid_fields)}")

        if "generation_method" in updates:
            self._validate_generation_method(updates["generation_method"])

        if "parameters" in updates:
            updates["parameters"] = self._serialize_json(
                updates["parameters"],
                "parameters",
            )

        if "generation_metadata" in updates:
            updates["generation_metadata"] = self._serialize_json(
                updates["generation_metadata"],
                "generation_metadata",
            )

        if "random_seed" in updates:
            random_seed = updates["random_seed"]

            if random_seed is not None and (
                isinstance(random_seed, bool) or not isinstance(random_seed, int)
            ):
                raise TypeError("random_seed must be an integer or None.")

        column_mapping = {
            "parameters": "parameters_json",
            "generation_metadata": "generation_metadata_json",
            "generation_method": "generation_method",
            "random_seed": "random_seed",
        }

        assignments = []
        parameters = []

        for field, value in updates.items():

            column = column_mapping[field]

            assignments.append(f"{column} = ?")
            parameters.append(value)

        parameters.append(parameter_set_id)

        query = f"""
            UPDATE parameter_sets
            SET {", ".join(assignments)}
            WHERE id = ?
        """

        cursor = self.database.execute(
            query,
            tuple(parameters),
        )

        if cursor.rowcount == 0:
            return None

        return self.get_by_id(parameter_set_id)

    # --------------------------------------------------------
    # SIGNAL RELATIONSHIPS
    # --------------------------------------------------------

    def add_signal(
        self,
        parameter_set_id: str,
        signal_id: str,
        influence_description: Optional[str] = None,
        influence_weight: Optional[float] = None,
    ) -> bool:
        """
        Associate a weak signal with a parameter set.

        Returns:
            True if the relationship was created.
        """

        if influence_weight is not None:

            if isinstance(influence_weight, bool) or not isinstance(
                influence_weight, (int, float)
            ):
                raise TypeError("influence_weight must be numeric or None.")

            if not float("-inf") < influence_weight < float("inf"):
                raise ValueError("influence_weight must be finite.")

        self.database.execute(
            """
            INSERT INTO parameter_set_signals (
                parameter_set_id,
                signal_id,
                influence_description,
                influence_weight
            )
            VALUES (?, ?, ?, ?)
            """,
            (
                parameter_set_id,
                signal_id,
                influence_description,
                influence_weight,
            ),
        )

        return True

    def remove_signal(
        self,
        parameter_set_id: str,
        signal_id: str,
    ) -> bool:
        """Remove a signal association."""

        cursor = self.database.execute(
            """
            DELETE FROM parameter_set_signals
            WHERE parameter_set_id = ?
            AND signal_id = ?
            """,
            (
                parameter_set_id,
                signal_id,
            ),
        )

        return cursor.rowcount > 0

    def get_signals(
        self,
        parameter_set_id: str,
    ) -> list:
        """Retrieve signals associated with a parameter set."""

        return self.database.fetchall(
            """
            SELECT
                s.*,
                ps.influence_description,
                ps.influence_weight

            FROM signals s

            INNER JOIN parameter_set_signals ps
                ON s.id = ps.signal_id

            WHERE ps.parameter_set_id = ?

            ORDER BY s.created_at DESC, s.id
            """,
            (parameter_set_id,),
        )

    # --------------------------------------------------------
    # DELETE
    # --------------------------------------------------------

    def delete(
        self,
        parameter_set_id: str,
    ) -> bool:
        """
        Delete parameter set.

        Associated parameter_set_signals records are removed
        through the database ON DELETE CASCADE constraint.

        Other foreign key relationships may prevent deletion.
        """

        cursor = self.database.execute(
            """
            DELETE FROM parameter_sets
            WHERE id = ?
            """,
            (parameter_set_id,),
        )

        return cursor.rowcount > 0

    # --------------------------------------------------------
    # COUNT AND EXISTENCE
    # --------------------------------------------------------

    def count(
        self,
        experiment_id: Optional[str] = None,
        include_excluded: bool = False,
    ) -> int:
        """Count all parameter sets or filter by experiment."""

        if experiment_id is not None:

            row = self.database.fetchone(
                """
                SELECT COUNT(*) AS total
                FROM parameter_sets
                WHERE experiment_id = ? AND (? = 1 OR COALESCE(excluded, 0) = 0)
                """,
                (experiment_id, 1 if include_excluded else 0),
            )

        else:

            excl_sql = "" if include_excluded else " WHERE COALESCE(excluded, 0) = 0"
            row = self.database.fetchone(
                f"""
                SELECT COUNT(*) AS total
                FROM parameter_sets{excl_sql}
                """
            )

        return row["total"]

    def exists(
        self,
        parameter_set_id: str,
    ) -> bool:
        """Check whether a parameter set exists."""

        row = self.database.fetchone(
            """
            SELECT 1
            FROM parameter_sets
            WHERE id = ?
            """,
            (parameter_set_id,),
        )

        return row is not None
