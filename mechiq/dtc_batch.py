"""Read-only, bounded intake of ordered diagnostic-code lists."""
from dataclasses import dataclass

from mechiq.dtc import DiagnosticCode, parse_dtc


MAX_CODES_PER_BATCH = 256


class DTCBatchError(ValueError):
    """A batch cannot be accepted; index identifies an invalid item if known."""

    def __init__(self, message: str, *, index: int | None = None) -> None:
        super().__init__(message)
        self.index = index


@dataclass(frozen=True, slots=True)
class DTCBatch:
    """Parsed code observations in supplied order, including repeated codes.

    An empty batch means no codes were supplied, not that the vehicle is
    fault-free. Repeated strings are retained because they may come from
    different reporting contexts; this type does not establish provenance.
    """

    codes: tuple[DiagnosticCode, ...]

    def __post_init__(self) -> None:
        if type(self.codes) is not tuple:
            raise TypeError("codes must be an immutable tuple")
        if len(self.codes) > MAX_CODES_PER_BATCH:
            raise DTCBatchError("Too many codes in one batch")
        if any(not isinstance(code, DiagnosticCode) for code in self.codes):
            raise TypeError("codes must contain DiagnosticCode instances")


def parse_dtc_batch(values: list[str] | tuple[str, ...]) -> DTCBatch:
    """Parse a built-in list or tuple atomically; never drop malformed items."""
    if type(values) not in (list, tuple):
        raise TypeError("DTC batch must be a list or tuple of code strings")
    if len(values) > MAX_CODES_PER_BATCH:
        raise DTCBatchError("Too many codes in one batch")
    # Snapshot mutable input before validation; bound the copy even if the
    # caller adds items between the initial length check and the slice.
    snapshot = values[:MAX_CODES_PER_BATCH + 1] if type(values) is list else values
    if len(snapshot) > MAX_CODES_PER_BATCH:
        raise DTCBatchError("Too many codes in one batch")
    parsed: list[DiagnosticCode] = []
    for index, raw in enumerate(snapshot):
        try:
            parsed.append(parse_dtc(raw))
        except (ValueError, TypeError) as error:
            raise DTCBatchError(
                f"Invalid diagnostic code at index {index}", index=index
            ) from error
    return DTCBatch(tuple(parsed))
