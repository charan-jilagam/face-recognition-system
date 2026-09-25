"""Shared ONNX Runtime session loading for the detector and embedder.

Neither model is auto-downloaded (per project policy: no invented/blind
download URLs baked into the app). Both are expected to already exist on
disk at the paths configured in app/config.py; see README.md "First model
initialization" for exactly how to obtain them.
"""

from __future__ import annotations

import logging
from pathlib import Path

logger = logging.getLogger(__name__)


class ModelInitializationError(RuntimeError):
    """Raised when an ONNX model file is missing or fails to load."""


def load_onnx_session(model_path: Path, providers: list[str], friendly_name: str):
    """Create an onnxruntime.InferenceSession for a local .onnx file.

    Args:
        model_path: Path to the .onnx file on disk.
        providers: ONNX Runtime execution providers, e.g. ["CPUExecutionProvider"].
        friendly_name: Human-readable model name used in error messages.

    Raises:
        ModelInitializationError: If the file is missing, or onnxruntime
            fails to load/parse it.
    """
    if not model_path.exists():
        raise ModelInitializationError(
            f"{friendly_name} model file not found at: {model_path}\n"
            "This project does not auto-download models. Download the official "
            "InsightFace 'buffalo_l' pack from:\n"
            "  https://github.com/deepinsight/insightface/releases/download/v0.7/buffalo_l.zip\n"
            "extract it, and copy the required .onnx file to the path above. "
            "See README.md 'First model initialization' for exact steps."
        )

    try:
        import onnxruntime as ort

        session = ort.InferenceSession(str(model_path), providers=providers)
        logger.info(
            "Loaded %s from %s (providers=%s)", friendly_name, model_path, session.get_providers()
        )
        return session
    except Exception as exc:  # noqa: BLE001
        raise ModelInitializationError(
            f"Failed to load {friendly_name} from {model_path}: {exc}"
        ) from exc
