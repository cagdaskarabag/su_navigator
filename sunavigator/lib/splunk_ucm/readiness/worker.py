"""Background execution of readiness jobs, including re-assessment after discovery or sync."""

import datetime
from typing import Any, Callable, Dict, Optional

from ..audit import AuditService
from ..config import AppConfig
from ..storage import collections as C
from ..storage.jobs import job_problem, reject
from ..storage.kvstore import DocumentStore
from ..storage.transport import SplunkdTransport
from ..util import utc_now, utc_now_iso
from . import ENGINE_VERSION
from .principal import SCHEDULER_GRANTS_KEY, read_principal
from .evaluators import EvaluationSettings
from .scoring import ScoringSettings
from .service import JOB_FAILED, JOB_RUNNING, JOB_SUCCEEDED, ReadinessService, ReadinessSettings, new_job


def _parse_iso(value: str) -> Optional[datetime.datetime]:
    try:
        return datetime.datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc)
    except (TypeError, ValueError):
        return None


def settings_from_config(config: AppConfig) -> ReadinessSettings:
    return ReadinessSettings(
        evaluation=EvaluationSettings(stale_hours=config.get_int("readiness", "stale_hours", 24, 1, 24 * 90)),
        scoring=ScoringSettings(
            ready_threshold=config.get_int("readiness", "ready_threshold", 90, 1, 100),
            partial_threshold=config.get_int("readiness", "partial_threshold", 50, 0, 100),
            min_coverage=config.get_float("readiness", "min_coverage", 0.5, 0.0, 1.0)),
        job_timeout_seconds=config.get_int("readiness", "job_timeout_seconds", 3600, 60, 86400),
        scheduled_owner=config.get("deployment", "scheduled_owner", "").strip())


class ReadinessWorker:
    def __init__(self, store: DocumentStore, config: AppConfig, is_leader: Callable[[], Optional[bool]],
                 now: Callable[[], datetime.datetime] = utc_now,
                 transport: Optional[SplunkdTransport] = None,
                 principal_reader: Optional[Callable[[str], Any]] = None):
        self.store = store
        self.config = config
        self.is_leader = is_leader
        self.now = now
        if principal_reader is None and transport is not None:
            principal_reader = lambda owner: read_principal(transport, owner)
        self.service = ReadinessService(store, AuditService(store), settings_from_config(config),
                                        principal_reader=principal_reader)

    def expire_stale(self) -> int:
        expired = 0
        for job in self.service.jobs(JOB_RUNNING, 20):
            started = _parse_iso(job.get("started_at", ""))
            if started and (self.now() - started).total_seconds() > self.service.settings.job_timeout_seconds:
                job["status"] = JOB_FAILED
                job.setdefault("errors", []).append({"code": "timeout", "message": "job exceeded timeout"})
                self.service.save_job(job)
                expired += 1
        return expired

    def _stamp(self) -> str:
        try:
            return self.now().strftime("%Y-%m-%dT%H:%M:%SZ")
        except Exception:
            return utc_now_iso()

    def _current_grants_hash(self) -> Optional[str]:
        owner = self.config.get("deployment", "scheduled_owner", "").strip()
        reader = self.service.principal_reader
        if not owner or reader is None:
            return None
        try:
            access = reader(owner)
        except Exception:
            return None
        if not getattr(access, "readable", False):
            return None
        return access.grants_fingerprint()

    def maybe_reschedule_on_principal_change(self) -> Optional[Dict[str, Any]]:
        """Queue a full assessment when the scheduler account's index grants change (issue #17).

        ``hash`` is the last fingerprint that a readiness job assessed successfully. Observed
        grants are compared to that hash; a failed job does not advance it, so the next worker
        pass retries. A failed read leaves the last hash. The first successful read is a
        bootstrap and does not queue a job.
        """
        owner = self.config.get("deployment", "scheduled_owner", "").strip()
        reader = self.service.principal_reader
        if not owner or reader is None:
            return None
        try:
            access = reader(owner)
        except Exception:
            return None
        if not getattr(access, "readable", False):
            return None
        digest = access.grants_fingerprint()
        doc = self.store.get(C.SYNC_STATE, SCHEDULER_GRANTS_KEY)
        if doc is None:
            self.store.upsert(C.SYNC_STATE, {"_key": SCHEDULER_GRANTS_KEY, "hash": digest,
                                             "updated_at": self._stamp(), "reassessing": False})
            return None
        if doc.get("hash") == digest:
            if doc.get("reassessing"):
                self.store.upsert(C.SYNC_STATE, {"_key": SCHEDULER_GRANTS_KEY, "hash": digest,
                                                 "updated_at": self._stamp(), "reassessing": False})
            return None
        if self.service.next_queued() or self.service.jobs(JOB_RUNNING, 1):
            return None
        job = new_job("system", source="scheduler_roles")
        self.service.enqueue(job)
        self.store.upsert(C.SYNC_STATE, {"_key": SCHEDULER_GRANTS_KEY, "hash": doc.get("hash"),
                                         "updated_at": self._stamp(), "reassessing": True})
        self.service.audit.record("system", "readiness.scheduler_roles_changed", "scheduler", owner,
                                  details={"hash": digest})
        return job

    def maybe_schedule(self) -> Optional[Dict[str, Any]]:
        """Queue a re-assessment when discovery or content is newer than the last assessment."""
        if not self.config.get_bool("readiness", "auto_assess", True):
            return None
        disc = self.store.get(C.SYNC_STATE, "discovery::local") or {}
        if not disc.get("last_completed_at"):
            return None
        provider = self.store.get(C.SYNC_STATE, "provider::fenre") or {}
        content_at = provider.get("last_success_at") or ""
        state = self.service.state()
        if state.get("last_attempt_status") == JOB_FAILED and state.get("last_attempt_at", "") >= max(
                disc.get("last_completed_at", ""), content_at):
            return None
        if (state.get("discovery_at") == disc.get("last_completed_at") and state.get("content_at", "") >= content_at
                and state.get("engine_version") == ENGINE_VERSION):
            return None
        if self.service.next_queued() or self.service.jobs(JOB_RUNNING, 1):
            return None
        job = new_job("system", source="auto")
        self.service.enqueue(job)
        return job

    def run_once(self) -> Dict[str, Any]:
        if self.is_leader() is False:
            return {"action": "skipped", "reason": "not_shc_captain"}
        expired = self.expire_stale()
        self.maybe_reschedule_on_principal_change()
        self.maybe_schedule()
        job = self.service.next_queued()
        if job is None:
            return {"action": "idle", "expired": expired}
        problem = job_problem(job)
        if problem:
            self.service.save_job(reject(job, problem))
            self.service.audit.record("system", "readiness.rejected", "readiness_job", str(job.get("job_id", "")),
                                      outcome="failed", details={"problem": problem})
            return {"action": "rejected", "job_id": job.get("job_id"), "problem": problem}
        result = self.service.run(job)
        if result.get("status") == JOB_SUCCEEDED:
            grants = self.store.get(C.SYNC_STATE, SCHEDULER_GRANTS_KEY)
            if grants and grants.get("reassessing"):
                grants = dict(grants)
                grants["reassessing"] = False
                digest = self._current_grants_hash()
                if digest:
                    grants["hash"] = digest
                self.store.upsert(C.SYNC_STATE, grants)
        return {"action": "ran", "job_id": result["job_id"], "status": result["status"],
                "totals": result.get("totals")}
