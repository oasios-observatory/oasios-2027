"""Read-only API service, review workflow, restricted-source redaction, and CSV/PDF exports."""

from __future__ import annotations

import csv
import io
import tempfile
from pathlib import Path
from typing import Any, Optional

from analysis.signpost_evaluator import compute_alignment_summary
from database.database import Database
from database.repositories.claim_repository import ClaimRepository
from database.repositories.hypothesis_repository import HypothesisRepository
from database.repositories.indicator_repository import IndicatorRepository
from database.repositories.review_repository import ReviewRepository
from database.repositories.scenario_repository import ScenarioRepository
from database.repositories.signal_repository import SignalRepository
from database.repositories.signpost_repository import SignpostRepository
from database.repositories.snapshot_repository import SnapshotRepository


def _paginate(
    items: list[dict[str, Any]], limit: int, offset: int
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    lim = max(1, min(200, int(limit)))
    off = max(0, int(offset))
    total = len(items)
    sliced = items[off : off + lim]
    return sliced, {"limit": lim, "offset": off, "total": total, "count": len(sliced)}


class OASIOSApiService:
    """Service layer backing the read-only OASIOS REST API and review workflow."""

    def __init__(self, database: Database) -> None:
        self.database = database
        self.scenarios = ScenarioRepository(database)
        self.signals = SignalRepository(database)
        self.indicators = IndicatorRepository(database)
        self.hypotheses = HypothesisRepository(database)
        self.claims = ClaimRepository(database)
        self.signposts = SignpostRepository(database)
        self.snapshots = SnapshotRepository(database)
        self.reviews = ReviewRepository(database)

    def _active_snapshot_id(self, requested: Optional[str] = None) -> Optional[str]:
        snaps = self.snapshots.list_snapshots()
        if requested:
            req = str(requested)
            known = {str(s["id"]) for s in snaps}
            if req not in known:
                raise ValueError(f"Unknown snapshot_id: {req}")
            return req
        if snaps:
            return str(snaps[0]["id"])
        return None

    def health(self) -> dict[str, Any]:
        return {
            "status": "ok",
            "epistemic_status": "system_diagnostic",
            "snapshot_id": self._active_snapshot_id(),
            "database": "connected" if self.database.is_connected() else "disconnected",
        }

    def _envelope(
        self,
        *,
        items: list[dict[str, Any]],
        pagination: dict[str, int],
        epistemic_status: str,
        snapshot_id: Optional[str],
        provenance_links: Optional[list[str]] = None,
        extra: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "epistemic_status": epistemic_status,
            "snapshot_id": snapshot_id,
            "provenance": {
                "source_registry_enforced": True,
                "links": provenance_links or [],
            },
            "pagination": pagination,
            "items": items,
        }
        if extra:
            payload.update(extra)
        return payload

    def get_scenarios(
        self,
        *,
        item_id: Optional[str] = None,
        generation_method: Optional[str] = None,
        status: Optional[str] = None,
        include_rejected: bool = False,
        snapshot_id: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        rows = self.scenarios.get_all(include_excluded=False)
        rejected = self.reviews.get_rejected_ids("scenario")
        latest_reviews = self.reviews.get_latest_decisions(item_type="scenario")

        filtered: list[dict[str, Any]] = []
        for r in rows:
            sid = str(r["id"])
            if item_id and sid != item_id:
                continue
            if not include_rejected and sid in rejected:
                continue
            if generation_method and r.get("generation_method") != generation_method:
                continue
            if status and r.get("status") != status:
                continue
            dec = latest_reviews.get(("scenario", sid))
            filtered.append(
                {
                    "id": sid,
                    "title": r.get("title"),
                    "summary": r.get("summary"),
                    "generation_method": r.get("generation_method"),
                    "model_name": r.get("model_name"),
                    "model_version": r.get("model_version"),
                    "schema_version": r.get("schema_version") or "1.0",
                    "multi_asi": (
                        (r.get("structured_data") or {}).get("multi_asi")
                        if isinstance(r.get("structured_data"), dict)
                        else None
                    ),
                    "status": r.get("status"),
                    "epistemic_status": r.get("epistemic_status") or "imagined",
                    "assessed_by": r.get("assessed_by") or "llm",
                    "review_decision": dec.get("decision") if dec else None,
                    "provenance_links": [f"/api/v1/scenarios?id={sid}"],
                }
            )

        page, pag = _paginate(filtered, limit, offset)
        return self._envelope(
            items=page,
            pagination=pag,
            epistemic_status="imagined",
            snapshot_id=self._active_snapshot_id(snapshot_id),
            provenance_links=["/api/v1/signals", "/api/v1/snapshots"],
        )

    def get_signals(
        self,
        *,
        item_id: Optional[str] = None,
        source_name: Optional[str] = None,
        classification: Optional[str] = None,
        reviewed_only: bool = True,
        snapshot_id: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        active_snap = self._active_snapshot_id(snapshot_id)
        if snapshot_id is not None:
            snap_payload = self.snapshots.load_snapshot_payload(snapshot_id)
            rows = list(snap_payload.get("signals") or [])
        else:
            rows = self.signals.get_all(
                include_excluded=False, reviewed_only=reviewed_only
            )
        fulltext_map = self.reviews.get_fulltext_allowed_map()

        filtered: list[dict[str, Any]] = []
        for r in rows:
            sig_id = str(r["id"])
            if item_id and sig_id != item_id:
                continue
            src = str(r.get("source_name") or "").strip().lower()
            if source_name and src != source_name.strip().lower():
                continue
            if classification and r.get("classification") != classification:
                continue
            ft_ok = fulltext_map.get(src, False)
            item = {
                "id": str(r["id"]),
                "title": r.get("title"),
                "description": r.get("description") if ft_ok else None,
                "content": r.get("content") if ft_ok else None,
                "full_text_allowed": ft_ok,
                "full_text_redacted": not ft_ok,
                "source_name": src,
                "source_url": r.get("source_url"),
                "classification": r.get("classification"),
                "relevance_score": r.get("relevance_score"),
                "epistemic_status": "observed_signal",
                "provenance_links": (
                    [r.get("source_url")] if r.get("source_url") else []
                ),
            }
            filtered.append(item)

        page, pag = _paginate(filtered, limit, offset)
        return self._envelope(
            items=page,
            pagination=pag,
            epistemic_status="observed_signal",
            snapshot_id=active_snap,
            provenance_links=["/api/v1/snapshots"],
        )

    def get_indicators(
        self,
        *,
        item_id: Optional[str] = None,
        status: Optional[str] = None,
        adequacy_status: Optional[str] = None,
        snapshot_id: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        rows = self.indicators.list_indicators(active_only=False)
        filtered: list[dict[str, Any]] = []
        for r in rows:
            ind_id = str(r["id"])
            if item_id and ind_id != item_id:
                continue
            if status and r.get("status") != status:
                continue
            ad = self.indicators.get_latest_adequacy(ind_id)
            ad_status = str(ad.get("adequacy_status")) if ad else "insufficient"
            if adequacy_status and ad_status != adequacy_status:
                continue
            filtered.append(
                {
                    "id": ind_id,
                    "name": r.get("name"),
                    "unit": r.get("unit"),
                    "source_id": r.get("source_id"),
                    "status": r.get("status"),
                    "adequacy_status": ad_status,
                    "mdc_value": ad.get("mdc_value") if ad else None,
                    "epistemic_status": "world_indicator",
                    "provenance_links": [f"/api/v1/indicators?id={ind_id}"],
                }
            )

        page, pag = _paginate(filtered, limit, offset)
        return self._envelope(
            items=page,
            pagination=pag,
            epistemic_status="world_indicator",
            snapshot_id=self._active_snapshot_id(snapshot_id),
            provenance_links=["/api/v1/snapshots"],
        )

    def get_hypotheses(
        self,
        *,
        item_id: Optional[str] = None,
        status: Optional[str] = None,
        include_rejected: bool = False,
        snapshot_id: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        rows = self.hypotheses.list_hypotheses(status=status)
        rejected = self.reviews.get_rejected_ids("hypothesis")
        filtered: list[dict[str, Any]] = []
        for r in rows:
            hid = str(r["id"])
            if item_id and hid != item_id:
                continue
            if not include_rejected and hid in rejected:
                continue
            filtered.append(
                {
                    **r,
                    "epistemic_status": r.get("evidence_basis") or "assumption",
                    "provenance_links": [f"/api/v1/hypotheses?id={hid}"],
                }
            )
        page, pag = _paginate(filtered, limit, offset)
        return self._envelope(
            items=page,
            pagination=pag,
            epistemic_status="causal_hypothesis",
            snapshot_id=self._active_snapshot_id(snapshot_id),
            provenance_links=["/api/v1/indicators"],
        )

    def get_claims(
        self,
        *,
        item_id: Optional[str] = None,
        status: str = "all",
        assessed_by: Optional[str] = None,
        snapshot_id: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        rows = self.claims.list_claims(status=status)
        filtered: list[dict[str, Any]] = []
        for r in rows:
            if assessed_by and r.get("assessed_by") != assessed_by:
                continue
            filtered.append(
                {
                    **r,
                    "epistemic_status": r.get("epistemic_status") or "pre_registered",
                    "provenance_links": [str(r.get("resolution_source") or "")],
                }
            )
        page, pag = _paginate(filtered, limit, offset)
        return self._envelope(
            items=page,
            pagination=pag,
            epistemic_status="pre_registered_claim",
            snapshot_id=self._active_snapshot_id(snapshot_id),
            provenance_links=["/api/v1/snapshots"],
        )

    def get_signposts(
        self,
        *,
        item_id: Optional[str] = None,
        status: Optional[str] = None,
        snapshot_id: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        rows = self.signposts.list_signposts(status=status)
        alignment = compute_alignment_summary(signpost_repository=self.signposts)
        filtered: list[dict[str, Any]] = []
        for r in rows:
            filtered.append(
                {
                    **r,
                    "epistemic_status": "indicator_alignment",
                    "provenance_links": [
                        f"/api/v1/indicators?id={r.get('indicator_id')}"
                    ],
                }
            )
        page, pag = _paginate(filtered, limit, offset)
        return self._envelope(
            items=page,
            pagination=pag,
            epistemic_status="indicator_alignment",
            snapshot_id=self._active_snapshot_id(snapshot_id),
            provenance_links=["/api/v1/indicators", "/api/v1/hypotheses"],
            extra={"indicator_alignment": alignment},
        )

    def get_snapshots(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        rows = self.snapshots.list_snapshots()
        items = [
            {
                **r,
                "epistemic_status": "corpus_snapshot",
                "provenance_links": [f"/api/v1/snapshots?id={r['id']}"],
            }
            for r in rows
        ]
        page, pag = _paginate(items, limit, offset)
        return self._envelope(
            items=page,
            pagination=pag,
            epistemic_status="corpus_snapshot",
            snapshot_id=self._active_snapshot_id(),
            provenance_links=[],
        )

    # --------------------------------------------------------
    # REVIEW WORKFLOW
    # --------------------------------------------------------

    def get_review_queue(
        self,
        *,
        item_type: Optional[str] = None,
        include_rejected: bool = False,
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        items = self.reviews.list_review_queue(
            item_type=item_type, include_rejected=include_rejected
        )
        page, pag = _paginate(items, limit, offset)
        return self._envelope(
            items=page,
            pagination=pag,
            epistemic_status="review_queue",
            snapshot_id=self._active_snapshot_id(),
            provenance_links=["/api/v1/scenarios", "/api/v1/hypotheses"],
        )

    def submit_review(
        self,
        *,
        item_type: str,
        item_id: str,
        decision: str,
        reviewer: str,
        annotation: str = "",
    ) -> dict[str, Any]:
        rec = self.reviews.record_decision(
            item_type=item_type,
            item_id=item_id,
            decision=decision,
            reviewer=reviewer,
            annotation=annotation,
        )
        return {
            "epistemic_status": "human_reviewed",
            "snapshot_id": self._active_snapshot_id(),
            "provenance": {"source_registry_enforced": True, "links": []},
            "review_decision": rec,
        }

    # --------------------------------------------------------
    # EXPORTS (CSV & PDF)
    # --------------------------------------------------------

    def export_scenarios_csv(self, *, include_rejected: bool = False) -> str:
        res = self.get_scenarios(include_rejected=include_rejected, limit=200, offset=0)
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            [
                "scenario_id",
                "title",
                "generation_method",
                "model_name",
                "status",
                "epistemic_status",
                "assessed_by",
                "snapshot_id",
            ]
        )
        snap = res["snapshot_id"] or ""
        for item in res["items"]:
            writer.writerow(
                [
                    item.get("id"),
                    item.get("title"),
                    item.get("generation_method"),
                    item.get("model_name"),
                    item.get("status"),
                    item.get("epistemic_status"),
                    item.get("assessed_by"),
                    snap,
                ]
            )
        return buf.getvalue()

    def export_signposts_csv(self) -> str:
        res = self.get_signposts(limit=200, offset=0)
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            [
                "signpost_id",
                "signpost_key",
                "archetype_id",
                "indicator_id",
                "direction",
                "threshold_operator",
                "threshold_value",
                "status",
                "epistemic_status",
                "indicator_alignment",
            ]
        )
        align_summary = res.get("indicator_alignment") or {}
        for item in res["items"]:
            writer.writerow(
                [
                    item.get("id"),
                    item.get("signpost_key"),
                    item.get("archetype_id"),
                    item.get("indicator_id"),
                    item.get("direction"),
                    item.get("threshold_operator"),
                    item.get("threshold_value"),
                    item.get("status"),
                    "indicator_alignment",
                    str(
                        align_summary.get(
                            str(item.get("archetype_id") or ""), "neutral"
                        )
                    ),
                ]
            )
        return buf.getvalue()

    def export_pdf_bytes(self, *, reviewed_only: bool = True) -> bytes:
        from analysis.pdf_report import generate_pdf_report

        with tempfile.TemporaryDirectory() as tmpdir:
            out_pdf = Path(tmpdir) / "oasios_api_report.pdf"
            generate_pdf_report(
                db_path=str(self.database.database_path),
                output_path=str(out_pdf),
                reviewed_only=reviewed_only,
                allow_dirty=True,
            )
            return out_pdf.read_bytes()
