"""Signal storage and retrieval."""
"""
OASIOS Signal Repository.

Responsibilities:
    - Signal creation and retrieval
    - Signal metadata management
    - Signal classification and filtering
    - Signal content hashing
    - Duplicate signal detection
    - Signal search
    - Parameter set relationships
    - Scenario relationships
    - Signal deletion and counting
    - JSON serialization and deserialization
"""

import hashlib
import json
import math
import uuid
import sqlite3


from datetime import datetime, timezone
from typing import Any, Optional

from database.database import Database


class SignalRepository:
    """
    Repository responsible for signal persistence.

    Database connections are managed externally through
    dependency injection.

    The repository does not create or close connections.
    """

    ALLOWED_UPDATE_FIELDS = {
        "title",
        "description",
        "source_name",
        "source_url",
        "publication_date",
        "collection_date",
        "signal_type",
        "classification",
        "relevance_score",
        "confidence_score",
        "classification_confidence",
        "review_status_at_collection",
        "excluded",
        "excluded_reason",
        "content",
        "metadata",
        "content_hash",
    }

    # ========================================================
    # INITIALIZATION
    # ========================================================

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
    def _serialize_json(
        data: Optional[dict],
    ) -> str:
        """Serialize dictionary into JSON."""

        if data is None:
            data = {}

        if not isinstance(data, dict):
            raise TypeError(
                "metadata must be a dictionary."
            )

        try:

            return json.dumps(
                data,
                ensure_ascii=False,
                allow_nan=False,
            )

        except (TypeError, ValueError) as exc:

            raise ValueError(
                f"Invalid metadata JSON: {exc}"
            ) from exc

    @staticmethod
    def _deserialize_signal(
        row: Any,
    ) -> Optional[dict]:
        """Convert SQLite row into Python dictionary."""

        if row is None:
            return None

        signal = dict(row)

        try:

            signal["metadata"] = json.loads(
                signal.pop("metadata_json")
            )

        except (json.JSONDecodeError, TypeError) as exc:

            raise ValueError(
                "Invalid JSON data in signal database record."
            ) from exc

        if "classification_confidence" in signal and "confidence_score" not in signal:
            signal["confidence_score"] = signal["classification_confidence"]
        return signal

    @staticmethod
    def _validate_identifier(
        identifier: str,
        field_name: str,
    ) -> None:
        """Validate identifier."""

        if (
            not isinstance(identifier, str)
            or not identifier.strip()
        ):
            raise ValueError(
                f"{field_name} must be a non-empty string."
            )

    @staticmethod
    def _validate_score(
        value: Optional[float],
        field_name: str,
    ) -> None:
        """Validate numerical score."""

        if value is None:
            return

        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
        ):
            raise TypeError(
                f"{field_name} must be numeric or None."
            )

        if not math.isfinite(value):
            raise ValueError(
                f"{field_name} must be finite."
            )

        if not 0.0 <= value <= 1.0:
            raise ValueError(
                f"{field_name} must be between 0 and 1."
            )

    @staticmethod
    def _calculate_content_hash(
        content: Optional[str],
    ) -> Optional[str]:
        """
        Calculate SHA-256 hash of signal content.

        Returns:
            SHA-256 hexadecimal digest or None.
        """

        if content is None:
            return None

        if not isinstance(content, str):
            raise TypeError(
                "content must be a string or None."
            )

        if not content:
            return None

        return hashlib.sha256(
            content.encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _validate_title(title: str) -> None:
        """Validate signal title."""

        if not isinstance(title, str) or not title.strip():
            raise ValueError(
                "title must be a non-empty string."
            )

    # ========================================================
    # CREATE
    # ========================================================

    def create(
        self,
        title: str,
        description: Optional[str] = None,
        source_name: Optional[str] = None,
        source_url: Optional[str] = None,
        publication_date: Optional[str] = None,
        collection_date: Optional[str] = None,
        signal_type: Optional[str] = None,
        classification: Optional[str] = None,
        relevance_score: Optional[float] = None,
        confidence_score: Optional[float] = None,
        classification_confidence: Optional[float] = None,
        content: Optional[str] = None,
        metadata: Optional[dict] = None,
        review_status_at_collection: str = "unreviewed",
        excluded: int = 0,
        excluded_reason: Optional[str] = None,
    ) -> dict:
        """
        Create a new signal.

        Content hash is calculated automatically.

        Duplicate detection is performed when content
        already exists in the database.

        Returns:
            Created signal as a dictionary.
        """

        self._validate_title(title)

        self._validate_score(
            relevance_score,
            "relevance_score",
        )

        eff_confidence = (
            classification_confidence
            if classification_confidence is not None
            else confidence_score
        )
        self._validate_score(
            eff_confidence,
            "classification_confidence",
        )

        if content is not None and not isinstance(content, str):
            raise TypeError(
                "content must be a string or None."
            )

        metadata_json = self._serialize_json(
            metadata
        )

        content_hash = self._calculate_content_hash(
            content
        )

        # ----------------------------------------------------
        # DUPLICATE DETECTION
        # ----------------------------------------------------

        if content_hash is not None:

            existing = self.get_by_content_hash(
                content_hash
            )

            if existing is not None:
                return existing

        # ----------------------------------------------------
        # INSERT SIGNAL
        # ----------------------------------------------------

        signal_id = str(uuid.uuid4())

        self.database.execute(
            """
            INSERT INTO signals (
                id,
                title,
                description,
                source_name,
                source_url,
                publication_date,
                collection_date,
                signal_type,
                classification,
                relevance_score,
                classification_confidence,
                content,
                metadata_json,
                content_hash,
                review_status_at_collection,
                excluded,
                excluded_reason
            )
            VALUES (
                ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
            )
            """,
            (
                signal_id,
                title,
                description,
                source_name,
                source_url,
                publication_date,
                collection_date,
                signal_type,
                classification,
                relevance_score,
                eff_confidence,
                content,
                metadata_json,
                content_hash,
                str(review_status_at_collection or "unreviewed"),
                int(bool(excluded)),
                excluded_reason,
            ),
        )

        return self.get_by_id(signal_id)

    # ========================================================
    # READ
    # ========================================================

    def get_by_id(
        self,
        signal_id: str,
    ) -> Optional[dict]:
        """Retrieve signal by ID."""

        row = self.database.fetchone(
            """
            SELECT *
            FROM signals
            WHERE id = ?
            """,
            (signal_id,),
        )

        return self._deserialize_signal(row)

    def get_by_content_hash(
        self,
        content_hash: str,
    ) -> Optional[dict]:
        """Retrieve signal by content hash."""

        if not isinstance(content_hash, str) or not content_hash:
            raise ValueError(
                "content_hash must be a non-empty string."
            )

        row = self.database.fetchone(
            """
            SELECT *
            FROM signals
            WHERE content_hash = ?
            LIMIT 1
            """,
            (content_hash,),
        )

        return self._deserialize_signal(row)

    def get_by_classification(
        self,
        classification: str,
    ) -> list:
        """Retrieve signals by classification."""

        rows = self.database.fetchall(
            """
            SELECT *
            FROM signals
            WHERE classification = ?
            ORDER BY created_at DESC, id
            """,
            (classification,),
        )

        return [
            self._deserialize_signal(row)
            for row in rows
        ]

    def get_by_type(
        self,
        signal_type: str,
    ) -> list:
        """Retrieve signals by signal type."""

        rows = self.database.fetchall(
            """
            SELECT *
            FROM signals
            WHERE signal_type = ?
            ORDER BY created_at DESC, id
            """,
            (signal_type,),
        )

        return [
            self._deserialize_signal(row)
            for row in rows
        ]

    def get_by_source(
        self,
        source_name: str,
    ) -> list:
        """Retrieve signals by source name."""

        rows = self.database.fetchall(
            """
            SELECT *
            FROM signals
            WHERE source_name = ?
            ORDER BY created_at DESC, id
            """,
            (source_name,),
        )

        return [
            self._deserialize_signal(row)
            for row in rows
        ]

    def get_all(
        self,
        limit: Optional[int] = None,
        offset: int = 0,
        include_excluded: bool = False,
        reviewed_only: bool = False,
    ) -> list:
        """Retrieve all signals with optional pagination."""

        if limit is not None:

            if isinstance(limit, bool) or not isinstance(limit, int):
                raise TypeError(
                    "limit must be an integer."
                )

            if limit <= 0:
                raise ValueError(
                    "limit must be positive."
                )

        if isinstance(offset, bool) or not isinstance(offset, int):
            raise TypeError(
                "offset must be an integer."
            )

        if offset < 0:
            raise ValueError(
                "offset cannot be negative."
            )

        where_clauses = []
        if not include_excluded:
            where_clauses.append("COALESCE(excluded, 0) = 0")
        if reviewed_only:
            where_clauses.append("review_status_at_collection = 'reviewed'")
        where_sql = (" WHERE " + " AND ".join(where_clauses)) if where_clauses else ""

        query = f"""
            SELECT *
            FROM signals{where_sql}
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
            self._deserialize_signal(row)
            for row in rows
        ]

    # ========================================================
    # SEARCH
    # ========================================================

    def search(
        self,
        query: str,
        limit: Optional[int] = None,
    ) -> list:
        """
        Search signals by title, description and content.

        Uses SQLite LIKE matching.

        Search is case-insensitive for ASCII characters.
        """

        if not isinstance(query, str) or not query.strip():
            raise ValueError(
                "Search query must be a non-empty string."
            )

        if limit is not None:

            if isinstance(limit, bool) or not isinstance(limit, int):
                raise TypeError(
                    "limit must be an integer."
                )

            if limit <= 0:
                raise ValueError(
                    "limit must be positive."
                )

        search_term = f"%{query.strip()}%"

        sql = """
            SELECT *
            FROM signals
            WHERE
                title LIKE ?
                OR description LIKE ?
                OR content LIKE ?
            ORDER BY created_at DESC, id
        """

        parameters = (
            search_term,
            search_term,
            search_term,
        )

        if limit is not None:
            sql += " LIMIT ?"
            parameters += (limit,)

        rows = self.database.fetchall(
            sql,
            parameters,
        )

        return [
            self._deserialize_signal(row)
            for row in rows
        ]

    # ========================================================
    # UPDATE
    # ========================================================

    def update(
        self,
        signal_id: str,
        **updates: Any,
    ) -> Optional[dict]:
        """
        Update signal information.

        Supported fields:
            title
            description
            source_name
            source_url
            publication_date
            collection_date
            signal_type
            classification
            relevance_score
            confidence_score
            content
            metadata
            content_hash

        Content hash is automatically recalculated when
        content changes.

        Returns:
            Updated signal or None if it does not exist.
        """

        if not updates:
            return self.get_by_id(signal_id)

        invalid_fields = (
            set(updates) - self.ALLOWED_UPDATE_FIELDS
        )

        if invalid_fields:
            raise ValueError(
                f"Unsupported update fields: "
                f"{sorted(invalid_fields)}"
            )

        if "title" in updates:
            self._validate_title(
                updates["title"]
            )

        if "relevance_score" in updates:
            self._validate_score(
                updates["relevance_score"],
                "relevance_score",
            )

        if "confidence_score" in updates:
            self._validate_score(
                updates["confidence_score"],
                "confidence_score",
            )
        if "classification_confidence" in updates:
            self._validate_score(
                updates["classification_confidence"],
                "classification_confidence",
            )

        if "content" in updates:

            content = updates["content"]

            if content is not None and not isinstance(content, str):
                raise TypeError(
                    "content must be a string or None."
                )

            # Automatically maintain content hash.
            updates["content_hash"] = (
                self._calculate_content_hash(content)
            )

        if "metadata" in updates:

            updates["metadata"] = self._serialize_json(
                updates["metadata"]
            )

        column_mapping = {
            "title": "title",
            "description": "description",
            "source_name": "source_name",
            "source_url": "source_url",
            "publication_date": "publication_date",
            "collection_date": "collection_date",
            "signal_type": "signal_type",
            "classification": "classification",
            "relevance_score": "relevance_score",
            "confidence_score": "classification_confidence",
            "classification_confidence": "classification_confidence",
            "review_status_at_collection": "review_status_at_collection",
            "excluded": "excluded",
            "excluded_reason": "excluded_reason",
            "content": "content",
            "metadata": "metadata_json",
            "content_hash": "content_hash",
        }

        assignments = []
        parameters = []

        for field, value in updates.items():

            column = column_mapping[field]

            assignments.append(
                f"{column} = ?"
            )

            parameters.append(value)

        parameters.append(signal_id)

        query = f"""
            UPDATE signals
            SET {", ".join(assignments)}
            WHERE id = ?
        """

        cursor = self.database.execute(
            query,
            tuple(parameters),
        )

        if cursor.rowcount == 0:
            return None

        return self.get_by_id(signal_id)

    # ========================================================
    # PARAMETER SET RELATIONSHIPS
    # ========================================================

    def get_parameter_sets(
        self,
        signal_id: str,
    ) -> list:
        """
        Retrieve parameter sets associated with a signal.

        Includes influence description and weight.
        """

        rows = self.database.fetchall(
            """
            SELECT
                ps.*,
                pss.influence_description,
                pss.influence_weight

            FROM parameter_sets ps

            INNER JOIN parameter_set_signals pss
                ON pss.parameter_set_id = ps.id

            WHERE pss.signal_id = ?

            ORDER BY ps.created_at DESC, ps.id
            """,
            (signal_id,),
        )

        results = []

        for row in rows:

            parameter_set = dict(row)

            try:

                parameter_set["parameters"] = json.loads(
                    parameter_set.pop("parameters_json")
                )

                parameter_set["generation_metadata"] = json.loads(
                    parameter_set.pop("generation_metadata_json")
                )

            except (json.JSONDecodeError, TypeError) as exc:

                raise ValueError(
                    "Invalid JSON data in parameter set."
                ) from exc

            results.append(parameter_set)

        return results

    # ========================================================
    # SCENARIO RELATIONSHIPS
    # ========================================================

    def get_scenarios(
        self,
        signal_id: str,
    ) -> list:
        """
        Retrieve scenarios associated with a signal.

        Includes relationship description.
        """

        rows = self.database.fetchall(
            """
            SELECT
                s.*,
                ss.relationship_description

            FROM scenarios s

            INNER JOIN scenario_signals ss
                ON ss.scenario_id = s.id

            WHERE ss.signal_id = ?

            ORDER BY s.created_at DESC, s.id
            """,
            (signal_id,),
        )

        results = []

        for row in rows:

            scenario = dict(row)

            try:

                scenario["structured_data"] = json.loads(
                    scenario.pop("structured_data_json")
                )

                scenario["assembled_data"] = json.loads(
                    scenario.pop("assembled_data_json")
                )

                scenario["parent_scenario_ids"] = json.loads(
                    scenario.pop("parent_scenario_ids_json")
                )

            except (json.JSONDecodeError, TypeError) as exc:

                raise ValueError(
                    "Invalid JSON data in scenario."
                ) from exc

            results.append(scenario)

        return results

    # ========================================================
    # DELETE
    # ========================================================

    def delete(
            self,
            signal_id: str,
    ) -> bool:
        """
        Delete signal.

        Signals associated with parameter sets or scenarios
        cannot be deleted until their relationships are removed.

        Raises:
            sqlite3.IntegrityError:
                If the signal has existing relationships.

        Returns:
            True if deleted, False if not found.
        """

        # ----------------------------------------------------
        # CHECK PARAMETER SET RELATIONSHIPS
        # ----------------------------------------------------

        parameter_relationship = self.database.fetchone(
            """
            SELECT 1
            FROM parameter_set_signals
            WHERE signal_id = ?
            LIMIT 1
            """,
            (signal_id,),
        )

        if parameter_relationship is not None:
            raise sqlite3.IntegrityError(
                "Cannot delete signal because it is associated "
                "with one or more parameter sets."
            )

        # ----------------------------------------------------
        # CHECK SCENARIO RELATIONSHIPS
        # ----------------------------------------------------

        scenario_relationship = self.database.fetchone(
            """
            SELECT 1
            FROM scenario_signals
            WHERE signal_id = ?
            LIMIT 1
            """,
            (signal_id,),
        )

        if scenario_relationship is not None:
            raise sqlite3.IntegrityError(
                "Cannot delete signal because it is associated "
                "with one or more scenarios."
            )

        # ----------------------------------------------------
        # DELETE SIGNAL
        # ----------------------------------------------------

        cursor = self.database.execute(
            """
            DELETE FROM signals
            WHERE id = ?
            """,
            (signal_id,),
        )

        return cursor.rowcount > 0

    # ========================================================
    # COUNT AND EXISTENCE
    # ========================================================

    def count(
        self,
        classification: Optional[str] = None,
        signal_type: Optional[str] = None,
        source_name: Optional[str] = None,
        include_excluded: bool = False,
        reviewed_only: bool = False,
    ) -> int:
        """Count signals with optional filters."""

        conditions = []
        parameters = []
        if not include_excluded:
            conditions.append("COALESCE(excluded, 0) = 0")
        if reviewed_only:
            conditions.append("review_status_at_collection = 'reviewed'")

        if classification is not None:

            conditions.append(
                "classification = ?"
            )

            parameters.append(classification)

        if signal_type is not None:

            conditions.append(
                "signal_type = ?"
            )

            parameters.append(signal_type)

        if source_name is not None:

            conditions.append(
                "source_name = ?"
            )

            parameters.append(source_name)

        query = """
            SELECT COUNT(*) AS total
            FROM signals
        """

        if conditions:

            query += (
                " WHERE " + " AND ".join(conditions)
            )

        row = self.database.fetchone(
            query,
            tuple(parameters),
        )

        return row["total"]

    def exists(
        self,
        signal_id: str,
    ) -> bool:
        """Check whether a signal exists."""

        row = self.database.fetchone(
            """
            SELECT 1
            FROM signals
            WHERE id = ?
            """,
            (signal_id,),
        )

        return row is not None

    def exists_by_content_hash(
        self,
        content_hash: str,
    ) -> bool:
        """Check whether a signal with a given hash exists."""

        row = self.database.fetchone(
            """
            SELECT 1
            FROM signals
            WHERE content_hash = ?
            LIMIT 1
            """,
            (content_hash,),
        )

        return row is not None
