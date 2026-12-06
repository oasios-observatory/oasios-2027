"""Repository for signposts, discriminating-power scoring, and append-only signpost_status."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional, Sequence

from database.database import Database

_NON_HUMAN_DEFINERS = frozenset(
    {"", "unreviewed_import", "llm", "auto", "system", "unknown", "tbd"}
)


class SignpostValidationError(ValueError):
    """Raised when a signpost definition violates governance rules."""


class SignpostImmutabilityError(RuntimeError):
    """Raised when attempting to update or delete append-only signpost_status rows."""


def _utc_now_iso() -> str:
    return (
        datetime.now(timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


class SignpostRepository:
    """SQLite repository for signposts and append-only signpost_status evaluations."""

    def __init__(self, database: Database) -> None:
        self.database = database

    def _has_active_hypothesis(self, hypothesis_id: Optional[str]) -> bool:
        if not hypothesis_id or not str(hypothesis_id).strip():
            return False
        row = self.database.fetchone(
            "SELECT id, hypothesis_key, status FROM causal_hypotheses WHERE id = ?",
            (str(hypothesis_id).strip(),),
        )
        if row is not None and str(row["status"]) == "active":
            return True
        latest = self.database.fetchone(
            "SELECT status FROM causal_hypotheses WHERE hypothesis_key = ? ORDER BY version DESC LIMIT 1",
            (str(hypothesis_id).strip(),),
        )
        return latest is not None and str(latest["status"]) == "active"

    def create_signpost(
        self,
        *,
        signpost_key: str,
        archetype_id: str,
        indicator_id: str,
        direction: str,
        threshold_operator: str,
        threshold_value: float,
        rationale: str = "",
        hypothesis_id: Optional[str] = None,
        claim_id: Optional[str] = None,
        defined_by: str = "",
        condition_type: str = "threshold",
        version: int = 1,
        all_archetypes: Optional[Sequence[str]] = None,
    ) -> dict[str, Any]:
        """Register a signpost; forces status='draft' unless defined_by, rationale, and active hypothesis exist."""
        if direction not in ("supports", "against"):
            raise SignpostValidationError(f"Invalid direction {direction!r}.")
        if condition_type not in ("threshold", "trend"):
            raise SignpostValidationError(f"Invalid condition_type {condition_type!r}.")
        if threshold_operator not in (">=", ">", "<=", "<"):
            raise SignpostValidationError(
                f"Invalid threshold_operator {threshold_operator!r}."
            )

        clean_definer = str(defined_by or "").strip()
        clean_rationale = str(rationale or "").strip()
        has_definer = (
            clean_definer.lower() not in _NON_HUMAN_DEFINERS and len(clean_definer) >= 2
        )
        has_rationale = len(clean_rationale) >= 5
        has_active_hyp = self._has_active_hypothesis(hypothesis_id)

        effective_status = (
            "active" if (has_definer and has_rationale and has_active_hyp) else "draft"
        )

        sid = str(uuid.uuid4())
        with self.database.transaction():
            self.database.execute(
                """
                INSERT INTO signposts (
                    id, signpost_key, archetype_id, indicator_id, direction,
                    condition_type, threshold_operator, threshold_value,
                    rationale, hypothesis_id, claim_id, defined_by, defined_at,
                    version, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    sid,
                    str(signpost_key).strip(),
                    str(archetype_id).strip(),
                    str(indicator_id).strip(),
                    direction,
                    condition_type,
                    threshold_operator,
                    float(threshold_value),
                    clean_rationale,
                    hypothesis_id if hypothesis_id else None,
                    claim_id if claim_id else None,
                    clean_definer,
                    _utc_now_iso(),
                    int(version),
                    effective_status,
                ),
            )
        self.recompute_discriminating_power(all_archetypes=all_archetypes)
        row = self.get_signpost(sid)
        assert row is not None
        return row

    def recompute_discriminating_power(
        self, *, all_archetypes: Optional[Sequence[str]] = None
    ) -> None:
        """Compute discriminating_score and is_non_discriminating across active signposts."""
        rows = [dict(r) for r in self.database.fetchall("SELECT * FROM signposts")]
        if not rows:
            return
        archetype_universe = (
            set(all_archetypes)
            if all_archetypes
            else {str(r["archetype_id"]) for r in rows}
        )
        n_arch = max(1, len(archetype_universe))

        # Group by signpost_key (or indicator+condition+threshold) to see which archetypes it supports/opposes
        groups: dict[str, list[dict[str, Any]]] = {}
        for r in rows:
            gkey = str(r["signpost_key"])
            groups.setdefault(gkey, []).append(r)

        with self.database.transaction():
            for gkey, items in groups.items():
                sup = {
                    str(i["archetype_id"])
                    for i in items
                    if i["direction"] == "supports" and i["status"] == "active"
                }
                opp = {
                    str(i["archetype_id"])
                    for i in items
                    if i["direction"] == "against" and i["status"] == "active"
                }
                # Non-discriminating if it supports every archetype in the universe (when >= 2 archetypes exist)
                # or supports/opposes none of them
                if (len(archetype_universe) >= 2 and len(sup) >= n_arch) or (
                    len(sup) == 0 and len(opp) == 0
                ):
                    non_disc = 1
                    score = 0
                else:
                    non_disc = 0
                    score = len(sup) + len(opp)
                for i in items:
                    self.database.execute(
                        "UPDATE signposts SET discriminating_score = ?, is_non_discriminating = ? WHERE id = ?",
                        (score, non_disc, str(i["id"])),
                    )

    def get_signpost(self, signpost_id: str) -> Optional[dict[str, Any]]:
        row = self.database.fetchone(
            "SELECT * FROM signposts WHERE id = ?", (signpost_id,)
        )
        if row is None:
            return None
        d = dict(row)
        d["is_non_discriminating"] = bool(d.get("is_non_discriminating"))
        return d

    def list_signposts(
        self, *, status: Optional[str] = None, archetype_id: Optional[str] = None
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if status and status != "all":
            clauses.append("status = ?")
            params.append(status)
        if archetype_id:
            clauses.append("archetype_id = ?")
            params.append(archetype_id)
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        try:
            rows = self.database.fetchall(
                f"SELECT * FROM signposts {where_sql} ORDER BY archetype_id ASC, signpost_key ASC",
                tuple(params),
            )
        except Exception:
            return []
        out = []
        for r in rows:
            d = dict(r)
            d["is_non_discriminating"] = bool(d.get("is_non_discriminating"))
            out.append(d)
        return out

    def record_status(self, payload: dict[str, Any]) -> dict[str, Any]:
        sid = str(uuid.uuid4())
        with self.database.transaction():
            self.database.execute(
                """
                INSERT INTO signpost_status (
                    id, signpost_id, evaluated_at, snapshot_id, status,
                    evidence_value, interval_low, interval_high, uncertainty_label,
                    trend_result_id, adequacy_status, adequacy_label, inputs_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    sid,
                    str(payload["signpost_id"]),
                    str(payload.get("evaluated_at") or _utc_now_iso()),
                    payload.get("snapshot_id"),
                    str(payload["status"]),
                    payload.get("evidence_value"),
                    payload.get("interval_low"),
                    payload.get("interval_high"),
                    payload.get("uncertainty_label"),
                    payload.get("trend_result_id"),
                    payload.get("adequacy_status"),
                    payload.get("adequacy_label"),
                    json.dumps(payload.get("inputs") or {}, sort_keys=True),
                ),
            )
        row = self.database.fetchone(
            "SELECT * FROM signpost_status WHERE id = ?", (sid,)
        )
        return self._deserialize_status(dict(row)) if row else {"id": sid}

    @staticmethod
    def _deserialize_status(row: dict[str, Any]) -> dict[str, Any]:
        d = dict(row)
        d["inputs"] = json.loads(d.get("inputs_json") or "{}")
        return d

    def update_status(self, status_id: str, **kwargs: Any) -> None:
        raise SignpostImmutabilityError(
            "signpost_status is append-only; updates are forbidden."
        )

    def delete_status(self, status_id: str) -> None:
        raise SignpostImmutabilityError(
            "signpost_status is append-only; deletes are forbidden."
        )

    def get_latest_status(self, signpost_id: str) -> Optional[dict[str, Any]]:
        try:
            row = self.database.fetchone(
                "SELECT * FROM signpost_status WHERE signpost_id = ? ORDER BY evaluated_at DESC, rowid DESC LIMIT 1",
                (signpost_id,),
            )
        except Exception:
            return None
        return self._deserialize_status(dict(row)) if row is not None else None

    def get_status_history(self, signpost_id: str) -> list[dict[str, Any]]:
        try:
            rows = self.database.fetchall(
                "SELECT * FROM signpost_status WHERE signpost_id = ? ORDER BY evaluated_at ASC, rowid ASC",
                (signpost_id,),
            )
        except Exception:
            return []
        return [self._deserialize_status(dict(r)) for r in rows]

    def sync_from_config(
        self, config_path: str | Path = Path("config/signposts.yaml")
    ) -> list[dict[str, Any]]:
        """Load signpost definitions from config/signposts.yaml (without overwriting existing keys)."""
        path = Path(config_path)
        if not path.exists():
            return self.list_signposts()
        text = path.read_text(encoding="utf-8")
        try:
            import yaml  # type: ignore

            raw = yaml.safe_load(text) or {}
            items = list(raw.get("signposts") or [])
            archetypes = list((raw.get("archetypes") or {}).keys())
        except ImportError:
            items = []
            archetypes = []
            cur: Optional[dict[str, Any]] = None
            in_sp = False
            in_arch = False
            for rl in text.splitlines():
                line = rl.strip()
                if not line or line.startswith("#"):
                    continue
                if line == "archetypes:":
                    in_arch, in_sp = True, False
                    continue
                if line == "signposts:":
                    in_arch, in_sp = False, True
                    continue
                if in_arch and ":" in line:
                    archetypes.append(line.split(":", 1)[0].strip())
                elif in_sp:
                    if line.startswith("- "):
                        if cur is not None:
                            items.append(cur)
                        cur = {}
                        line = line[2:].strip()
                    if cur is not None and ":" in line:
                        k, v = line.split(":", 1)
                        v = v.strip().strip('"').strip("'")
                        cur[k.strip()] = v
            if cur is not None:
                items.append(cur)

        existing = {
            (str(s["signpost_key"]), str(s["archetype_id"]))
            for s in self.list_signposts()
        }
        for item in items:
            key = str(item.get("signpost_key") or "").strip()
            arch = str(item.get("archetype_id") or "").strip()
            if not key or not arch or (key, arch) in existing:
                continue
            self.create_signpost(
                signpost_key=key,
                archetype_id=arch,
                indicator_id=str(item.get("indicator_id") or ""),
                direction=str(item.get("direction") or "supports"),
                condition_type=str(item.get("condition_type") or "threshold"),
                threshold_operator=str(item.get("threshold_operator") or ">="),
                threshold_value=float(item.get("threshold_value") or 0.0),
                rationale=str(item.get("rationale") or ""),
                hypothesis_id=item.get("hypothesis_id") or None,
                claim_id=item.get("claim_id") or None,
                defined_by=str(item.get("defined_by") or ""),
                all_archetypes=archetypes or None,
            )
        return self.list_signposts()
