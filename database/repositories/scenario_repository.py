"""Scenario storage and retrieval."""
"""
OASIOS Scenario Repository.

Responsibilities:
    - Scenario creation and retrieval
    - Scenario metadata management
    - Scenario status management
    - Scenario lifecycle timestamps
    - Signal relationships
    - Validation result management
    - Scenario deletion and counting
    - JSON configuration serialization
"""

import json
import uuid

from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Optional

from database.database import Database


class ScenarioRepository:
    """
    Repository responsible for scenario persistence.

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
        "draft",
        "validated",
        "rejected",
        "archived",
    }

    VALID_FINAL_STATUSES = {
        "validated",
        "rejected",
    }

    ALLOWED_UPDATE_FIELDS = {
        "parameter_set_id",
        "title",
        "summary",
        "narrative",
        "structured_data",
        "assembled_data",
        "generation_method",
        "model_name",
        "model_version",
        "prompt_version",
        "schema_version",
        "random_seed",
        "parent_scenario_ids",
    }

    JSON_FIELDS = {
        "structured_data",
        "assembled_data",
        "parent_scenario_ids",
    }

    JSON_COLUMN_MAPPING = {
        "structured_data": "structured_data_json",
        "assembled_data": "assembled_data_json",
        "parent_scenario_ids": "parent_scenario_ids_json",
    }

    def __init__(self, database: Database) -> None:

        if not isinstance(database, Database):
            raise TypeError(
                "database must be an instance of Database."
            )

        self.database = database

    # ========================================================
    # INTERNAL UTILITIES
    # ========================================================

    @staticmethod
    def _timestamp() -> str:
        """Return current UTC timestamp."""

        return (
            datetime.now(timezone.utc)
            .isoformat(timespec="milliseconds")
            .replace("+00:00", "Z")
        )

    @staticmethod
    def _serialize_json(value: Any) -> str:
        """Serialize Python object into JSON."""

        try:
            return json.dumps(
                value,
                ensure_ascii=False,
            )

        except (TypeError, ValueError) as exc:
            raise ValueError(
                f"Invalid JSON data: {exc}"
            ) from exc

    @staticmethod
    def _deserialize_scenario(
        row: Any,
    ) -> Optional[dict]:
        """Convert SQLite row into Python dictionary."""

        if row is None:
            return None

        scenario = dict(row)

        json_mapping = {
            "structured_data_json": "structured_data",
            "assembled_data_json": "assembled_data",
            "parent_scenario_ids_json": "parent_scenario_ids",
        }

        try:

            for column, field in json_mapping.items():

                scenario[field] = json.loads(
                    scenario.pop(column)
                )

        except (json.JSONDecodeError, TypeError) as exc:

            raise ValueError(
                "Invalid JSON data in scenario database record."
            ) from exc

        return scenario

    @staticmethod
    def _validate_identifier(
        identifier: str,
        field_name: str,
    ) -> None:
        """Validate identifier."""

        if not isinstance(identifier, str) or not identifier.strip():
            raise ValueError(
                f"{field_name} must be a non-empty string."
            )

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
        """Validate scenario status."""

        if status not in self.VALID_STATUSES:
            raise ValueError(
                f"Invalid scenario status: {status}"
            )

    # ========================================================
    # CREATE
    # ========================================================

    def create(
        self,
        experiment_id: str,
        parameter_set_id: str,
        generation_method: str,
        title: Optional[str] = None,
        summary: Optional[str] = None,
        narrative: Optional[str] = None,
        structured_data: Optional[dict] = None,
        assembled_data: Optional[dict] = None,
        model_name: Optional[str] = None,
        model_version: Optional[str] = None,
        prompt_version: Optional[str] = None,
        schema_version: Optional[str] = None,
        random_seed: Optional[int] = None,
        parent_scenario_ids: Optional[list] = None,
    ) -> dict:
        """
        Create a new scenario.

        Returns:
            Created scenario as a dictionary.
        """

        self._validate_identifier(
            experiment_id,
            "experiment_id",
        )

        self._validate_identifier(
            parameter_set_id,
            "parameter_set_id",
        )

        self._validate_generation_method(
            generation_method
        )

        if structured_data is None:
            structured_data = {}

        if assembled_data is None:
            assembled_data = {}

        if parent_scenario_ids is None:
            parent_scenario_ids = []

        if not isinstance(structured_data, dict):
            raise TypeError(
                "structured_data must be a dictionary."
            )

        if not isinstance(assembled_data, dict):
            raise TypeError(
                "assembled_data must be a dictionary."
            )

        if not isinstance(parent_scenario_ids, list):
            raise TypeError(
                "parent_scenario_ids must be a list."
            )

        scenario_id = str(uuid.uuid4())

        self.database.execute(
            """
            INSERT INTO scenarios (
                id,
                experiment_id,
                parameter_set_id,
                title,
                summary,
                narrative,
                structured_data_json,
                assembled_data_json,
                generation_method,
                model_name,
                model_version,
                prompt_version,
                schema_version,
                random_seed,
                parent_scenario_ids_json
            )
            VALUES (
                ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
            )
            """,
            (
                scenario_id,
                experiment_id,
                parameter_set_id,
                title,
                summary,
                narrative,
                self._serialize_json(structured_data),
                self._serialize_json(assembled_data),
                generation_method,
                model_name,
                model_version,
                prompt_version,
                schema_version,
                random_seed,
                self._serialize_json(parent_scenario_ids),
            ),
        )

        return self.get_by_id(scenario_id)

    # ========================================================
    # READ
    # ========================================================

    def get_by_id(
        self,
        scenario_id: str,
    ) -> Optional[dict]:
        """Retrieve scenario by ID."""

        row = self.database.fetchone(
            """
            SELECT *
            FROM scenarios
            WHERE id = ?
            """,
            (scenario_id,),
        )

        return self._deserialize_scenario(row)

    def get_by_experiment(
        self,
        experiment_id: str,
    ) -> list:
        """Retrieve scenarios belonging to an experiment."""

        rows = self.database.fetchall(
            """
            SELECT *
            FROM scenarios
            WHERE experiment_id = ?
            ORDER BY created_at DESC, id
            """,
            (experiment_id,),
        )

        return [
            self._deserialize_scenario(row)
            for row in rows
        ]

    def get_by_parameter_set(
        self,
        parameter_set_id: str,
    ) -> list:
        """Retrieve scenarios belonging to a parameter set."""

        rows = self.database.fetchall(
            """
            SELECT *
            FROM scenarios
            WHERE parameter_set_id = ?
            ORDER BY created_at DESC, id
            """,
            (parameter_set_id,),
        )

        return [
            self._deserialize_scenario(row)
            for row in rows
        ]

    def get_by_status(
        self,
        status: str,
    ) -> list:
        """Retrieve scenarios matching a status."""

        self._validate_status(status)

        rows = self.database.fetchall(
            """
            SELECT *
            FROM scenarios
            WHERE status = ?
            ORDER BY created_at DESC, id
            """,
            (status,),
        )

        return [
            self._deserialize_scenario(row)
            for row in rows
        ]

    def get_all(
        self,
        limit: Optional[int] = None,
        offset: int = 0,
        include_excluded: bool = False,
    ) -> list:
        """Retrieve all scenarios with optional pagination."""

        if limit is not None and limit <= 0:
            raise ValueError(
                "limit must be positive."
            )

        if offset < 0:
            raise ValueError(
                "offset cannot be negative."
            )

        where_sql = "" if include_excluded else " WHERE COALESCE(excluded, 0) = 0"
        query = f"""
            SELECT *
            FROM scenarios{where_sql}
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
            self._deserialize_scenario(row)
            for row in rows
        ]

    # ========================================================
    # UPDATE
    # ========================================================

    def update(
        self,
        scenario_id: str,
        **updates: Any,
    ) -> Optional[dict]:
        """
        Update scenario metadata.

        Supported fields:
            parameter_set_id
            title
            summary
            narrative
            structured_data
            assembled_data
            generation_method
            model_name
            model_version
            prompt_version
            schema_version
            random_seed
            parent_scenario_ids
        """

        if not updates:
            return self.get_by_id(scenario_id)

        invalid_fields = (
            set(updates) - self.ALLOWED_UPDATE_FIELDS
        )

        if invalid_fields:
            raise ValueError(
                f"Unsupported update fields: "
                f"{sorted(invalid_fields)}"
            )

        if "generation_method" in updates:
            self._validate_generation_method(
                updates["generation_method"]
            )

        if "parameter_set_id" in updates:
            self._validate_identifier(
                updates["parameter_set_id"],
                "parameter_set_id",
            )

        if "structured_data" in updates:
            if not isinstance(updates["structured_data"], dict):
                raise TypeError(
                    "structured_data must be a dictionary."
                )

        if "assembled_data" in updates:
            if not isinstance(updates["assembled_data"], dict):
                raise TypeError(
                    "assembled_data must be a dictionary."
                )

        if "parent_scenario_ids" in updates:
            if not isinstance(updates["parent_scenario_ids"], list):
                raise TypeError(
                    "parent_scenario_ids must be a list."
                )

        column_mapping = {
            "parameter_set_id": "parameter_set_id",
            "title": "title",
            "summary": "summary",
            "narrative": "narrative",
            "generation_method": "generation_method",
            "model_name": "model_name",
            "model_version": "model_version",
            "prompt_version": "prompt_version",
            "schema_version": "schema_version",
            "random_seed": "random_seed",
            "structured_data": "structured_data_json",
            "assembled_data": "assembled_data_json",
            "parent_scenario_ids": "parent_scenario_ids_json",
        }

        assignments = []
        parameters = []

        for field, value in updates.items():

            column = column_mapping[field]

            if field in self.JSON_FIELDS:
                value = self._serialize_json(value)

            assignments.append(
                f"{column} = ?"
            )

            parameters.append(value)

        assignments.append(
            "updated_at = ?"
        )

        parameters.append(
            self._timestamp()
        )

        parameters.append(scenario_id)

        query = f"""
            UPDATE scenarios
            SET {", ".join(assignments)}
            WHERE id = ?
        """

        cursor = self.database.execute(
            query,
            tuple(parameters),
        )

        if cursor.rowcount == 0:
            return None

        return self.get_by_id(scenario_id)

    # ========================================================
    # STATUS MANAGEMENT
    # ========================================================

    def update_status(
        self,
        scenario_id: str,
        status: str,
    ) -> Optional[dict]:
        """
        Update scenario status.

        validated:
            Sets validated_at.

        Other statuses:
            Clear validated_at.
        """

        self._validate_status(status)

        timestamp = self._timestamp()

        cursor = self.database.execute(
            """
            UPDATE scenarios

            SET
                status = ?,
                updated_at = ?,

                validated_at = CASE
                    WHEN ? = 'validated'
                    THEN COALESCE(validated_at, ?)
                    ELSE NULL
                END

            WHERE id = ?
            """,
            (
                status,
                timestamp,
                status,
                timestamp,
                scenario_id,
            ),
        )

        if cursor.rowcount == 0:
            return None

        return self.get_by_id(scenario_id)

    def validate(
        self,
        scenario_id: str,
    ) -> Optional[dict]:
        """Mark scenario as validated."""

        return self.update_status(
            scenario_id,
            "validated",
        )

    def reject(
        self,
        scenario_id: str,
    ) -> Optional[dict]:
        """Mark scenario as rejected."""

        return self.update_status(
            scenario_id,
            "rejected",
        )

    def archive(
        self,
        scenario_id: str,
    ) -> Optional[dict]:
        """Archive scenario."""

        return self.update_status(
            scenario_id,
            "archived",
        )

    # ========================================================
    # SIGNAL RELATIONSHIPS
    # ========================================================

    def add_signal(
        self,
        scenario_id: str,
        signal_id: str,
        relationship_description: Optional[str] = None,
    ) -> bool:
        """Associate a signal with a scenario idempotently."""

        self._validate_identifier(scenario_id, "scenario_id")
        self._validate_identifier(signal_id, "signal_id")

        self.database.execute(
            """
            INSERT OR IGNORE INTO scenario_signals (
                scenario_id,
                signal_id,
                relationship_description
            )
            VALUES (?, ?, ?)
            """,
            (
                scenario_id,
                signal_id,
                relationship_description,
            ),
        )

        return True

    def link_signals_from_parameter_set(
        self,
        scenario_id: str,
        parameter_set_id: str,
    ) -> int:
        """Copy parameter_set_signals provenance links into scenario_signals."""

        self._validate_identifier(scenario_id, "scenario_id")
        self._validate_identifier(parameter_set_id, "parameter_set_id")

        rows = self.database.fetchall(
            """
            SELECT
                signal_id,
                influence_description,
                influence_weight
            FROM parameter_set_signals
            WHERE parameter_set_id = ?
            """,
            (parameter_set_id,),
        )

        linked = 0
        for row in rows:
            desc = row["influence_description"]
            weight = row["influence_weight"]
            if weight is not None:
                rel_desc = (
                    f"{desc} (weight={weight})"
                    if desc
                    else f"Influenced parameter set {parameter_set_id} (weight={weight})"
                )
            else:
                rel_desc = desc or f"Influenced parameter set {parameter_set_id}"

            self.add_signal(
                scenario_id=scenario_id,
                signal_id=row["signal_id"],
                relationship_description=rel_desc,
            )
            linked += 1

        return linked

    def get_signals(
        self,
        scenario_id: str,
    ) -> list:
        """Retrieve signals associated with a scenario."""

        rows = self.database.fetchall(
            """
            SELECT
                s.*,
                ss.relationship_description

            FROM signals s

            INNER JOIN scenario_signals ss
                ON ss.signal_id = s.id

            WHERE ss.scenario_id = ?

            ORDER BY s.created_at DESC, s.id
            """,
            (scenario_id,),
        )

        return [
            dict(row)
            for row in rows
        ]

    def remove_signal(
        self,
        scenario_id: str,
        signal_id: str,
    ) -> bool:
        """Remove a signal association."""

        cursor = self.database.execute(
            """
            DELETE FROM scenario_signals
            WHERE scenario_id = ?
            AND signal_id = ?
            """,
            (
                scenario_id,
                signal_id,
            ),
        )

        return cursor.rowcount > 0

    # ========================================================
    # VALIDATION RESULTS
    # ========================================================

    def _check_validation_result(
        self,
        scenario_id: str,
        validation_stage: str,
        validator_name: str,
        passed: bool,
        errors: Optional[list],
        warnings: Optional[list],
        correction_iteration: int,
        execution_metadata: Optional[dict],
    ) -> tuple:
        """
        Validate validation-result inputs.

        Returns:
            (errors, warnings, execution_metadata) with defaults applied.
        """

        self._validate_identifier(
            scenario_id,
            "scenario_id",
        )

        if not isinstance(validation_stage, str) or not validation_stage.strip():
            raise ValueError(
                "validation_stage must be a non-empty string."
            )

        if not isinstance(validator_name, str) or not validator_name.strip():
            raise ValueError(
                "validator_name must be a non-empty string."
            )

        if not isinstance(passed, bool):
            raise TypeError(
                "passed must be a boolean."
            )

        if errors is None:
            errors = []

        if warnings is None:
            warnings = []

        if execution_metadata is None:
            execution_metadata = {}

        if not isinstance(errors, list):
            raise TypeError(
                "errors must be a list."
            )

        if not isinstance(warnings, list):
            raise TypeError(
                "warnings must be a list."
            )

        if not isinstance(execution_metadata, dict):
            raise TypeError(
                "execution_metadata must be a dictionary."
            )

        if not isinstance(correction_iteration, int) or isinstance(correction_iteration, bool) or correction_iteration < 0:
            raise ValueError(
                "correction_iteration must be a non-negative integer."
            )

        return errors, warnings, execution_metadata

    def _insert_validation_result(
        self,
        scenario_id: str,
        validation_stage: str,
        validator_name: str,
        passed: bool,
        errors: Optional[list] = None,
        warnings: Optional[list] = None,
        correction_iteration: int = 0,
        execution_metadata: Optional[dict] = None,
    ) -> str:
        """Validate and insert one validation result. Returns its ID."""

        errors, warnings, execution_metadata = self._check_validation_result(
            scenario_id,
            validation_stage,
            validator_name,
            passed,
            errors,
            warnings,
            correction_iteration,
            execution_metadata,
        )

        validation_id = str(uuid.uuid4())

        self.database.execute(
            """
            INSERT INTO validation_results (
                id,
                scenario_id,
                validation_stage,
                validator_name,
                passed,
                errors_json,
                warnings_json,
                correction_iteration,
                execution_metadata_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                validation_id,
                scenario_id,
                validation_stage,
                validator_name,
                int(passed),
                self._serialize_json(errors),
                self._serialize_json(warnings),
                correction_iteration,
                self._serialize_json(execution_metadata),
            ),
        )

        return validation_id

    def add_validation_result(
        self,
        scenario_id: str,
        validation_stage: str,
        validator_name: str,
        passed: bool,
        errors: Optional[list] = None,
        warnings: Optional[list] = None,
        correction_iteration: int = 0,
        execution_metadata: Optional[dict] = None,
    ) -> dict:
        """Create a validation result."""

        validation_id = self._insert_validation_result(
            scenario_id=scenario_id,
            validation_stage=validation_stage,
            validator_name=validator_name,
            passed=passed,
            errors=errors,
            warnings=warnings,
            correction_iteration=correction_iteration,
            execution_metadata=execution_metadata,
        )

        return self.get_validation_result(validation_id)

    def get_validation_result(
        self,
        validation_id: str,
    ) -> Optional[dict]:
        """Retrieve validation result by ID."""

        row = self.database.fetchone(
            """
            SELECT *
            FROM validation_results
            WHERE id = ?
            """,
            (validation_id,),
        )

        return self._deserialize_validation_result(row)

    @staticmethod
    def _deserialize_validation_result(
        row: Any,
    ) -> Optional[dict]:
        """Convert validation result row into dictionary."""

        if row is None:
            return None

        result = dict(row)

        try:

            result["passed"] = bool(
                result["passed"]
            )

            result["errors"] = json.loads(
                result.pop("errors_json")
            )

            result["warnings"] = json.loads(
                result.pop("warnings_json")
            )

            result["execution_metadata"] = json.loads(
                result.pop("execution_metadata_json")
            )

        except (json.JSONDecodeError, TypeError) as exc:

            raise ValueError(
                "Invalid validation result JSON in database."
            ) from exc

        return result

    def get_validation_results(
        self,
        scenario_id: str,
    ) -> list:
        """Retrieve validation results for a scenario."""

        rows = self.database.fetchall(
            """
            SELECT *
            FROM validation_results
            WHERE scenario_id = ?
            ORDER BY created_at DESC, rowid DESC
            """,
            (scenario_id,),
        )

        return [
            self._deserialize_validation_result(row)
            for row in rows
        ]

    def get_latest_validation_result(
        self,
        scenario_id: str,
    ) -> Optional[dict]:
        """Retrieve most recent validation result."""

        row = self.database.fetchone(
            """
            SELECT *
            FROM validation_results
            WHERE scenario_id = ?
            ORDER BY created_at DESC, rowid DESC
            LIMIT 1
            """,
            (scenario_id,),
        )

        return self._deserialize_validation_result(row)

    @contextmanager
    def _atomic(self):
        """
        Run a block as one transaction.

        Joins the caller's transaction if one is already open, because
        nested transactions are not supported by the Database Manager.
        """

        connection = self.database.connection

        if connection is not None and connection.in_transaction:
            yield
        else:
            with self.database.transaction():
                yield

    def finalize_validation(
        self,
        scenario_id: str,
        results: list,
        status: str,
    ) -> Optional[dict]:
        """
        Atomically persist validation results and set the final status.

        Args:
            scenario_id: Scenario to finalize.
            results: Validation result dictionaries with the keyword
                arguments of ``add_validation_result``.
            status: ``validated`` or ``rejected``.

        Raises:
            ValueError: Invalid inputs, or ``validated`` requested while
                results of the final correction iteration contain a failure.

        Returns:
            The updated scenario, or None if the scenario does not exist
            (nothing is written in that case).
        """

        self._validate_identifier(
            scenario_id,
            "scenario_id",
        )

        if status not in self.VALID_FINAL_STATUSES:
            raise ValueError(
                f"Final status must be one of "
                f"{sorted(self.VALID_FINAL_STATUSES)}: {status}"
            )

        if not isinstance(results, list) or not results:
            raise ValueError(
                "results must be a non-empty list."
            )

        for item in results:

            if not isinstance(item, dict):
                raise TypeError(
                    "Each validation result must be a dictionary."
                )

            self._check_validation_result(
                scenario_id,
                item.get("validation_stage"),
                item.get("validator_name"),
                item.get("passed"),
                item.get("errors"),
                item.get("warnings"),
                item.get("correction_iteration", 0),
                item.get("execution_metadata"),
            )

        if status == "validated":

            last_iteration = max(
                item.get("correction_iteration", 0)
                for item in results
            )

            if not all(
                item["passed"]
                for item in results
                if item.get("correction_iteration", 0) == last_iteration
            ):
                raise ValueError(
                    "Cannot mark scenario validated: validation results "
                    "of the final correction iteration contain failures."
                )

        if not self.exists(scenario_id):
            return None

        with self._atomic():

            for item in results:

                self._insert_validation_result(
                    scenario_id=scenario_id,
                    validation_stage=item["validation_stage"],
                    validator_name=item["validator_name"],
                    passed=item["passed"],
                    errors=item.get("errors"),
                    warnings=item.get("warnings"),
                    correction_iteration=item.get("correction_iteration", 0),
                    execution_metadata=item.get("execution_metadata"),
                )

            self.update_status(
                scenario_id,
                status,
            )

        return self.get_by_id(scenario_id)

    # ========================================================
    # DELETE
    # ========================================================

    def delete(
        self,
        scenario_id: str,
    ) -> bool:
        """
        Delete scenario.

        Associated signals and validation results are
        automatically removed through foreign key cascades.
        """

        cursor = self.database.execute(
            """
            DELETE FROM scenarios
            WHERE id = ?
            """,
            (scenario_id,),
        )

        return cursor.rowcount > 0

    # ========================================================
    # COUNT AND EXISTENCE
    # ========================================================

    def count(
        self,
        experiment_id: Optional[str] = None,
        status: Optional[str] = None,
        include_excluded: bool = False,
    ) -> int:
        """Count scenarios with optional filters."""

        conditions = [] if include_excluded else ["COALESCE(excluded, 0) = 0"]
        parameters = []

        if experiment_id is not None:

            conditions.append(
                "experiment_id = ?"
            )

            parameters.append(
                experiment_id
            )

        if status is not None:

            self._validate_status(status)

            conditions.append(
                "status = ?"
            )

            parameters.append(
                status
            )

        query = """
            SELECT COUNT(*) AS total
            FROM scenarios
        """

        if conditions:
            query += " WHERE " + " AND ".join(conditions)

        row = self.database.fetchone(
            query,
            tuple(parameters),
        )

        return row["total"]

    def exists(
        self,
        scenario_id: str,
    ) -> bool:
        """Check whether scenario exists."""

        row = self.database.fetchone(
            """
            SELECT 1
            FROM scenarios
            WHERE id = ?
            """,
            (scenario_id,),
        )

        return row is not None
