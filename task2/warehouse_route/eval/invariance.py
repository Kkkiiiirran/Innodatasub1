"""Label-free metamorphic invariance evaluator for WarehouseRoute CAD floor-plan images."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Callable

from PIL import Image, ImageOps

from eval.scoring import extract_final_answer, normalize_answer


def apply_truth_preserving_transforms(img_path: str | Path, out_dir: str | Path) -> dict[str, Path]:
    out_p = Path(out_dir)
    out_p.mkdir(parents=True, exist_ok=True)
    src = Image.open(img_path).convert("RGB")
    stem = Path(img_path).stem

    p_orig = out_p / f"{stem}_orig.png"
    src.save(p_orig, format="PNG")

    p_border = out_p / f"{stem}_pad48.png"
    ImageOps.expand(src, border=48, fill=(255, 255, 255)).save(p_border, format="PNG")

    p_jpeg = out_p / f"{stem}_jpeg75.png"
    jbuf = io.BytesIO()
    src.save(jbuf, format="JPEG", quality=75)
    jbuf.seek(0)
    Image.open(jbuf).convert("RGB").save(p_jpeg, format="PNG")

    p_rot90 = out_p / f"{stem}_rot90.png"
    src.rotate(-90, expand=True).save(p_rot90, format="PNG")

    return {"orig": p_orig, "pad48": p_border, "jpeg75": p_jpeg, "rot90": p_rot90}


def check_label_free_invariance(
    img_path: str | Path,
    question: str,
    answer_type: str,
    infer_fn: Callable[[str, Path], str],
    work_dir: str | Path,
) -> dict[str, object]:
    variants = apply_truth_preserving_transforms(img_path, work_dir)
    preds: dict[str, str | None] = {}
    for name, vpath in variants.items():
        raw = infer_fn(question, vpath)
        cand, _ = extract_final_answer(raw)
        preds[name] = normalize_answer(cand, answer_type)

    unique_vals = set(preds.values())
    consistent = (len(unique_vals) == 1) and (None not in unique_vals)
    return {"image": str(img_path), "predictions": preds, "invariant": consistent, "provably_erroneous": not consistent}
