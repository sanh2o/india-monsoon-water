"""Stage-gate checkpoint and SHA-256 verified resume helper for TeraIndia themes."""

from __future__ import annotations

import argparse
import hashlib
import inspect
import json
import os
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable


@dataclass
class Stage:
    """Declarative pipeline stage descriptor."""

    stage_id: str
    fn: Callable[..., Any]
    description: str = ""
    inputs_note: str = ""
    outputs: list[str] = field(default_factory=list)


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def _file_digest(path: Path) -> dict[str, Any]:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return {"sha256": h.hexdigest(), "bytes": path.stat().st_size}


def _normalize_stage(item: Any) -> Stage:
    if isinstance(item, Stage):
        return item
    if isinstance(item, dict):
        sid = item.get("stage_id") or item.get("id")
        if not sid or "fn" not in item:
            raise ValueError(f"Invalid stage spec dict: {item!r}")
        return Stage(str(sid), item["fn"], str(item.get("description", "")), str(item.get("inputs_note", "")), list(item.get("outputs", [])))
    if isinstance(item, (tuple, list)) and len(item) >= 2:
        return Stage(str(item[0]), item[1], str(item[2]) if len(item) > 2 else "", str(item[3]) if len(item) > 3 else "", list(item[4]) if len(item) > 4 else [])
    raise TypeError(f"Unsupported stage entry: {item!r}")


def _verify_receipt(theme_dir: Path, receipt_path: Path) -> tuple[str, dict[str, Any] | None]:
    if not receipt_path.is_file():
        return "pending", None
    try:
        data = json.loads(receipt_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return "failed", None
    if data.get("status") != "done":
        return str(data.get("status") or "failed"), data
    outputs = data.get("outputs")
    if not isinstance(outputs, dict):
        return "stale", data
    for rel, meta in outputs.items():
        fpath = (theme_dir / rel).resolve()
        if not fpath.is_file() or not isinstance(meta, dict):
            return "stale", data
        if fpath.stat().st_size != meta.get("bytes") or _file_digest(fpath)["sha256"] != meta.get("sha256"):
            return "stale", data
    return "done", data


def _write_pipeline_status(theme_dir: Path, stages: list[Stage]) -> dict[str, Any]:
    state_dir = theme_dir / ".state"
    rows = []
    for st in stages:
        state, data = _verify_receipt(theme_dir, state_dir / f"{st.stage_id}.json")
        rows.append({
            "stage_id": st.stage_id, "description": st.description, "status": state,
            "completed_at_utc": (data or {}).get("completed_at_utc"),
            "duration_s": (data or {}).get("duration_s"),
            "outputs_count": len((data or {}).get("outputs") or {}),
            "metrics": (data or {}).get("metrics") or {},
        })
    summary = {"theme": theme_dir.name, "updated_at_utc": _utc_now(), "stages": rows}
    _atomic_write_json(state_dir / "PIPELINE_STATUS.json", summary)
    return summary


def _print_status(theme_dir: Path, stages: list[Stage]) -> int:
    state_dir = theme_dir / ".state"
    print(f"Theme: {theme_dir.name} ({theme_dir})")
    print(f"{'STAGE':<24} {'STATUS':<9} {'DUR(s)':>8} {'FILES':>6}  COMPLETED_UTC")
    print("-" * 74)
    for st in stages:
        state, data = _verify_receipt(theme_dir, state_dir / f"{st.stage_id}.json")
        dur = f"{data['duration_s']:.2f}" if data and isinstance(data.get("duration_s"), (int, float)) else "-"
        nfiles = len(data.get("outputs") or {}) if data else 0
        ts = (data or {}).get("completed_at_utc") or "-"
        print(f"{st.stage_id:<24} {state:<9} {dur:>8} {nfiles:>6}  {ts}")
    return 0


def _call_stage_fn(fn: Callable[..., Any], theme_dir: Path) -> Any:
    sig = inspect.signature(fn)
    accepts_arg = any(p.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD, inspect.Parameter.VAR_POSITIONAL) for p in sig.parameters.values())
    return fn(theme_dir) if accepts_arg else fn()


def run_pipeline(theme_dir: str | Path, stages: Iterable[Any], argv: list[str] | None = None) -> int:
    """Execute or resume a staged pipeline with atomic receipts and SHA-256 skip checks."""
    tdir = Path(theme_dir).resolve()
    norm_stages = [_normalize_stage(s) for s in stages]
    parser = argparse.ArgumentParser(description=f"Pipeline runner for {tdir.name}")
    parser.add_argument("--resume", action="store_true", help="Resume from verified checkpoints (default)")
    parser.add_argument("--status", action="store_true", help="Print stage status table and exit")
    parser.add_argument("--from", dest="from_stage", default=None, help="Force re-run from stage_id onward")
    parser.add_argument("--force", action="store_true", help="Force re-run all stages")
    args = parser.parse_args(argv)
    if args.status:
        return _print_status(tdir, norm_stages)
    from_idx = None
    if args.from_stage is not None:
        ids = [s.stage_id for s in norm_stages]
        if args.from_stage not in ids:
            raise SystemExit(f"Unknown stage_id for --from: {args.from_stage} (valid: {', '.join(ids)})")
        from_idx = ids.index(args.from_stage)
    state_dir = tdir / ".state"
    state_dir.mkdir(parents=True, exist_ok=True)
    for idx, st in enumerate(norm_stages):
        receipt_path = state_dir / f"{st.stage_id}.json"
        if not (args.force or (from_idx is not None and idx >= from_idx)):
            state, _ = _verify_receipt(tdir, receipt_path)
            if state == "done":
                print(f"[SKIP ✓] {st.stage_id}")
                continue
        print(f"[RUN  →] {st.stage_id}" + (f" — {st.description}" if st.description else ""))
        t0 = time.monotonic()
        try:
            res = _call_stage_fn(st.fn, tdir)
            if isinstance(res, dict) and isinstance(res.get("outputs"), (list, tuple)):
                out_paths = list(res["outputs"])
                metrics = dict(res.get("metrics") or {k: v for k, v in res.items() if k not in ("outputs", "inputs_note")})
                inputs_note = str(res.get("inputs_note", st.inputs_note))
            else:
                out_paths = list(st.outputs)
                metrics = dict(res) if isinstance(res, dict) else {}
                inputs_note = st.inputs_note
            outputs_meta: dict[str, dict[str, Any]] = {}
            for raw_p in out_paths:
                p = Path(raw_p)
                fpath = p.resolve() if p.is_absolute() else (tdir / p).resolve()
                if not fpath.is_file():
                    raise FileNotFoundError(f"Expected output missing: {raw_p}")
                outputs_meta[Path(os.path.relpath(fpath, tdir)).as_posix()] = _file_digest(fpath)
            receipt = {"stage_id": st.stage_id, "status": "done", "completed_at_utc": _utc_now(), "duration_s": round(time.monotonic() - t0, 3), "inputs_note": inputs_note, "outputs": outputs_meta, "metrics": metrics}
            _atomic_write_json(receipt_path, receipt)
            _write_pipeline_status(tdir, norm_stages)
            print(f"[DONE ✓] {st.stage_id} ({receipt['duration_s']}s, {len(outputs_meta)} outputs)")
        except Exception as exc:
            _atomic_write_json(receipt_path, {"stage_id": st.stage_id, "status": "failed", "completed_at_utc": _utc_now(), "duration_s": round(time.monotonic() - t0, 3), "inputs_note": st.inputs_note, "outputs": {}, "metrics": {"error": f"{type(exc).__name__}: {exc}"}})
            _write_pipeline_status(tdir, norm_stages)
            print(f"[FAIL ✗] {st.stage_id}: {type(exc).__name__}: {exc}")
            raise SystemExit(1) from exc
    _write_pipeline_status(tdir, norm_stages)
    return 0
