"""Morphological consistency matrix loader, validator, sampler, and coverage reporter."""

from __future__ import annotations

import json
import random
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path
from typing import Any, Optional, Sequence

VALID_RATINGS = frozenset({"consistent", "conditional", "inconsistent"})
ALL_TEMPLATE_RATINGS = frozenset(
    {"consistent", "conditional", "inconsistent", "unrated"}
)
EXAMPLE_MATRIX_LABEL = "example matrix, not human-reviewed"


def is_example_matrix_version(version: Optional[str]) -> bool:
    """Return True when matrix_version refers to a bundled example matrix."""
    return str(version or "").strip().lower().startswith("example")


_SCHEMA_PATH = (
    Path(__file__).resolve().parents[1] / "config" / "schemas" / "parameter_schema.json"
)


class ConsistencyMatrixError(ValueError):
    """Raised when a consistency matrix fails structural or governance validation."""


@dataclass(frozen=True)
class MatrixPair:
    param_a: str
    value_a: str
    param_b: str
    value_b: str
    rating: str
    reason: str


def load_schema_dimensions(
    schema_path: Path = _SCHEMA_PATH,
) -> dict[str, dict[str, Any]]:
    """Return all categorical enums and binned numeric definitions from parameter_schema.json."""
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    dims: dict[str, dict[str, Any]] = {}
    for sec, sec_def in schema.get("properties", {}).items():
        for fld, fld_def in sec_def.get("properties", {}).items():
            path = f"{sec}.{fld}"
            if "enum" in fld_def:
                dims[path] = {"kind": "categorical", "values": list(fld_def["enum"])}
            else:
                lo = float(fld_def.get("minimum", 0.0))
                hi = float(fld_def.get("maximum", 1.0))
                dims[path] = {
                    "kind": "numeric_binned",
                    "min": lo,
                    "max": hi,
                    "values": ["low", "medium", "high"],
                }
    return dims


def bin_numeric_value(value: float, minimum: float, maximum: float) -> str:
    """Bin a numeric parameter into low / medium / high thirds."""
    span = maximum - minimum
    if span <= 0.0:
        return "medium"
    frac = (float(value) - minimum) / span
    if frac < 1.0 / 3.0:
        return "low"
    if frac < 2.0 / 3.0:
        return "medium"
    return "high"


def _parse_yaml_or_json(text: str) -> dict[str, Any]:
    try:
        import yaml  # type: ignore

        return dict(yaml.safe_load(text) or {})
    except ImportError:
        pass
    # Fallback minimal YAML parser for our structured matrix files
    stripped = text.strip()
    if stripped.startswith("{"):
        return dict(json.loads(stripped))
    data: dict[str, Any] = {"dimensions": {}, "pairs": []}
    section: Optional[str] = None
    cur_dim: Optional[str] = None
    cur_pair: Optional[dict[str, Any]] = None
    for raw_line in text.splitlines():
        if not raw_line.strip() or raw_line.strip().startswith("#"):
            continue
        indent = len(raw_line) - len(raw_line.lstrip(" "))
        line = raw_line.strip()
        if indent == 0 and ":" in line and not line.startswith("- "):
            k, v = line.split(":", 1)
            k = k.strip()
            v = v.strip().strip('"').strip("'")
            if k in ("dimensions", "pairs") and not v:
                section = k
                cur_dim = None
                cur_pair = None
            else:
                section = None
                try:
                    data[k] = float(v) if "." in v else v
                except ValueError:
                    data[k] = v
            continue
        if section == "dimensions":
            if indent <= 2 and line.endswith(":"):
                cur_dim = line[:-1].strip()
                data["dimensions"][cur_dim] = []
            elif line.startswith("- ") and cur_dim is not None:
                data["dimensions"][cur_dim].append(
                    line[2:].strip().strip('"').strip("'")
                )
            elif ":" in line and cur_dim is not None:
                # inline list [a, b]
                k, v = line.split(":", 1)
                if k.strip() == "values" and v.strip().startswith("["):
                    vals = [
                        x.strip().strip('"').strip("'")
                        for x in v.strip()[1:-1].split(",")
                        if x.strip()
                    ]
                    data["dimensions"][cur_dim] = vals
        elif section == "pairs":
            if line.startswith("- "):
                if cur_pair is not None:
                    data["pairs"].append(cur_pair)
                cur_pair = {}
                line = line[2:].strip()
            if cur_pair is not None and ":" in line:
                k, v = line.split(":", 1)
                cur_pair[k.strip()] = v.strip().strip('"').strip("'")
    if cur_pair is not None:
        data["pairs"].append(cur_pair)
    return data


def _canonical_pair_key(
    pa: str, va: str, pb: str, vb: str
) -> tuple[str, str, str, str]:
    if (pa, va) <= (pb, vb):
        return (pa, va, pb, vb)
    return (pb, vb, pa, va)


class ConsistencyMatrix:
    """Well-formed morphological consistency matrix for OASIOS parameter combinations."""

    def __init__(
        self,
        *,
        version: str,
        rated_by: str,
        rated_at: str,
        dimensions: dict[str, list[str]],
        pairs: Sequence[MatrixPair],
        conditional_probability: float = 0.25,
        schema_dims: Optional[dict[str, dict[str, Any]]] = None,
    ) -> None:
        self.version = version
        self.rated_by = rated_by
        self.rated_at = rated_at
        self.dimensions = {k: list(v) for k, v in dimensions.items()}
        self.pairs = list(pairs)
        self.conditional_probability = max(
            0.0, min(1.0, float(conditional_probability))
        )
        self.schema_dims = schema_dims or load_schema_dimensions()
        self._lookup: dict[tuple[str, str, str, str], MatrixPair] = {
            _canonical_pair_key(p.param_a, p.value_a, p.param_b, p.value_b): p
            for p in self.pairs
        }

    def _value_token(self, param_path: str, raw_value: Any) -> str:
        meta = self.schema_dims.get(param_path)
        if (
            meta
            and meta.get("kind") == "numeric_binned"
            and isinstance(raw_value, (int, float))
            and not isinstance(raw_value, bool)
        ):
            return bin_numeric_value(
                float(raw_value), float(meta["min"]), float(meta["max"])
            )
        return str(raw_value)

    def evaluate_parameters(self, params: dict[str, Any]) -> dict[str, Any]:
        """Evaluate a parameter dictionary against all rated pairs in the matrix."""
        values: dict[str, str] = {}
        for path in self.dimensions:
            sec, fld = path.split(".", 1)
            sec_obj = params.get(sec)
            if isinstance(sec_obj, dict) and fld in sec_obj:
                values[path] = self._value_token(path, sec_obj[fld])

        inconsistent: list[dict[str, str]] = []
        conditional: list[dict[str, str]] = []
        checked = 0

        dim_names = sorted(values.keys())
        for pa, pb in combinations(dim_names, 2):
            key = _canonical_pair_key(pa, values[pa], pb, values[pb])
            pair = self._lookup.get(key)
            if pair is None:
                continue
            checked += 1
            if pair.rating == "inconsistent":
                inconsistent.append(
                    {
                        "pair": f"{pair.param_a}={pair.value_a} + {pair.param_b}={pair.value_b}",
                        "reason": pair.reason,
                    }
                )
            elif pair.rating == "conditional":
                conditional.append(
                    {
                        "pair": f"{pair.param_a}={pair.value_a} + {pair.param_b}={pair.value_b}",
                        "reason": pair.reason,
                    }
                )

        score = 1.0 if checked == 0 else max(0.0, 1.0 - (len(inconsistent) / checked))
        return {
            "is_consistent": len(inconsistent) == 0,
            "checked_pairs": checked,
            "inconsistent_pairs": inconsistent,
            "conditional_pairs": conditional,
            "score": round(score, 6),
        }

    def allow_sample(
        self,
        params: dict[str, Any],
        rng: random.Random,
        *,
        conditional_probability: Optional[float] = None,
    ) -> bool:
        """Return True iff params has 0 inconsistent pairs and passes conditional probability draws."""
        ev = self.evaluate_parameters(params)
        if not ev["is_consistent"]:
            return False
        prob = (
            self.conditional_probability
            if conditional_probability is None
            else float(conditional_probability)
        )
        for _ in ev["conditional_pairs"]:
            if rng.random() >= prob:
                return False
        return True

    def compute_coverage(
        self, existing_scenarios: Optional[Sequence[dict[str, Any]]] = None
    ) -> dict[str, Any]:
        """Compute share of parameter space excluded overall and per parameter pair, plus existing inconsistent count."""
        total = len(self.pairs)
        incons = sum(1 for p in self.pairs if p.rating == "inconsistent")
        cond = sum(1 for p in self.pairs if p.rating == "conditional")
        cons = sum(1 for p in self.pairs if p.rating == "consistent")

        per_pair: dict[str, dict[str, Any]] = {}
        for p in self.pairs:
            pkey = f"{min(p.param_a, p.param_b)} x {max(p.param_a, p.param_b)}"
            entry = per_pair.setdefault(
                pkey,
                {
                    "total": 0,
                    "inconsistent": 0,
                    "conditional": 0,
                    "excluded_share": 0.0,
                },
            )
            entry["total"] += 1
            if p.rating == "inconsistent":
                entry["inconsistent"] += 1
            elif p.rating == "conditional":
                entry["conditional"] += 1
        for entry in per_pair.values():
            entry["excluded_share"] = (
                round(entry["inconsistent"] / entry["total"], 4)
                if entry["total"]
                else 0.0
            )

        inconsistent_existing = 0
        checked_existing = 0
        if existing_scenarios:
            for sc in existing_scenarios:
                params = (
                    sc.get("parameters")
                    or sc.get("structured_data")
                    or sc.get("assembled_data")
                    or {}
                )
                if isinstance(params, str):
                    try:
                        params = json.loads(params)
                    except Exception:
                        params = {}
                if isinstance(params, dict) and params:
                    checked_existing += 1
                    if not self.evaluate_parameters(params)["is_consistent"]:
                        inconsistent_existing += 1

        return {
            "version": self.version,
            "rated_by": self.rated_by,
            "total_pairs": total,
            "consistent_pairs": cons,
            "conditional_pairs": cond,
            "inconsistent_pairs": incons,
            "excluded_share": round(incons / total, 4) if total else 0.0,
            "per_parameter_pair": per_pair,
            "existing_scenarios_checked": checked_existing,
            "existing_scenarios_inconsistent": inconsistent_existing,
        }


def load_consistency_matrix(
    path: str | Path = Path("config/consistency_matrix.yaml"),
    *,
    expected_version: Optional[str] = None,
    allow_unrated: bool = False,
) -> ConsistencyMatrix:
    """Load and strictly validate a morphological consistency matrix."""
    fpath = Path(path)
    if not fpath.exists():
        raise ConsistencyMatrixError(f"Consistency matrix file not found: {fpath}")
    raw = _parse_yaml_or_json(fpath.read_text(encoding="utf-8"))

    version = str(raw.get("version") or "").strip()
    if not version:
        raise ConsistencyMatrixError(
            "Consistency matrix requires a non-empty 'version'."
        )
    if expected_version and expected_version != version:
        raise ConsistencyMatrixError(
            f"Consistency matrix version mismatch: expected {expected_version!r}, found {version!r}."
        )

    rated_by = str(raw.get("rated_by") or "").strip()
    if not rated_by:
        raise ConsistencyMatrixError(
            "Consistency matrix requires a named 'rated_by' rater."
        )

    rated_at = str(raw.get("rated_at") or "").strip()
    if not rated_at:
        raise ConsistencyMatrixError("Consistency matrix requires 'rated_at'.")

    raw_dims = raw.get("dimensions") or {}
    if not isinstance(raw_dims, dict) or len(raw_dims) < 2:
        raise ConsistencyMatrixError(
            "Consistency matrix requires at least 2 dimensions."
        )
    dimensions: dict[str, list[str]] = {
        str(k): [str(v) for v in vals] for k, vals in raw_dims.items()
    }

    raw_pairs = raw.get("pairs") or []
    if not isinstance(raw_pairs, list):
        raise ConsistencyMatrixError("Consistency matrix 'pairs' must be a list.")

    parsed_pairs: list[MatrixPair] = []
    seen_keys: set[tuple[str, str, str, str]] = set()
    for item in raw_pairs:
        pa = str(item.get("param_a") or "").strip()
        va = str(item.get("value_a") or "").strip()
        pb = str(item.get("param_b") or "").strip()
        vb = str(item.get("value_b") or "").strip()
        rating = str(item.get("rating") or "").strip()
        reason = str(item.get("reason") or "").strip()

        if rating == "unrated" and not allow_unrated:
            raise ConsistencyMatrixError(
                f"Consistency matrix contains unrated pair ({pa}={va}, {pb}={vb}) and cannot be used in generation."
            )
        if rating not in ALL_TEMPLATE_RATINGS:
            raise ConsistencyMatrixError(
                f"Invalid or missing rating {rating!r} for pair ({pa}={va}, {pb}={vb})."
            )
        if rating in ("conditional", "inconsistent") and not reason:
            raise ConsistencyMatrixError(
                f"Pair ({pa}={va}, {pb}={vb}) rated {rating!r} requires a non-empty 'reason'."
            )
        key = _canonical_pair_key(pa, va, pb, vb)
        if key in seen_keys:
            raise ConsistencyMatrixError(f"Duplicate pair in consistency matrix: {key}")
        seen_keys.add(key)
        parsed_pairs.append(MatrixPair(pa, va, pb, vb, rating, reason))

    # Verify completeness across all cross-dimension value pairs
    expected_keys: set[tuple[str, str, str, str]] = set()
    for pa, pb in combinations(sorted(dimensions.keys()), 2):
        for va in dimensions[pa]:
            for vb in dimensions[pb]:
                expected_keys.add(_canonical_pair_key(pa, va, pb, vb))

    missing = expected_keys - seen_keys
    if missing:
        sample = sorted(missing)[:3]
        raise ConsistencyMatrixError(
            f"Consistency matrix is missing {len(missing)} pair(s), e.g. {sample}."
        )

    return ConsistencyMatrix(
        version=version,
        rated_by=rated_by,
        rated_at=rated_at,
        dimensions=dimensions,
        pairs=parsed_pairs,
        conditional_probability=float(raw.get("conditional_probability", 0.25)),
    )


def generate_matrix_template_yaml(
    output_path: str | Path = Path("config/consistency_matrix_template.yaml"),
) -> Path:
    """Generate an unrated template YAML containing every parameter pair from parameter_schema.json."""
    dims = load_schema_dimensions()
    lines = [
        "# OASIOS Morphological Consistency Matrix Template (UNRATED — HUMAN REVIEW REQUIRED)",
        "# Fill in rated_by, rated_at, and each pair's rating (consistent | conditional | inconsistent) + reason.",
        'version: "template-1.0"',
        'rated_by: ""',
        'rated_at: ""',
        "conditional_probability: 0.25",
        "dimensions:",
    ]
    for path in sorted(dims.keys()):
        lines.append(f"  {path}:")
        for val in dims[path]["values"]:
            lines.append(f'    - "{val}"')
    lines.append("pairs:")
    for pa, pb in combinations(sorted(dims.keys()), 2):
        for va in dims[pa]["values"]:
            for vb in dims[pb]["values"]:
                lines.extend(
                    [
                        f'  - param_a: "{pa}"',
                        f'    value_a: "{va}"',
                        f'    param_b: "{pb}"',
                        f'    value_b: "{vb}"',
                        '    rating: ""',
                        '    reason: ""',
                    ]
                )
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out
