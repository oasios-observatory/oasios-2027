"""Repository for OASIOS Knowledge Graph (entities, mentions, relations, and provenance queries)."""

from __future__ import annotations

import json
import uuid
from typing import Any, Optional

from database.database import Database

VALID_ENTITY_TYPES = frozenset(
    {"lab", "model", "chip", "law", "benchmark", "organization", "other"}
)
VALID_MENTION_METHODS = frozenset({"rule", "llm", "human"})
VALID_RESOLUTION_STATUSES = frozenset({"resolved", "pending_review", "rejected"})
VALID_MENTION_ASSESSED_BY = frozenset(
    {"llm", "human_expert", "external_forecast", "observed_outcome", "rule"}
)
VALID_RELATION_ASSESSED_BY = frozenset(
    {"human_expert", "external_forecast", "observed_outcome", "rule"}
)
_NON_HUMAN_REVIEWERS = frozenset(
    {"", "llm", "auto", "system", "unknown", "tbd", "none"}
)


class KnowledgeGraphValidationError(ValueError):
    """Raised when a knowledge graph entity, mention, or relation violates governance rules."""


def _normalize_aliases(aliases: Optional[list[str]]) -> list[str]:
    if not aliases:
        return []
    seen: set[str] = set()
    cleaned: list[str] = []
    for item in aliases:
        val = str(item or "").strip()
        key = val.lower()
        if val and key not in seen:
            seen.add(key)
            cleaned.append(val)
    return cleaned


def _row_to_entity(row: Any) -> dict[str, Any]:
    data = dict(row)
    raw_aliases = data.get("aliases_json") or "[]"
    try:
        aliases = json.loads(raw_aliases)
    except json.JSONDecodeError:
        aliases = []
    data["aliases"] = aliases if isinstance(aliases, list) else []
    return data


def _row_to_mention(row: Any) -> dict[str, Any]:
    data = dict(row)
    # A match with assessed_by='llm' is NEVER shown as verified.
    data["verified"] = (
        data.get("resolution_status") == "resolved" and data.get("assessed_by") != "llm"
    )
    return data


class KnowledgeGraphRepository:
    """SQLite repository for knowledge graph entities, mentions, relations, and cross-source queries."""

    def __init__(self, database: Database) -> None:
        self.database = database

    # --------------------------------------------------------
    # ENTITIES
    # --------------------------------------------------------

    def upsert_entity(
        self,
        *,
        entity_type: str,
        canonical_name: str,
        external_id: Optional[str] = None,
        aliases: Optional[list[str]] = None,
        entity_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """Insert or update an entity keyed by (type, canonical_name)."""
        clean_type = str(entity_type or "").strip().lower()
        if clean_type not in VALID_ENTITY_TYPES:
            raise KnowledgeGraphValidationError(
                f"Invalid entity type {entity_type!r}; expected one of {sorted(VALID_ENTITY_TYPES)}."
            )
        clean_name = str(canonical_name or "").strip()
        if not clean_name:
            raise KnowledgeGraphValidationError("canonical_name must not be empty.")

        clean_ext = str(external_id).strip() if external_id else None
        clean_aliases = _normalize_aliases(aliases)
        aliases_json = json.dumps(clean_aliases, ensure_ascii=False)

        existing = self.database.fetchone(
            "SELECT * FROM entities WHERE type = ? AND lower(canonical_name) = lower(?)",
            (clean_type, clean_name),
        )
        if existing is not None:
            eid = str(existing["id"])
            with self.database.transaction():
                self.database.execute(
                    """
                    UPDATE entities
                    SET external_id = COALESCE(?, external_id),
                        aliases_json = ?
                    WHERE id = ?
                    """,
                    (clean_ext, aliases_json, eid),
                )
            updated = self.database.fetchone(
                "SELECT * FROM entities WHERE id = ?", (eid,)
            )
            return _row_to_entity(updated)

        eid = str(entity_id or uuid.uuid4()).strip()
        with self.database.transaction():
            self.database.execute(
                """
                INSERT INTO entities (id, type, canonical_name, external_id, aliases_json)
                VALUES (?, ?, ?, ?, ?)
                """,
                (eid, clean_type, clean_name, clean_ext, aliases_json),
            )
        created = self.database.fetchone("SELECT * FROM entities WHERE id = ?", (eid,))
        return _row_to_entity(created)

    def get_entity(self, identifier: str) -> Optional[dict[str, Any]]:
        """Retrieve an entity by ID, canonical_name, or exact alias (case-insensitive)."""
        clean = str(identifier or "").strip()
        if not clean:
            return None
        row = self.database.fetchone(
            "SELECT * FROM entities WHERE id = ? OR lower(canonical_name) = lower(?)",
            (clean, clean),
        )
        if row is not None:
            return _row_to_entity(row)

        all_rows = self.database.fetchall(
            "SELECT * FROM entities ORDER BY canonical_name"
        )
        needle = clean.lower()
        for candidate in all_rows:
            ent = _row_to_entity(candidate)
            if any(str(a).lower() == needle for a in ent["aliases"]):
                return ent
        return None

    def list_entities(
        self, *, entity_type: Optional[str] = None
    ) -> list[dict[str, Any]]:
        """List all entities, optionally filtered by type."""
        if entity_type is not None:
            clean_type = str(entity_type).strip().lower()
            rows = self.database.fetchall(
                "SELECT * FROM entities WHERE type = ? ORDER BY canonical_name",
                (clean_type,),
            )
        else:
            rows = self.database.fetchall(
                "SELECT * FROM entities ORDER BY type, canonical_name"
            )
        return [_row_to_entity(r) for r in rows]

    # --------------------------------------------------------
    # MENTIONS
    # --------------------------------------------------------

    def add_mention(
        self,
        *,
        entity_id: str,
        signal_id: Optional[str] = None,
        scenario_id: Optional[str] = None,
        indicator_id: Optional[str] = None,
        span: str = "",
        matched_text: str = "",
        method: str = "rule",
        confidence: float = 1.0,
        resolution_status: str = "resolved",
        assessed_by: str = "rule",
        model_digest: Optional[str] = None,
        prompt_hash: Optional[str] = None,
        mention_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """Persist an entity mention idempotently with strict provenance checks."""
        if not any([signal_id, scenario_id, indicator_id]):
            raise KnowledgeGraphValidationError(
                "At least one of signal_id, scenario_id, or indicator_id is required."
            )

        clean_method = str(method or "").strip().lower()
        if clean_method not in VALID_MENTION_METHODS:
            raise KnowledgeGraphValidationError(
                f"Invalid method {method!r}; expected one of {sorted(VALID_MENTION_METHODS)}."
            )

        clean_status = str(resolution_status or "").strip().lower()
        if clean_status not in VALID_RESOLUTION_STATUSES:
            raise KnowledgeGraphValidationError(
                f"Invalid resolution_status {resolution_status!r}."
            )

        clean_assessed = str(assessed_by or "").strip().lower()
        if clean_assessed not in VALID_MENTION_ASSESSED_BY:
            raise KnowledgeGraphValidationError(f"Invalid assessed_by {assessed_by!r}.")

        if isinstance(confidence, bool) or not isinstance(confidence, (int, float)):
            raise KnowledgeGraphValidationError(
                "confidence must be a float in [0.0, 1.0]."
            )
        conf_val = float(confidence)
        if conf_val < 0.0 or conf_val > 1.0:
            raise KnowledgeGraphValidationError(
                "confidence must be between 0.0 and 1.0."
            )

        clean_digest = str(model_digest).strip() if model_digest else None
        clean_prompt_hash = str(prompt_hash).strip() if prompt_hash else None

        if clean_assessed == "llm":
            if not clean_digest or not clean_prompt_hash:
                raise KnowledgeGraphValidationError(
                    "LLM-assessed mentions require non-empty model_digest and prompt_hash."
                )
            if clean_status == "resolved":
                raise KnowledgeGraphValidationError(
                    "LLM-assessed mentions cannot be marked 'resolved' without human review."
                )

        existing = self.database.fetchone(
            """
            SELECT * FROM entity_mentions
            WHERE entity_id = ?
              AND COALESCE(signal_id, '') = COALESCE(?, '')
              AND COALESCE(scenario_id, '') = COALESCE(?, '')
              AND COALESCE(indicator_id, '') = COALESCE(?, '')
              AND span = ?
              AND method = ?
            """,
            (
                entity_id,
                signal_id,
                scenario_id,
                indicator_id,
                str(span or ""),
                clean_method,
            ),
        )
        if existing is not None:
            return _row_to_mention(existing)

        mid = str(mention_id or uuid.uuid4()).strip()
        with self.database.transaction():
            self.database.execute(
                """
                INSERT INTO entity_mentions (
                    id, entity_id, signal_id, scenario_id, indicator_id,
                    span, matched_text, method, confidence, resolution_status,
                    assessed_by, model_digest, prompt_hash
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    mid,
                    entity_id,
                    signal_id,
                    scenario_id,
                    indicator_id,
                    str(span or ""),
                    str(matched_text or ""),
                    clean_method,
                    conf_val,
                    clean_status,
                    clean_assessed,
                    clean_digest,
                    clean_prompt_hash,
                ),
            )
        row = self.database.fetchone(
            "SELECT * FROM entity_mentions WHERE id = ?", (mid,)
        )
        return _row_to_mention(row)

    def list_mentions(
        self,
        *,
        entity_id: Optional[str] = None,
        signal_id: Optional[str] = None,
        scenario_id: Optional[str] = None,
        indicator_id: Optional[str] = None,
        resolution_status: Optional[str] = None,
        verified_only: bool = False,
    ) -> list[dict[str, Any]]:
        """List mentions with computed `verified` flag."""
        clauses: list[str] = []
        params: list[Any] = []
        if entity_id:
            clauses.append("m.entity_id = ?")
            params.append(entity_id)
        if signal_id:
            clauses.append("m.signal_id = ?")
            params.append(signal_id)
        if scenario_id:
            clauses.append("m.scenario_id = ?")
            params.append(scenario_id)
        if indicator_id:
            clauses.append("m.indicator_id = ?")
            params.append(indicator_id)
        if resolution_status:
            clauses.append("m.resolution_status = ?")
            params.append(resolution_status)
        if verified_only:
            clauses.append(
                "m.resolution_status = 'resolved' AND m.assessed_by != 'llm'"
            )

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = self.database.fetchall(
            f"""
            SELECT m.*, e.canonical_name AS entity_name, e.type AS entity_type, e.external_id
            FROM entity_mentions m
            JOIN entities e ON e.id = m.entity_id
            {where_sql}
            ORDER BY m.created_at DESC, m.id
            """,
            tuple(params),
        )
        return [_row_to_mention(r) for r in rows]

    def review_mention(
        self,
        *,
        mention_id: str,
        resolution_status: str,
        reviewer: str,
    ) -> dict[str, Any]:
        """Human review of a pending_review mention (sets assessed_by='human_expert')."""
        clean_reviewer = str(reviewer or "").strip()
        if clean_reviewer.lower() in _NON_HUMAN_REVIEWERS or len(clean_reviewer) < 2:
            raise KnowledgeGraphValidationError(
                "A named human reviewer is required to review entity mentions."
            )
        clean_status = str(resolution_status or "").strip().lower()
        if clean_status not in ("resolved", "rejected"):
            raise KnowledgeGraphValidationError(
                "Reviewed resolution_status must be 'resolved' or 'rejected'."
            )
        existing = self.database.fetchone(
            "SELECT * FROM entity_mentions WHERE id = ?", (mention_id,)
        )
        if existing is None:
            raise KnowledgeGraphValidationError(f"Mention not found: {mention_id!r}")

        with self.database.transaction():
            self.database.execute(
                """
                UPDATE entity_mentions
                SET resolution_status = ?, assessed_by = 'human_expert'
                WHERE id = ?
                """,
                (clean_status, mention_id),
            )
        updated = self.database.fetchone(
            "SELECT * FROM entity_mentions WHERE id = ?", (mention_id,)
        )
        return _row_to_mention(updated)

    # --------------------------------------------------------
    # RELATIONS
    # --------------------------------------------------------

    def create_relation(
        self,
        *,
        from_entity_id: str,
        to_entity_id: str,
        relation_type: str,
        source: str = "",
        assessed_by: str = "human_expert",
        relation_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """Create a reviewed relation between two entities. Rejects LLM-assessed relations."""
        clean_assessed = str(assessed_by or "").strip().lower()
        if clean_assessed == "llm":
            raise KnowledgeGraphValidationError(
                "Cannot create entity_relations from LLM output without human review."
            )
        if clean_assessed not in VALID_RELATION_ASSESSED_BY:
            raise KnowledgeGraphValidationError(
                f"Invalid assessed_by {assessed_by!r}; expected one of {sorted(VALID_RELATION_ASSESSED_BY)}."
            )
        if from_entity_id == to_entity_id:
            raise KnowledgeGraphValidationError(
                "Self-referential entity relations are not allowed."
            )
        clean_rel_type = str(relation_type or "").strip()
        if not clean_rel_type:
            raise KnowledgeGraphValidationError("relation_type must not be empty.")
        clean_source = str(source or "").strip()

        existing = self.database.fetchone(
            """
            SELECT * FROM entity_relations
            WHERE from_entity_id = ? AND to_entity_id = ? AND relation_type = ? AND source = ?
            """,
            (from_entity_id, to_entity_id, clean_rel_type, clean_source),
        )
        if existing is not None:
            return dict(existing)

        rid = str(relation_id or uuid.uuid4()).strip()
        with self.database.transaction():
            self.database.execute(
                """
                INSERT INTO entity_relations (
                    id, from_entity_id, to_entity_id, relation_type, source, assessed_by
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    rid,
                    from_entity_id,
                    to_entity_id,
                    clean_rel_type,
                    clean_source,
                    clean_assessed,
                ),
            )
        row = self.database.fetchone(
            "SELECT * FROM entity_relations WHERE id = ?", (rid,)
        )
        return dict(row)

    def list_relations(
        self, *, entity_id: Optional[str] = None
    ) -> list[dict[str, Any]]:
        """List entity relations, optionally filtered to relations involving entity_id."""
        if entity_id:
            rows = self.database.fetchall(
                """
                SELECT r.*,
                       ef.canonical_name AS from_name, ef.type AS from_type,
                       et.canonical_name AS to_name, et.type AS to_type
                FROM entity_relations r
                JOIN entities ef ON ef.id = r.from_entity_id
                JOIN entities et ON et.id = r.to_entity_id
                WHERE r.from_entity_id = ? OR r.to_entity_id = ?
                ORDER BY r.created_at DESC
                """,
                (entity_id, entity_id),
            )
        else:
            rows = self.database.fetchall(
                """
                SELECT r.*,
                       ef.canonical_name AS from_name, ef.type AS from_type,
                       et.canonical_name AS to_name, et.type AS to_type
                FROM entity_relations r
                JOIN entities ef ON ef.id = r.from_entity_id
                JOIN entities et ON et.id = r.to_entity_id
                ORDER BY r.created_at DESC
                """
            )
        return [dict(r) for r in rows]

    # --------------------------------------------------------
    # CROSS-SOURCE & PROVENANCE QUERIES
    # --------------------------------------------------------

    def find_signals_mentioning_entity(
        self,
        entity_query: str,
        *,
        include_pending: bool = False,
        include_excluded: bool = False,
    ) -> list[dict[str, Any]]:
        """Return signals mentioning entity X (excluding LLM-only unverified matches by default)."""
        entity = self.get_entity(entity_query)
        if entity is None:
            return []

        clauses = ["m.entity_id = ?"]
        params: list[Any] = [entity["id"]]
        if not include_pending:
            clauses.append("m.resolution_status = 'resolved'")
            clauses.append("m.assessed_by != 'llm'")
        if not include_excluded:
            clauses.append("COALESCE(s.excluded, 0) = 0")

        rows = self.database.fetchall(
            f"""
            SELECT s.id AS signal_id, s.title, s.source_name, s.source_url,
                   s.publication_date, s.classification, s.relevance_score,
                   m.id AS mention_id, m.span, m.matched_text, m.method,
                   m.confidence, m.resolution_status, m.assessed_by,
                   m.model_digest, m.prompt_hash,
                   e.id AS entity_id, e.canonical_name AS entity_name,
                   e.type AS entity_type, e.external_id
            FROM entity_mentions m
            JOIN signals s ON s.id = m.signal_id
            JOIN entities e ON e.id = m.entity_id
            WHERE {' AND '.join(clauses)}
            ORDER BY s.created_at DESC, s.id
            """,
            tuple(params),
        )
        return [_row_to_mention(r) for r in rows]

    def find_scenarios_for_entity(
        self,
        entity_query: str,
        *,
        include_pending: bool = False,
        include_excluded: bool = False,
    ) -> list[dict[str, Any]]:
        """Return scenarios linked to signals about entity X (or directly mentioning entity X)."""
        entity = self.get_entity(entity_query)
        if entity is None:
            return []

        status_clause = (
            "1=1"
            if include_pending
            else "m.resolution_status = 'resolved' AND m.assessed_by != 'llm'"
        )
        excl_clause = "1=1" if include_excluded else "COALESCE(sc.excluded, 0) = 0"
        sig_excl_clause = "1=1" if include_excluded else "COALESCE(s.excluded, 0) = 0"

        rows = self.database.fetchall(
            f"""
            SELECT sc.id AS scenario_id, sc.title AS scenario_title,
                   sc.generation_method, sc.status AS scenario_status,
                   sc.model_name, sc.created_at AS scenario_created_at,
                   s.id AS signal_id, s.title AS signal_title, s.source_name,
                   ss.relationship_description,
                   pss.influence_weight, pss.influence_description,
                   m.id AS mention_id, m.span, m.matched_text, m.method,
                   m.confidence, m.resolution_status, m.assessed_by,
                   e.id AS entity_id, e.canonical_name AS entity_name, e.type AS entity_type
            FROM scenarios sc
            JOIN scenario_signals ss ON ss.scenario_id = sc.id
            JOIN signals s ON s.id = ss.signal_id
            LEFT JOIN parameter_set_signals pss
              ON pss.parameter_set_id = sc.parameter_set_id AND pss.signal_id = s.id
            JOIN entity_mentions m ON m.signal_id = s.id
            JOIN entities e ON e.id = m.entity_id
            WHERE m.entity_id = ?
              AND {status_clause}
              AND {excl_clause}
              AND {sig_excl_clause}
            ORDER BY sc.created_at DESC, s.id
            """,
            (entity["id"],),
        )

        grouped: dict[str, dict[str, Any]] = {}
        for r in rows:
            rec = _row_to_mention(r)
            sid = str(rec["scenario_id"])
            if sid not in grouped:
                grouped[sid] = {
                    "scenario_id": sid,
                    "scenario_title": rec["scenario_title"],
                    "generation_method": rec["generation_method"],
                    "scenario_status": rec["scenario_status"],
                    "model_name": rec["model_name"],
                    "scenario_created_at": rec["scenario_created_at"],
                    "entity_id": rec["entity_id"],
                    "entity_name": rec["entity_name"],
                    "entity_type": rec["entity_type"],
                    "linked_signals": [],
                    "verified": False,
                }
            grouped[sid]["linked_signals"].append(
                {
                    "signal_id": rec["signal_id"],
                    "signal_title": rec["signal_title"],
                    "source_name": rec["source_name"],
                    "relationship_description": rec["relationship_description"],
                    "influence_weight": rec["influence_weight"],
                    "influence_description": rec["influence_description"],
                    "mention_id": rec["mention_id"],
                    "span": rec["span"],
                    "matched_text": rec["matched_text"],
                    "method": rec["method"],
                    "resolution_status": rec["resolution_status"],
                    "assessed_by": rec["assessed_by"],
                    "verified": rec["verified"],
                }
            )
            if rec["verified"]:
                grouped[sid]["verified"] = True

        return list(grouped.values())

    def find_co_mentioned_entities(
        self,
        *,
        min_independent_sources: int = 2,
        include_pending: bool = False,
    ) -> list[dict[str, Any]]:
        """
        Return entity pairs co-mentioned in the same signal across >= min_independent_sources
        independent sources. Co-mention is NOT corroboration.
        """
        status_clause = (
            "1=1"
            if include_pending
            else "m1.resolution_status = 'resolved' AND m1.assessed_by != 'llm' "
            "AND m2.resolution_status = 'resolved' AND m2.assessed_by != 'llm'"
        )
        rows = self.database.fetchall(
            f"""
            SELECT m1.entity_id AS entity_a_id, e1.canonical_name AS entity_a_name, e1.type AS entity_a_type,
                   m2.entity_id AS entity_b_id, e2.canonical_name AS entity_b_name, e2.type AS entity_b_type,
                   s.id AS signal_id, s.source_name, s.metadata_json
            FROM entity_mentions m1
            JOIN entity_mentions m2
              ON m1.signal_id = m2.signal_id
             AND m1.entity_id < m2.entity_id
             AND m1.span != m2.span
            JOIN signals s ON s.id = m1.signal_id
            JOIN entities e1 ON e1.id = m1.entity_id
            JOIN entities e2 ON e2.id = m2.entity_id
            WHERE m1.signal_id IS NOT NULL
              AND COALESCE(s.excluded, 0) = 0
              AND {status_clause}
            """
        )

        pairs: dict[tuple[str, str], dict[str, Any]] = {}
        for r in rows:
            key = (str(r["entity_a_id"]), str(r["entity_b_id"]))
            if key not in pairs:
                pairs[key] = {
                    "entity_a_id": key[0],
                    "entity_a_name": r["entity_a_name"],
                    "entity_a_type": r["entity_a_type"],
                    "entity_b_id": key[1],
                    "entity_b_name": r["entity_b_name"],
                    "entity_b_type": r["entity_b_type"],
                    "sources": set(),
                    "independence_groups": set(),
                    "signal_ids": set(),
                    "corroboration": False,
                    "note": "Co-mention only; does not establish corroboration or causal relation.",
                }
            src = str(r["source_name"] or "unknown").strip().lower()
            pairs[key]["sources"].add(src)
            pairs[key]["signal_ids"].add(str(r["signal_id"]))
            try:
                meta = json.loads(r["metadata_json"] or "{}")
            except json.JSONDecodeError:
                meta = {}
            indep = str(meta.get("independence_group") or src).strip().lower()
            pairs[key]["independence_groups"].add(indep)

        results: list[dict[str, Any]] = []
        for entry in pairs.values():
            src_count = len(entry["sources"])
            if src_count >= int(min_independent_sources):
                results.append(
                    {
                        "entity_a_id": entry["entity_a_id"],
                        "entity_a_name": entry["entity_a_name"],
                        "entity_a_type": entry["entity_a_type"],
                        "entity_b_id": entry["entity_b_id"],
                        "entity_b_name": entry["entity_b_name"],
                        "entity_b_type": entry["entity_b_type"],
                        "independent_source_count": src_count,
                        "sources": sorted(entry["sources"]),
                        "signal_count": len(entry["signal_ids"]),
                        "signal_ids": sorted(entry["signal_ids"]),
                        "corroboration": False,
                        "note": entry["note"],
                    }
                )
        results.sort(
            key=lambda x: (
                -x["independent_source_count"],
                -x["signal_count"],
                x["entity_a_name"],
            )
        )
        return results

    def get_scenario_entity_provenance(self, scenario_id: str) -> list[dict[str, Any]]:
        """Trace full provenance chain: scenario -> scenario_signals -> signal -> entity_mentions -> entity."""
        rows = self.database.fetchall(
            """
            SELECT sc.id AS scenario_id, sc.title AS scenario_title,
                   ss.signal_id, ss.relationship_description,
                   pss.influence_weight, pss.influence_description,
                   s.title AS signal_title, s.source_name, s.source_url,
                   m.id AS mention_id, m.span, m.matched_text, m.method,
                   m.confidence, m.resolution_status, m.assessed_by,
                   e.id AS entity_id, e.type AS entity_type,
                   e.canonical_name AS entity_name, e.external_id
            FROM scenarios sc
            JOIN scenario_signals ss ON ss.scenario_id = sc.id
            JOIN signals s ON s.id = ss.signal_id
            LEFT JOIN parameter_set_signals pss
              ON pss.parameter_set_id = sc.parameter_set_id AND pss.signal_id = s.id
            JOIN entity_mentions m ON m.signal_id = s.id
            JOIN entities e ON e.id = m.entity_id
            WHERE sc.id = ?
            ORDER BY COALESCE(pss.influence_weight, 0) DESC, e.canonical_name
            """,
            (scenario_id,),
        )
        return [_row_to_mention(r) for r in rows]
