"""Phase 3 runtime test: real face detection + embedding + gallery matching.

Needs the buffalo_l model downloaded (server/models/). Uses InsightFace's bundled sample
image so no external image or live person is required.

Run: python -m tests.test_inference   (from server/, in the 3.12 venv)
"""
import numpy as np

from app.recognition.backend import InsightFaceBackend, cosine
from app.recognition.gallery import Gallery

_fail = 0


def check(label, ok, detail=""):
    global _fail
    print(f"[{'PASS' if ok else 'FAIL'}] {label} {detail}")
    if not ok:
        _fail += 1


def main():
    from insightface.data import get_image
    img = get_image("t1")            # bundled group photo with several faces

    backend = InsightFaceBackend(model_root="./models")
    faces = backend.detect(img)
    check("detects faces in sample", len(faces) >= 1, f"(found {len(faces)})")
    if not faces:
        return
    f0 = faces[0]
    check("embedding is 512-d", f0.embedding.shape == (512,), f"(shape {f0.embedding.shape})")
    check("embedding L2-normalized", abs(np.linalg.norm(f0.embedding) - 1.0) < 1e-3)

    # self-match must be ~1.0; a different face must score lower
    check("self cosine ~1.0", cosine(f0.embedding, f0.embedding) > 0.99)
    if len(faces) >= 2:
        diff = cosine(f0.embedding, faces[1].embedding)
        check("different face scores lower than self", diff < 0.9, f"(diff score {diff:.2f})")

    # Gallery: enroll face0, confirm it matches face0 and is not fooled by a different face
    gallery = Gallery(backend, known_threshold=0.35)
    gallery._ids = [101]
    gallery._names = {101: "Enrolled Person"}
    gallery._matrix = f0.embedding.reshape(1, -1).astype(np.float32)
    mid, score = gallery.match(f0.embedding)
    check("gallery matches enrolled face", mid == 101, f"(id={mid}, score={score:.2f})")
    if len(faces) >= 2:
        mid2, score2 = gallery.match(faces[1].embedding)
        check("gallery rejects different face", mid2 != 101 or score2 < 0.35,
              f"(id={mid2}, score={score2:.2f})")


if __name__ == "__main__":
    main()
    print("\nRESULT:", "ALL PASS" if _fail == 0 else f"{_fail} FAILURES")
    raise SystemExit(1 if _fail else 0)
