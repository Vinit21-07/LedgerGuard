import hashlib
import json
from datetime import datetime, timezone

GENESIS_HASH = "0" * 64


def _canonical_ts(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    return dt.isoformat()


def compute_audit_entry_hash(
    workspace_id: str,
    event_type: str,
    subject: str,
    summary: str,
    created_at: datetime,
    prev_hash: str,
) -> str:
    """Compute SHA-256 hash linking an audit event's metadata to the previous entry hash."""
    payload = {
        "workspace_id": workspace_id,
        "event_type": event_type,
        "subject": subject,
        "summary": summary,
        "created_at": _canonical_ts(created_at),
        "prev_hash": prev_hash,
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def verify_audit_chain(events: list) -> dict:
    """Verify the tamper-evident hash chain for a list of AuditEvent rows ordered by id ASC.

    Note: This is a sequential SHA-256 hash chain, NOT a blockchain.
    """
    expected_prev = GENESIS_HASH
    for idx, evt in enumerate(events):
        if evt.prev_hash != expected_prev:
            return {
                "valid": False,
                "total_checked": idx + 1,
                "broken_event_id": evt.id,
                "reason": (
                    f"Chain break at event #{evt.id}: prev_hash mismatch "
                    f"(expected {expected_prev[:12]}…, found {(evt.prev_hash or '')[:12]}…)."
                ),
            }
        recomputed = compute_audit_entry_hash(
            workspace_id=evt.workspace_id,
            event_type=evt.event_type,
            subject=evt.subject,
            summary=evt.summary,
            created_at=evt.created_at,
            prev_hash=evt.prev_hash,
        )
        if evt.entry_hash != recomputed:
            return {
                "valid": False,
                "total_checked": idx + 1,
                "broken_event_id": evt.id,
                "reason": (
                    f"Content tampering detected at event #{evt.id}: entry_hash mismatch "
                    f"(expected {recomputed[:12]}…, stored {(evt.entry_hash or '')[:12]}…)."
                ),
            }
        expected_prev = evt.entry_hash

    return {
        "valid": True,
        "total_checked": len(events),
        "broken_event_id": None,
        "reason": None,
    }
