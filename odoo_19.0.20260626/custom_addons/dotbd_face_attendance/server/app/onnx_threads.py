"""Makes the resolved CPU thread count actually apply to onnxruntime sessions.

Why this exists: onnxruntime's per-session thread count (`SessionOptions.intra_op_num_threads`
/ `inter_op_num_threads`) can only be set by passing a `sess_options` object at
`InferenceSession` creation time — there's no supported global env var for it on the standard
CPU execution provider (confirmed empirically: `SessionOptions().intra_op_num_threads` is `0`
= "onnxruntime decides" by default, and `OMP_NUM_THREADS` only affects OpenMP-built backends,
which the PyPI CPU wheel is not).

insightface's `FaceAnalysis` → `model_zoo.get_model()` chain (verified by reading
`insightface/model_zoo/model_zoo.py`) only forwards `providers` and `provider_options` to the
`InferenceSession` it builds — `sess_options` passed into `FaceAnalysis(...)` is silently
dropped before it gets anywhere near onnxruntime. So the only way to actually control thread
count for the face model is to patch session creation itself, once, before any model loads.

This patches `onnxruntime.InferenceSession.__init__` globally for the process — safe here
because this process's only job is running these ONNX models (recognition + YOLO object
detector), so one consistent thread policy for all of them is exactly what's wanted anyway.
"""
from __future__ import annotations

import logging

log = logging.getLogger("onnx_threads")

_patched = False


def configure_onnx_threads(intra_threads: int, inter_threads: int = 1) -> None:
    global _patched
    if _patched:
        return
    try:
        import onnxruntime as ort
    except ImportError:
        return  # recognition deps not installed — nothing to patch

    if intra_threads <= 0:
        log.info("onnx threads: onnxruntime default (not overridden)")
        _patched = True
        return

    orig_init = ort.InferenceSession.__init__

    def patched_init(self, path_or_bytes, sess_options=None, providers=None,
                     provider_options=None, **kwargs):
        if sess_options is None:
            sess_options = ort.SessionOptions()
            sess_options.intra_op_num_threads = intra_threads
            sess_options.inter_op_num_threads = inter_threads
        orig_init(self, path_or_bytes, sess_options=sess_options, providers=providers,
                  provider_options=provider_options, **kwargs)

    ort.InferenceSession.__init__ = patched_init
    _patched = True
    log.info("onnx threads: intra=%d inter=%d (applied to every onnxruntime session this "
            "process creates)", intra_threads, inter_threads)
