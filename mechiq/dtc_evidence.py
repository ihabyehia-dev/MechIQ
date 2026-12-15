"""Adapt validated scan-code lists into provenance-preserving observations."""
from datetime import datetime, timezone
import re

from mechiq.dtc_batch import DTCBatch
from mechiq.evidence import EvidenceSource, EvidenceValidity, Observation
from mechiq.evidence_collection import EvidenceCollection

_PREFIX = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,75}", re.ASCII)


def scan_codes_as_evidence(batch: DTCBatch, *, scan_id: str,
                           observed_at: datetime | None = None) -> EvidenceCollection:
    """Use only for caller-attributed scan imports, not inferred fault meanings."""
    if not isinstance(batch, DTCBatch):
        raise TypeError("Expected a validated DTCBatch")
    if type(scan_id) is not str:
        raise TypeError("scan_id must be text")
    if _PREFIX.fullmatch(scan_id) is None:
        raise ValueError("Invalid scan identifier")
    if observed_at is not None:
        if not isinstance(observed_at, datetime):
            raise TypeError("observed_at must be a datetime")
        if observed_at.utcoffset() is None:
            raise ValueError("observed_at must be timezone-aware")
        # Validate UTC conversion even when the batch is empty.
        try:
            observed_at = observed_at.astimezone(timezone.utc)
        except OverflowError as error:
            raise ValueError("observed_at is outside the representable UTC range") from error
    return EvidenceCollection(tuple(
        Observation(f"{scan_id}:{index}", "obd.dtc", EvidenceSource.SCAN_IMPORT,
                    EvidenceValidity.OBSERVED, code.code, observed_at=observed_at)
        for index, code in enumerate(batch.codes)
    ))
