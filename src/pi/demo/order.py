"""Generate one fixed test order through the normal pending-operation flow."""

import tempfile
import wave
from pathlib import Path

from pi.audio.artifact import AudioArtifact
from pi.audio.errors import AudioCaptureError
from pi.operation_contract import CatalogProduct
from pi.pending_operation.flow import PendingOperationFlow
from pi.push_to_talk.result import (
    CAPTURED_AUDIO_FORMAT,
    AudioCaptureResult,
    TerminationReason,
)
from shared.communication import TransportEnvelope
from shared.operation_contract import CONTRACT_VERSION

RECOGNIZED_TEST_ORDER = "Agregá 2 Coca-Cola Zero de 2 litros"


class DemoInterpretationClient:
    """Return a fixed interpretation payload for the no-microphone demo."""

    def __init__(self, product: CatalogProduct) -> None:
        self._product = product

    def interpret_audio(self, wav_path: Path) -> TransportEnvelope:
        del wav_path
        product = self._product
        return TransportEnvelope.success(
            {
                "status": "success",
                "payload": {
                    "contract_version": CONTRACT_VERSION,
                    "operations": [
                        {
                            "operation": "add_stock",
                            "product": {
                                "name": product.name,
                                "brand": product.brand,
                                "variant": product.variant,
                                "presentation": product.presentation,
                            },
                            "quantity": 2,
                            "unit": product.units[0],
                        }
                    ],
                    "recognized_text": RECOGNIZED_TEST_ORDER,
                },
            }
        )


class DemoOrderGenerator:
    """Feed a generated silent WAV and fixed response into PendingOperationFlow."""

    def __init__(self, flow: PendingOperationFlow) -> None:
        self._flow = flow

    def generate_order(self) -> bool:
        """Create a pending test order, or return false if the flow is occupied."""
        if not self._flow.try_begin_recording():
            return False

        artifact: AudioArtifact | None = None
        try:
            artifact = _silent_test_artifact()
            capture = AudioCaptureResult(
                artifact=artifact,
                duration=0.1,
                format=CAPTURED_AUDIO_FORMAT,
                termination_reason=TerminationReason.RELEASED,
            )
            self._flow.on_capture_completed(capture)
            self._flow.wait_until_settled()
        except Exception:
            if artifact is not None:
                artifact.cleanup()
            self._flow.on_capture_error(AudioCaptureError("demo order failed"))
            raise

        return self._flow.get_status().pending_operation is not None


def _silent_test_artifact() -> AudioArtifact:
    """Create a short valid WAV; the demo interpretation client ignores audio."""
    handle = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
    path = Path(handle.name)
    handle.close()
    try:
        with wave.open(str(path), "wb") as wav_file:
            wav_file.setnchannels(CAPTURED_AUDIO_FORMAT.channels)
            wav_file.setsampwidth(CAPTURED_AUDIO_FORMAT.sample_width_bytes)
            wav_file.setframerate(CAPTURED_AUDIO_FORMAT.sample_rate_hz)
            wav_file.writeframes(b"\x00\x00" * 1600)
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    return AudioArtifact("demo-test-order", path)
