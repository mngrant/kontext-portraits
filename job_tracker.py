import asyncio
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional


class JobTracker:
    """Persist generation jobs so we can resume polling or avoid duplicates."""

    def __init__(self, path: Optional[str] = None) -> None:
        self._path = Path(path or "job_tracker.json")
        self._lock = asyncio.Lock()
        self._jobs: Dict[str, Dict[str, Any]] = {}
        self._load()

    def _load(self) -> None:
        if not self._path.exists():
            self._jobs = {}
            return

        try:
            with self._path.open("r", encoding="utf-8") as fh:
                raw = json.load(fh)
        except (OSError, json.JSONDecodeError) as exc:
            print(f"WARNING: Could not load job tracker from {self._path}: {exc}")
            self._jobs = {}
            return

        jobs = raw.get("jobs", {})
        if not isinstance(jobs, dict):
            print(f"WARNING: Invalid job tracker format in {self._path}; starting fresh.")
            self._jobs = {}
            return

        # Normalise stored paths to absolute to avoid duplicates in future runs.
        normalised: Dict[str, Dict[str, Any]] = {}
        for request_id, payload in jobs.items():
            if not isinstance(payload, dict):
                continue
            entry = dict(payload)
            image_path = entry.get("image_path")
            if isinstance(image_path, str):
                entry["image_path"] = os.path.abspath(image_path)
            output_path = entry.get("output_path")
            if isinstance(output_path, str):
                entry["output_path"] = os.path.abspath(output_path)
            normalised[request_id] = entry

        self._jobs = normalised

    def _persist_locked(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = self._path.with_suffix(".tmp")
        data = {"jobs": self._jobs, "updated_at": datetime.utcnow().isoformat(timespec="seconds") + "Z"}
        with tmp_path.open("w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, sort_keys=True)
        os.replace(tmp_path, self._path)

    async def add_job(self, entry: Dict[str, Any]) -> None:
        request_id = entry.get("request_id")
        if not request_id:
            raise ValueError("Job entry must include a request_id")

        record = dict(entry)
        if "created_at" not in record:
            record["created_at"] = datetime.utcnow().isoformat(timespec="seconds") + "Z"
        record["status"] = record.get("status", "pending")
        image_path = record.get("image_path")
        if isinstance(image_path, str):
            record["image_path"] = os.path.abspath(image_path)
        output_path = record.get("output_path")
        if isinstance(output_path, str):
            record["output_path"] = os.path.abspath(output_path)

        async with self._lock:
            self._jobs[request_id] = record
            self._persist_locked()

    async def update_job(self, request_id: str, **updates: Any) -> None:
        async with self._lock:
            entry = self._jobs.get(request_id)
            if not entry:
                return
            if "image_path" in updates and isinstance(updates["image_path"], str):
                updates["image_path"] = os.path.abspath(updates["image_path"])
            if "output_path" in updates and isinstance(updates["output_path"], str):
                updates["output_path"] = os.path.abspath(updates["output_path"])
            entry.update(updates)
            self._persist_locked()

    async def mark_status(self, request_id: str, status: str, **updates: Any) -> None:
        updates_with_status = dict(updates)
        updates_with_status["status"] = status
        if status == "completed" and "completed_at" not in updates_with_status:
            updates_with_status["completed_at"] = datetime.utcnow().isoformat(timespec="seconds") + "Z"
        await self.update_job(request_id, **updates_with_status)

    def get_job(self, request_id: str) -> Optional[Dict[str, Any]]:
        entry = self._jobs.get(request_id)
        return dict(entry) if entry else None

    def iter_jobs(self, statuses: Optional[Iterable[str]] = None) -> List[Dict[str, Any]]:
        if statuses is None:
            return [dict(entry) for entry in self._jobs.values()]
        valid = set(statuses)
        return [dict(entry) for entry in self._jobs.values() if entry.get("status") in valid]

    def get_jobs_for_image(self, image_path: str, statuses: Optional[Iterable[str]] = None) -> List[Dict[str, Any]]:
        target = os.path.abspath(image_path)
        relevant = []
        for entry in self._jobs.values():
            if os.path.abspath(entry.get("image_path", "")) != target:
                continue
            if statuses and entry.get("status") not in set(statuses):
                continue
            relevant.append(dict(entry))
        return relevant

    def has_pending_jobs(self, image_path: str) -> bool:
        return any(
            entry.get("status") == "pending"
            for entry in self.get_jobs_for_image(image_path, statuses=("pending",))
        )

    def get_pending_job_for_index(self, image_path: str, generation_index: int) -> Optional[Dict[str, Any]]:
        for entry in self.get_jobs_for_image(image_path, statuses=("pending",)):
            if entry.get("generation_index") == generation_index:
                return dict(entry)
        return None

    def output_path_in_use(self, output_path: str) -> bool:
        target = os.path.abspath(output_path)
        return any(os.path.abspath(entry.get("output_path", "")) == target for entry in self._jobs.values())

    def describe_pending(self) -> List[Dict[str, Any]]:
        return self.iter_jobs(statuses=("pending",))
