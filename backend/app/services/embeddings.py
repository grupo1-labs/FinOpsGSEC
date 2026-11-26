"""Sentence embeddings for the semantic cache.

A local multilingual model (fastembed: ONNX on the CPU, no GPU and no API calls) turns the latest
user prompt into a 384-dimension vector, so a reworded question, or the same question in another
language, lands next to the original in pgvector.

The model is downloaded once (about 220 MB) into `semantic_cache_model_dir` and loaded at startup.
If it cannot be loaded (first run without network, a broken download), the semantic cache turns
itself off and the proxy keeps working without it.
"""
from __future__ import annotations

import logging
import math
import threading
from pathlib import Path
from typing import Any

from ..config import settings

logger = logging.getLogger(__name__)

DIMENSIONS = 384

_lock = threading.Lock()
_model: Any = None
_failed = False


def _load() -> Any:
    global _model, _failed

    if _model is not None or _failed:
        return _model
    with _lock:
        if _model is None and not _failed:
            try:
                from fastembed import TextEmbedding

                _model = TextEmbedding(
                    model_name=settings.semantic_cache_embedding_model,
                    cache_dir=str(Path(settings.semantic_cache_model_dir).expanduser()),
                )
            except Exception:
                logger.warning(
                    "Semantic cache disabled: could not load the embedding model %s",
                    settings.semantic_cache_embedding_model,
                    exc_info=True,
                )
                _failed = True
    return _model


def ready() -> bool:
    """Load the model if needed and say whether it is usable."""
    return _load() is not None


def embed(text: str) -> list[float]:
    """The unit-length embedding of `text`."""
    model = _load()
    if model is None:
        raise RuntimeError("the embedding model is not available")
    vector = [float(value) for value in next(iter(model.embed([text])))]
    norm = math.sqrt(sum(value * value for value in vector))
    return [value / norm for value in vector] if norm else vector
