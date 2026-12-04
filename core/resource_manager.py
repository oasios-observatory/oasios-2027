"""OASIOS — Resource Monitoring and Memory Guard for CPU-Only Execution."""

from __future__ import annotations

import os
import resource
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional


@dataclass
class ResourceSnapshot:
    """Point-in-time CPU and memory telemetry."""

    timestamp: float
    label: str
    process_rss_mb: float
    system_available_mb: Optional[float] = None
    load_avg_1m: Optional[float] = None


class ResourceManager:
    """Tracks process/system memory and CPU load without external dependencies."""

    def __init__(self, min_free_mb: float = 1536.0) -> None:
        self.min_free_mb = float(min_free_mb)
        self._samples: list[ResourceSnapshot] = []

    @staticmethod
    def _read_process_rss_mb() -> float:
        proc_status = Path("/proc/self/status")
        if proc_status.exists():
            try:
                for line in proc_status.read_text(encoding="utf-8").splitlines():
                    if line.startswith("VmRSS:"):
                        kb = float(line.split()[1])
                        return round(kb / 1024.0, 2)
            except Exception:
                pass
        try:
            # Linux ru_maxrss is in KiB
            rss_kb = float(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
            return round(rss_kb / 1024.0, 2)
        except Exception:
            return 0.0

    @staticmethod
    def _read_system_available_mb() -> Optional[float]:
        meminfo = Path("/proc/meminfo")
        if meminfo.exists():
            try:
                for line in meminfo.read_text(encoding="utf-8").splitlines():
                    if line.startswith("MemAvailable:"):
                        kb = float(line.split()[1])
                        return round(kb / 1024.0, 2)
            except Exception:
                pass
        return None

    @staticmethod
    def _read_load_avg_1m() -> Optional[float]:
        try:
            return round(float(os.getloadavg()[0]), 3)
        except (AttributeError, OSError):
            return None

    def snapshot(self, label: str = "sample") -> ResourceSnapshot:
        """Capture and record a resource snapshot."""
        snap = ResourceSnapshot(
            timestamp=time.time(),
            label=label,
            process_rss_mb=self._read_process_rss_mb(),
            system_available_mb=self._read_system_available_mb(),
            load_avg_1m=self._read_load_avg_1m(),
        )
        self._samples.append(snap)
        return snap

    def should_unload_model(self, min_free_mb: Optional[float] = None) -> bool:
        """Return True when available system memory is below threshold."""
        threshold = self.min_free_mb if min_free_mb is None else float(min_free_mb)
        avail = self._read_system_available_mb()
        if avail is None:
            return False
        return avail < threshold

    def summary(self) -> dict[str, Any]:
        """Return aggregated telemetry across recorded snapshots."""
        if not self._samples:
            self.snapshot("summary")
        rss_vals = [s.process_rss_mb for s in self._samples]
        avail_vals = [
            s.system_available_mb
            for s in self._samples
            if s.system_available_mb is not None
        ]
        load_vals = [
            s.load_avg_1m for s in self._samples if s.load_avg_1m is not None
        ]
        return {
            "sample_count": len(self._samples),
            "peak_rss_mb": max(rss_vals) if rss_vals else 0.0,
            "latest_rss_mb": rss_vals[-1] if rss_vals else 0.0,
            "min_available_mb": min(avail_vals) if avail_vals else None,
            "latest_load_avg_1m": load_vals[-1] if load_vals else None,
        }
