"""Kaggle GPU evaluation script for 3 open-weight VLM families + max_pixels resolution sweep (WarehouseRoute)."""

from __future__ import annotations

import argparse
import json
import traceback
from pathlib import Path
from typing import Any

from PIL import Image

OPEN_MODEL_SPECS: list[dict[str, Any]] = [
    {"name": "Qwen/Qwen3-VL-4B-Instruct", "family": "qwen3_vl", "quant": "4bit", "fallback": "Qwen/Qwen2.5-VL-3B-Instruct"},
    {"name": "OpenGVLab/InternVL3_5-4B-HF", "family": "internvl3_5", "quant": "4bit", "fallback": None},
    {"name": "google/gemma-4-E4B-it", "family": "gemma4", "quant": "4bit", "fallback": "Qwen/Qwen2.5-VL-3B-Instruct"},
]


def _load_completed_keys(responses_jsonl: Path) -> set[tuple[str, str, str]]:
    if not responses_jsonl.exists():
        return set()
    done: set[tuple[str, str, str]] = set()
    for line in responses_jsonl.read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            if r.get("status") == "ok":
                done.add((r["model"], r["task_id"], r.get("condition", "C1")))
    return done


def _build_prompt(task: dict[str, Any], condition: str) -> str:
    if condition == "C0":
        return "NOTE: No floor plan image is attached (text-only blind baseline).\n" + task["question"]
    if condition == "C3":
        return f"{task['c3_state']}\n\nUsing strictly the structured warehouse layout above, answer:\n" + task["question"]
    return task["question"]


def _load_model_and_processor(model_id: str, quant: str = "4bit") -> tuple[Any, Any]:
    import torch
    from transformers import AutoModelForImageTextToText, AutoProcessor

    kwargs: dict[str, Any] = {"device_map": "auto", "torch_dtype": torch.float16, "trust_remote_code": False}
    if quant == "4bit":
        try:
            from transformers import BitsAndBytesConfig
            kwargs["quantization_config"] = BitsAndBytesConfig(
                load_in_4bit=True, bnb_4bit_compute_dtype=torch.float16, bnb_4bit_quant_type="nf4"
            )
        except Exception:
            pass
    processor = AutoProcessor.from_pretrained(model_id, trust_remote_code=False)
    model = AutoModelForImageTextToText.from_pretrained(model_id, **kwargs)
    model.eval()
    return model, processor


def _infer_one(model: Any, processor: Any, prompt_text: str, image_path: Path | None, max_new_tokens: int = 768, max_pixels: int | None = None) -> tuple[str, str]:
    import torch

    content: list[dict[str, Any]] = []
    pil_img = None
    if image_path is not None:
        pil_img = Image.open(image_path).convert("RGB")
        img_item: dict[str, Any] = {"type": "image", "image": pil_img}
        if max_pixels is not None:
            img_item["min_pixels"] = 256 * 28 * 28
            img_item["max_pixels"] = max_pixels
        content.append(img_item)
    content.append({"type": "text", "text": prompt_text})

    text_in = processor.apply_chat_template([{"role": "user", "content": content}], tokenize=False, add_generation_prompt=True)
    inputs = (
        processor(text=[text_in], images=[pil_img], padding=True, return_tensors="pt").to(model.device)
        if pil_img is not None
        else processor(text=[text_in], padding=True, return_tensors="pt").to(model.device)
    )
    with torch.inference_mode():
        gen_ids = model.generate(**inputs, max_new_tokens=max_new_tokens, do_sample=False, temperature=None, top_p=None)
    out_ids = gen_ids[:, inputs["input_ids"].shape[1] :]
    decoded = processor.batch_decode(out_ids, skip_special_tokens=True)[0].strip()
    return decoded, ("length" if out_ids.shape[1] >= max_new_tokens else "stop")


def run_open_models(tasks_jsonl: Path, bundle_root: Path, out_dir: Path, models: list[str] | None = None, conditions: tuple[str, ...] = ("C0", "C1", "C3"), run_res_sweep: bool = True, limit: int | None = None) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    resp_jsonl = out_dir / "responses.jsonl"
    tasks = [json.loads(l) for l in tasks_jsonl.read_text(encoding="utf-8").splitlines() if l.strip()]
    if limit is not None:
        tasks = tasks[:limit]
    done = _load_completed_keys(resp_jsonl)
    specs = OPEN_MODEL_SPECS if not models else [{"name": m, "quant": "4bit", "fallback": None} for m in models]

    for spec in specs:
        mid = spec["name"]
        try:
            model, processor = _load_model_and_processor(mid, quant=spec.get("quant", "4bit"))
            active = mid
        except Exception as exc:
            fb = spec.get("fallback")
            if not fb:
                continue
            print(f"[WARN] {mid} load failed ({exc}), falling back to {fb}")
            model, processor = _load_model_and_processor(fb, quant="float16")
            active = fb

        run_conds = list(conditions)
        if run_res_sweep and "qwen" in active.lower():
            run_conds.extend(["C1_lowres", "C1_highres"])

        with open(resp_jsonl, "a", encoding="utf-8") as fout:
            for cond in run_conds:
                subset = tasks if cond == "C1" else [t for t in tasks if t["variant"] in ("base", "twin")]
                for t in subset:
                    tid = t["task_id"]
                    if (active, tid, cond) in done:
                        continue
                    img_p = (bundle_root / t["image"]) if cond.startswith("C1") else None
                    max_px = (512 * 28 * 28) if cond == "C1_lowres" else ((1600 * 28 * 28) if cond == "C1_highres" else None)
                    try:
                        raw, fin = _infer_one(model, processor, _build_prompt(t, cond), img_p, max_pixels=max_px)
                        rec = {"model": active, "task_id": tid, "condition": cond, "status": "ok", "response": raw, "finish_reason": fin, "error": ""}
                    except Exception as exc:
                        rec = {"model": active, "task_id": tid, "condition": cond, "status": "error", "response": "", "finish_reason": "error", "error": f"{type(exc).__name__}: {exc}"}
                        traceback.print_exc()
                    fout.write(json.dumps(rec, ensure_ascii=True) + "\n")
                    fout.flush()
                    done.add((active, tid, cond))
        del model, processor
    try:
        from eval.report import generate_reports
        generate_reports(tasks_jsonl, resp_jsonl, out_dir)
    except Exception:
        pass


def main() -> None:
    parser = argparse.ArgumentParser(description="Run open-weight VLM families on Kaggle T4 (WarehouseRoute).")
    parser.add_argument("--tasks", required=True)
    parser.add_argument("--bundle-root", default=".")
    parser.add_argument("--out", default="results/final")
    parser.add_argument("--models", nargs="*", default=None)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--no-res-sweep", action="store_true")
    args = parser.parse_args()
    run_open_models(Path(args.tasks), Path(args.bundle_root), Path(args.out), models=args.models, run_res_sweep=not args.no_res_sweep, limit=args.limit)


if __name__ == "__main__":
    main()
