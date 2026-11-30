"""Evolutionary history storage and retrieval."""
"""
OASIOS Evolution Repository.

Responsibilities:
    - Evolutionary generation management
    - Evolutionary individual management
    - Parent-child lineage tracking
    - Fitness evaluation persistence
    - Individual ranking
    - Population retrieval and analysis
    - Generation statistics management
    - Evolutionary history retrieval
"""

import json
import uuid

from typing import Any, Optional, Mapping

from database.database import Database


class EvolutionRepository:
    """
    Repository responsible for evolutionary persistence.

    Database connections are managed externally through
    dependency injection.

    The repository does not create or close connections.

    Compatible with:
        evolutionary_generations
        evolutionary_individuals
        parameter_sets
        experiments
    """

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
    def _serialize_json(
        data: Optional[dict],
        field_name: str,
    ) -> str:
        """Serialize a dictionary into JSON."""

        if data is None:
            data = {}

        if not isinstance(data, dict):
            raise TypeError(
                f"{field_name} must be a dictionary."
            )

        try:
            return json.dumps(
                data,
                ensure_ascii=False,
                allow_nan=False,
            )

        except (TypeError, ValueError) as exc:
            raise ValueError(
                f"Invalid {field_name}: {exc}"
            ) from exc

    @staticmethod
    def _deserialize_generation(
        row: Any,
    ) -> Optional[dict]:
        """Deserialize an evolutionary generation."""

        if row is None:
            return None

        generation = dict(row)

        try:
            generation["configuration"] = json.loads(
                generation.pop("configuration_json")
            )

            generation["statistics"] = json.loads(
                generation.pop("statistics_json")
            )

        except (json.JSONDecodeError, TypeError) as exc:
            raise ValueError(
                "Invalid JSON data in evolutionary generation."
            ) from exc

        return generation

    @staticmethod
    def _deserialize_individual(
        row: Any,
    ) -> Optional[dict]:
        """Deserialize an evolutionary individual."""

        if row is None:
            return None

        individual = dict(row)

        try:
            individual["fitness"] = json.loads(
                individual.pop("fitness_json")
            )

        except (json.JSONDecodeError, TypeError) as exc:
            raise ValueError(
                "Invalid fitness JSON in evolutionary individual."
            ) from exc

        return individual

    @staticmethod
    def _validate_integer(
        value: int,
        field_name: str,
        minimum: int = 0,
    ) -> None:
        """Validate integer values."""

        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError(
                f"{field_name} must be an integer."
            )

        if value < minimum:
            raise ValueError(
                f"{field_name} must be >= {minimum}."
            )

    @staticmethod
    def _validate_optional_rank(
        rank: Optional[int],
    ) -> None:
        """Validate individual ranking."""

        if rank is not None:
            EvolutionRepository._validate_integer(
                rank,
                "rank",
                minimum=1,
            )

    # ========================================================
    # GENERATION MANAGEMENT
    # ========================================================

    def create_generation(
        self,
        experiment_id: str,
        generation_number: int,
        population_size: int,
        configuration: Optional[dict] = None,
        statistics: Optional[dict] = None,
    ) -> dict:
        """
        Create an evolutionary generation.

        Each generation number must be unique within
        its experiment.

        Returns:
            Created generation.
        """

        if not isinstance(experiment_id, str) or not experiment_id.strip():
            raise ValueError(
                "experiment_id must be a non-empty string."
            )

        self._validate_integer(
            generation_number,
            "generation_number",
        )

        self._validate_integer(
            population_size,
            "population_size",
            minimum=1,
        )

        configuration_json = self._serialize_json(
            configuration,
            "configuration",
        )

        statistics_json = self._serialize_json(
            statistics,
            "statistics",
        )

        generation_id = str(uuid.uuid4())

        self.database.execute(
            """
            INSERT INTO evolutionary_generations (
                id,
                experiment_id,
                generation_number,
                population_size,
                configuration_json,
                statistics_json
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                generation_id,
                experiment_id,
                generation_number,
                population_size,
                configuration_json,
                statistics_json,
            ),
        )

        return self.get_generation_by_id(generation_id)

    def get_generation_by_id(
        self,
        generation_id: str,
    ) -> Optional[dict]:
        """Retrieve a generation by ID."""

        row = self.database.fetchone(
            """
            SELECT *
            FROM evolutionary_generations
            WHERE id = ?
            """,
            (generation_id,),
        )

        return self._deserialize_generation(row)

    def get_generations_by_experiment(
        self,
        experiment_id: str,
    ) -> list:
        """Retrieve all generations belonging to an experiment."""

        rows = self.database.fetchall(
            """
            SELECT *
            FROM evolutionary_generations
            WHERE experiment_id = ?
            ORDER BY generation_number ASC
            """,
            (experiment_id,),
        )

        return [
            self._deserialize_generation(row)
            for row in rows
        ]

    def get_latest_generation(
        self,
        experiment_id: str,
    ) -> Optional[dict]:
        """Retrieve the latest generation of an experiment."""

        row = self.database.fetchone(
            """
            SELECT *
            FROM evolutionary_generations
            WHERE experiment_id = ?
            ORDER BY generation_number DESC
            LIMIT 1
            """,
            (experiment_id,),
        )

        return self._deserialize_generation(row)

    def update_generation(
        self,
        generation_id: str,
        **updates: Any,
    ) -> Optional[dict]:
        """
        Update generation configuration or statistics.

        Supported fields:
            configuration
            statistics
            population_size
        """

        allowed_fields = {
            "configuration",
            "statistics",
            "population_size",
        }

        if not updates:
            return self.get_generation_by_id(generation_id)

        invalid_fields = set(updates) - allowed_fields

        if invalid_fields:
            raise ValueError(
                f"Unsupported update fields: "
                f"{sorted(invalid_fields)}"
            )

        if "configuration" in updates:
            updates["configuration"] = self._serialize_json(
                updates["configuration"],
                "configuration",
            )

        if "statistics" in updates:
            updates["statistics"] = self._serialize_json(
                updates["statistics"],
                "statistics",
            )

        if "population_size" in updates:
            self._validate_integer(
                updates["population_size"],
                "population_size",
                minimum=1,
            )

        column_mapping = {
            "configuration": "configuration_json",
            "statistics": "statistics_json",
            "population_size": "population_size",
        }

        assignments = []
        parameters = []

        for field, value in updates.items():

            assignments.append(
                f"{column_mapping[field]} = ?"
            )

            parameters.append(value)

        parameters.append(generation_id)

        query = f"""
            UPDATE evolutionary_generations
            SET {", ".join(assignments)}
            WHERE id = ?
        """

        cursor = self.database.execute(
            query,
            tuple(parameters),
        )

        if cursor.rowcount == 0:
            return None

        return self.get_generation_by_id(generation_id)

    def delete_generation(
        self,
        generation_id: str,
    ) -> bool:
        """
        Delete a generation.

        Associated individuals are removed through
        ON DELETE CASCADE.
        """

        cursor = self.database.execute(
            """
            DELETE FROM evolutionary_generations
            WHERE id = ?
            """,
            (generation_id,),
        )

        return cursor.rowcount > 0

    def count_generations(
        self,
        experiment_id: Optional[str] = None,
    ) -> int:
        """Count generations globally or by experiment."""

        if experiment_id is None:

            row = self.database.fetchone(
                """
                SELECT COUNT(*) AS total
                FROM evolutionary_generations
                """
            )

        else:

            row = self.database.fetchone(
                """
                SELECT COUNT(*) AS total
                FROM evolutionary_generations
                WHERE experiment_id = ?
                """,
                (experiment_id,),
            )

        return row["total"]

    # ========================================================
    # INDIVIDUAL MANAGEMENT
    # ========================================================

    def create_individual(
        self,
        generation_id: str,
        parameter_set_id: str,
        parent_1_id: Optional[str] = None,
        parent_2_id: Optional[str] = None,
        fitness: Optional[dict] = None,
        rank: Optional[int] = None,
    ) -> dict:
        """
        Create an evolutionary individual.

        The parameter set must belong to the same experiment
        as the individual's generation.

        Parents, when supplied, must belong to the same
        experiment and an earlier generation.

        Returns:
            Created individual.
        """

        if not isinstance(generation_id, str) or not generation_id.strip():
            raise ValueError(
                "generation_id must be a non-empty string."
            )

        if not isinstance(parameter_set_id, str) or not parameter_set_id.strip():
            raise ValueError(
                "parameter_set_id must be a non-empty string."
            )

        self._validate_optional_rank(rank)

        if parent_1_id is not None and parent_1_id == parent_2_id:
            if parent_1_id is not None:
                raise ValueError(
                    "An individual cannot have the same parent twice."
                )

        fitness_json = self._serialize_json(
            fitness,
            "fitness",
        )

        individual_id = str(uuid.uuid4())

        with self.database.transaction() as connection:

            generation = connection.execute(
                """
                SELECT experiment_id, generation_number
                FROM evolutionary_generations
                WHERE id = ?
                """,
                (generation_id,),
            ).fetchone()

            if generation is None:
                raise ValueError(
                    "Evolutionary generation does not exist."
                )

            parameter_set = connection.execute(
                """
                SELECT experiment_id
                FROM parameter_sets
                WHERE id = ?
                """,
                (parameter_set_id,),
            ).fetchone()

            if parameter_set is None:
                raise ValueError(
                    "Parameter set does not exist."
                )

            if parameter_set["experiment_id"] != generation["experiment_id"]:
                raise ValueError(
                    "Parameter set and generation must belong "
                    "to the same experiment."
                )

            for parent_id in (parent_1_id, parent_2_id):

                if parent_id is None:
                    continue

                parent = connection.execute(
                    """
                    SELECT
                        i.id,
                        g.experiment_id,
                        g.generation_number

                    FROM evolutionary_individuals i

                    INNER JOIN evolutionary_generations g
                        ON i.generation_id = g.id

                    WHERE i.id = ?
                    """,
                    (parent_id,),
                ).fetchone()

                if parent is None:
                    raise ValueError(
                        f"Parent individual does not exist: {parent_id}"
                    )

                if parent["experiment_id"] != generation["experiment_id"]:
                    raise ValueError(
                        "Parent and child must belong to the same experiment."
                    )

                if parent["generation_number"] > generation["generation_number"]:
                    raise ValueError(
                        "Parents cannot belong to a later generation."
                    )

            connection.execute(
                """
                INSERT INTO evolutionary_individuals (
                    id,
                    generation_id,
                    parameter_set_id,
                    parent_1_id,
                    parent_2_id,
                    fitness_json,
                    rank
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    individual_id,
                    generation_id,
                    parameter_set_id,
                    parent_1_id,
                    parent_2_id,
                    fitness_json,
                    rank,
                ),
            )

        return self.get_individual_by_id(individual_id)

    def get_individual_by_id(
        self,
        individual_id: str,
    ) -> Optional[dict]:
        """Retrieve an individual by ID."""

        row = self.database.fetchone(
            """
            SELECT *
            FROM evolutionary_individuals
            WHERE id = ?
            """,
            (individual_id,),
        )

        return self._deserialize_individual(row)

    def get_population(
        self,
        generation_id: str,
    ) -> list:
        """Retrieve all individuals in a generation."""

        rows = self.database.fetchall(
            """
            SELECT *
            FROM evolutionary_individuals
            WHERE generation_id = ?

            ORDER BY
                CASE WHEN rank IS NULL THEN 1 ELSE 0 END,
                rank ASC,
                created_at ASC,
                id ASC
            """,
            (generation_id,),
        )

        return [
            self._deserialize_individual(row)
            for row in rows
        ]

    def get_individuals_by_parameter_set(
        self,
        parameter_set_id: str,
    ) -> list:
        """Retrieve individuals using a parameter set."""

        rows = self.database.fetchall(
            """
            SELECT *
            FROM evolutionary_individuals
            WHERE parameter_set_id = ?
            ORDER BY created_at ASC
            """,
            (parameter_set_id,),
        )

        return [
            self._deserialize_individual(row)
            for row in rows
        ]

    # ========================================================
    # FITNESS AND RANKING
    # ========================================================

    def update_fitness(
        self,
        individual_id: str,
        fitness: dict,
    ) -> Optional[dict]:
        """Update an individual's fitness evaluation."""

        fitness_json = self._serialize_json(
            fitness,
            "fitness",
        )

        cursor = self.database.execute(
            """
            UPDATE evolutionary_individuals
            SET fitness_json = ?
            WHERE id = ?
            """,
            (
                fitness_json,
                individual_id,
            ),
        )

        if cursor.rowcount == 0:
            return None

        return self.get_individual_by_id(individual_id)

    def update_rank(
        self,
        individual_id: str,
        rank: Optional[int],
    ) -> Optional[dict]:
        """Update an individual's ranking."""

        self._validate_optional_rank(rank)

        cursor = self.database.execute(
            """
            UPDATE evolutionary_individuals
            SET rank = ?
            WHERE id = ?
            """,
            (
                rank,
                individual_id,
            ),
        )

        if cursor.rowcount == 0:
            return None

        return self.get_individual_by_id(individual_id)

    def assign_ranks(
        self,
        generation_id: str,
        rankings: Mapping[str, int],
    ) -> bool:
        """
        Assign rankings to individuals in a generation.

        rankings:
            {
                "individual_id_1": 1,
                "individual_id_2": 2,
                "individual_id_3": 3
            }

        Rank 1 represents the highest position.

        All supplied individuals must belong to the
        specified generation.

        Ranking changes are performed atomically.
        """

        if not isinstance(rankings, Mapping):
            raise TypeError(
                "rankings must be a mapping."
            )

        if not rankings:
            return True

        validated_rankings = {}

        for individual_id, rank in rankings.items():

            if not isinstance(individual_id, str) or not individual_id:
                raise ValueError(
                    "Individual IDs must be non-empty strings."
                )

            self._validate_integer(
                rank,
                "rank",
                minimum=1,
            )

            validated_rankings[individual_id] = rank

        if len(set(validated_rankings.values())) != len(validated_rankings):
            raise ValueError(
                "Ranks must be unique within the supplied ranking."
            )

        with self.database.transaction() as connection:

            for individual_id in validated_rankings:

                result = connection.execute(
                    """
                    SELECT id
                    FROM evolutionary_individuals
                    WHERE id = ?
                    AND generation_id = ?
                    """,
                    (
                        individual_id,
                        generation_id,
                    ),
                ).fetchone()

                if result is None:
                    raise ValueError(
                        f"Individual {individual_id} "
                        "does not belong to this generation."
                    )

            connection.executemany(
                """
                UPDATE evolutionary_individuals
                SET rank = ?
                WHERE id = ?
                AND generation_id = ?
                """,
                [
                    (rank, individual_id, generation_id)
                    for individual_id, rank
                    in validated_rankings.items()
                ],
            )

        return True

    def get_best_individuals(
        self,
        generation_id: str,
        limit: int = 1,
    ) -> list:
        """
        Retrieve the highest-ranked individuals.

        Ranking must have been assigned previously.
        """

        self._validate_integer(
            limit,
            "limit",
            minimum=1,
        )

        rows = self.database.fetchall(
            """
            SELECT *
            FROM evolutionary_individuals
            WHERE generation_id = ?
            AND rank IS NOT NULL

            ORDER BY rank ASC, id ASC
            LIMIT ?
            """,
            (
                generation_id,
                limit,
            ),
        )

        return [
            self._deserialize_individual(row)
            for row in rows
        ]

    # ========================================================
    # LINEAGE MANAGEMENT
    # ========================================================

    def get_parents(
        self,
        individual_id: str,
    ) -> list:
        """Retrieve an individual's existing parents."""

        rows = self.database.fetchall(
            """
            SELECT *
            FROM evolutionary_individuals
            WHERE id IN (
                SELECT parent_1_id
                FROM evolutionary_individuals
                WHERE id = ?

                UNION

                SELECT parent_2_id
                FROM evolutionary_individuals
                WHERE id = ?
            )
            ORDER BY created_at ASC
            """,
            (
                individual_id,
                individual_id,
            ),
        )

        return [
            self._deserialize_individual(row)
            for row in rows
        ]

    def get_children(
        self,
        individual_id: str,
    ) -> list:
        """Retrieve direct offspring of an individual."""

        rows = self.database.fetchall(
            """
            SELECT *
            FROM evolutionary_individuals

            WHERE parent_1_id = ?
            OR parent_2_id = ?

            ORDER BY created_at ASC
            """,
            (
                individual_id,
                individual_id,
            ),
        )

        return [
            self._deserialize_individual(row)
            for row in rows
        ]

    def get_ancestors(
        self,
        individual_id: str,
    ) -> list:
        """
        Retrieve all ancestors recursively.

        Results include:
            individual data
            ancestry depth

        Direct parents have depth 1.
        """

        rows = self.database.fetchall(
            """
            WITH RECURSIVE ancestors(
                id,
                depth
            ) AS (

                SELECT parent_1_id, 1
                FROM evolutionary_individuals
                WHERE id = ?
                AND parent_1_id IS NOT NULL

                UNION

                SELECT parent_2_id, 1
                FROM evolutionary_individuals
                WHERE id = ?
                AND parent_2_id IS NOT NULL

                UNION

                SELECT i.parent_1_id, a.depth + 1
                FROM evolutionary_individuals i

                INNER JOIN ancestors a
                    ON i.id = a.id

                WHERE i.parent_1_id IS NOT NULL

                UNION

                SELECT i.parent_2_id, a.depth + 1
                FROM evolutionary_individuals i

                INNER JOIN ancestors a
                    ON i.id = a.id

                WHERE i.parent_2_id IS NOT NULL
            )

            SELECT
                i.*,
                a.depth AS ancestry_depth

            FROM ancestors a

            INNER JOIN evolutionary_individuals i
                ON i.id = a.id

            ORDER BY a.depth ASC, i.created_at ASC
            """,
            (
                individual_id,
                individual_id,
            ),
        )

        results = []

        for row in rows:

            individual = dict(row)

            individual["ancestry_depth"] = individual.pop(
                "ancestry_depth"
            )

            individual["fitness"] = json.loads(
                individual.pop("fitness_json")
            )

            results.append(individual)

        return results

    # ========================================================
    # POPULATION ANALYSIS
    # ========================================================

    def get_population_statistics(
        self,
        generation_id: str,
    ) -> dict:
        """
        Retrieve basic population statistics.

        Returns:
            total_individuals
            ranked_individuals
            unranked_individuals
            best_rank
            worst_rank
        """

        row = self.database.fetchone(
            """
            SELECT
                COUNT(*) AS total_individuals,

                COUNT(rank) AS ranked_individuals,

                COUNT(*) - COUNT(rank)
                    AS unranked_individuals,

                MIN(rank) AS best_rank,

                MAX(rank) AS worst_rank

            FROM evolutionary_individuals

            WHERE generation_id = ?
            """,
            (generation_id,),
        )

        return dict(row)

    def get_generation_history(
        self,
        experiment_id: str,
    ) -> list:
        """
        Retrieve generations with population information.
        """

        rows = self.database.fetchall(
            """
            SELECT

                g.*,

                COUNT(i.id) AS actual_population,

                COUNT(i.rank) AS ranked_population,

                MIN(i.rank) AS best_rank,

                MAX(i.rank) AS worst_rank

            FROM evolutionary_generations g

            LEFT JOIN evolutionary_individuals i
                ON g.id = i.generation_id

            WHERE g.experiment_id = ?

            GROUP BY g.id

            ORDER BY g.generation_number ASC
            """,
            (experiment_id,),
        )

        results = []

        for row in rows:

            generation = self._deserialize_generation(row)

            generation["actual_population"] = row["actual_population"]
            generation["ranked_population"] = row["ranked_population"]
            generation["best_rank"] = row["best_rank"]
            generation["worst_rank"] = row["worst_rank"]

            results.append(generation)

        return results

    def count_individuals(
        self,
        generation_id: Optional[str] = None,
    ) -> int:
        """Count individuals globally or by generation."""

        if generation_id is None:

            row = self.database.fetchone(
                """
                SELECT COUNT(*) AS total
                FROM evolutionary_individuals
                """
            )

        else:

            row = self.database.fetchone(
                """
                SELECT COUNT(*) AS total
                FROM evolutionary_individuals
                WHERE generation_id = ?
                """,
                (generation_id,),
            )

        return row["total"]

    # ========================================================
    # EXISTENCE
    # ========================================================

    def generation_exists(
        self,
        generation_id: str,
    ) -> bool:
        """Check whether a generation exists."""

        row = self.database.fetchone(
            """
            SELECT 1
            FROM evolutionary_generations
            WHERE id = ?
            """,
            (generation_id,),
        )

        return row is not None

    def individual_exists(
        self,
        individual_id: str,
    ) -> bool:
        """Check whether an individual exists."""

        row = self.database.fetchone(
            """
            SELECT 1
            FROM evolutionary_individuals
            WHERE id = ?
            """,
            (individual_id,),
        )

        return row is not None
    # ---------------------------------------------------------
    # GENERATION RETRIEVAL
    # ---------------------------------------------------------

    def get_all_generations(self) -> list[dict]:
        """Return all evolutionary generations."""
        rows = self.database.fetchall(
            """
            SELECT *
            FROM evolutionary_generations
            ORDER BY created_at ASC
            """
        )

        return [dict(row) for row in rows]

    # ---------------------------------------------------------
    # INDIVIDUAL RETRIEVAL
    # ---------------------------------------------------------

    def get_individuals_by_generation(
        self,
        generation_id: str,
    ) -> list[dict]:
        """Return individuals belonging to a generation."""
        rows = self.database.fetchall(
            """
            SELECT *
            FROM evolutionary_individuals
            WHERE generation_id = ?
            ORDER BY created_at ASC
            """,
            (generation_id,),
        )

        return [dict(row) for row in rows]

    def get_all_individuals(self) -> list[dict]:
        """Return all evolutionary individuals."""
        rows = self.database.fetchall(
            """
            SELECT *
            FROM evolutionary_individuals
            ORDER BY created_at ASC
            """
        )

        return [dict(row) for row in rows]

    # ---------------------------------------------------------
    # INDIVIDUAL UPDATES
    # ---------------------------------------------------------

    def update_individual_fitness(
            self,
            individual_id: str,
            fitness: dict,
    ) -> Optional[dict]:
        """Update an individual's fitness."""

        fitness_json = self._serialize_json(
            fitness,
            "fitness",
        )

        with self.database.transaction() as connection:
            cursor = connection.execute(
                """
                UPDATE evolutionary_individuals
                SET fitness_json = ?
                WHERE id = ?
                """,
                (fitness_json, individual_id),
            )

            if cursor.rowcount == 0:
                return None

            row = connection.execute(
                """
                SELECT *
                FROM evolutionary_individuals
                WHERE id = ?
                """,
                (individual_id,),
            ).fetchone()

            return self._deserialize_individual(row)

    def update_individual_rank(
            self,
            individual_id: str,
            rank: int,
    ) -> Optional[dict]:
        """Update an individual's ranking."""

        self._validate_optional_rank(rank)

        if rank is None or rank < 1:
            raise ValueError(
                "Rank must be a positive integer."
            )

        with self.database.transaction() as connection:

            cursor = connection.execute(
                """
                UPDATE evolutionary_individuals
                SET rank = ?
                WHERE id = ?
                """,
                (rank, individual_id),
            )

            if cursor.rowcount == 0:
                return None

            row = connection.execute(
                """
                SELECT *
                FROM evolutionary_individuals
                WHERE id = ?
                """,
                (individual_id,),
            ).fetchone()

            return self._deserialize_individual(row)

    # ---------------------------------------------------------
    # RANKED INDIVIDUALS
    # ---------------------------------------------------------

    def get_ranked_individuals(
        self,
        generation_id: str,
    ) -> list[dict]:
        """Return individuals ordered by rank."""
        rows = self.database.fetchall(
            """
            SELECT *
            FROM evolutionary_individuals
            WHERE generation_id = ?
              AND rank IS NOT NULL
            ORDER BY rank ASC
            """,
            (generation_id,),
        )

        return [dict(row) for row in rows]

    # ---------------------------------------------------------
    # INDIVIDUAL CHILDREN
    # ---------------------------------------------------------

    def get_individual_children(
        self,
        individual_id: str,
    ) -> list[dict]:
        """Return children of an individual."""
        rows = self.database.fetchall(
            """
            SELECT *
            FROM evolutionary_individuals
            WHERE parent_1_id = ?
               OR parent_2_id = ?
            ORDER BY created_at ASC
            """,
            (individual_id, individual_id),
        )

        return [dict(row) for row in rows]

    # ---------------------------------------------------------
    # INDIVIDUAL DELETION
    # ---------------------------------------------------------

    def delete_individual(
        self,
        individual_id: str,
    ) -> bool:
        """Delete an individual while preserving its children."""
        with self.database.transaction() as connection:

            connection.execute(
                """
                UPDATE evolutionary_individuals
                SET parent_1_id = NULL
                WHERE parent_1_id = ?
                """,
                (individual_id,),
            )

            connection.execute(
                """
                UPDATE evolutionary_individuals
                SET parent_2_id = NULL
                WHERE parent_2_id = ?
                """,
                (individual_id,),
            )

            cursor = connection.execute(
                """
                DELETE FROM evolutionary_individuals
                WHERE id = ?
                """,
                (individual_id,),
            )

            return cursor.rowcount > 0
