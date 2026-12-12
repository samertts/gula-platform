import hashlib
import logging
import time
from typing import Any

from app.core.privacy import PIIMasker
from app.health_core.audit_anchor.chain import redact as redact_audit_payload

logger = logging.getLogger("gula.legacy_bridge")

# Legacy streams are opaque clinical payloads. Never let their decoded content
# (or a parsed field derived from it) reach a log sink. The canonical redaction
# helper is key-based, so these names are declared explicitly here.
_STREAM_SENSITIVE_KEYS = (
    "stream",
    "decoded_data",
    "raw",
    "parameter",
    "value",
    "patient",
    "patient_name",
    "national_id",
    "health_number",
)


class SerialDeviceBridge:
    """
    Bridge for legacy devices using RS-232, Serial, or older USB protocols.
    Translates raw stream data into GULA-standard JSON.
    """

    def __init__(self, device_name: str, baud_rate: int = 9600):
        self.device_name = device_name
        self.baud_rate = baud_rate

    def translate_raw_stream(self, raw_buffer: bytes) -> dict[str, Any]:
        """
        Parses raw byte streams from legacy analyzers.
        Many older devices use simple ASCII-delimited formats.
        """
        try:
            decoded_data = raw_buffer.decode("ascii", errors="ignore").strip()
            # Log only non-content metadata. Exception text is never logged
            # because parser errors can echo the original analyzer payload.
            safe_event = redact_audit_payload(
                {
                    "event": "legacy_stream_received",
                    "device": PIIMasker.mask_string(self.device_name),
                    "stream": decoded_data,
                    "byte_length": len(raw_buffer),
                    "digest": hashlib.sha256(raw_buffer).hexdigest()[:16],
                    "format": "ascii_delimited" if "|" in decoded_data else "unparsed",
                },
                extra_sensitive_keys=_STREAM_SENSITIVE_KEYS,
            )
            logger.info("[LEGACY-BRIDGE] %s", safe_event)

            # Example parsing for a simple 'Result|Value' format
            if "|" in decoded_data:
                parts = decoded_data.split("|")
                return {
                    "device": self.device_name,
                    "parameter": parts[0],
                    "value": parts[1],
                    "timestamp": time.time(),
                    "status": "raw_ingested",
                }
            return {"device": self.device_name, "raw": decoded_data}
        except Exception as exc:
            logger.error(
                "[LEGACY-BRIDGE] translation failed error_type=%s",
                type(exc).__name__,
            )
            return {}


class AnalogToDigitalConverter:
    """
    Placeholder for analog signal processing (e.g., from older sensors).
    Converts voltage/signal patterns into clinical values.
    """

    def process_signal(self, voltage: float, scale_factor: float) -> float:
        return voltage * scale_factor
