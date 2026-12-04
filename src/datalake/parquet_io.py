"""
src/datalake/parquet_io.py — Partitioned Apache Parquet catalog & snapshot persistence
with transparent JSON fallback when pyarrow is not installed.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Dict, List

import pandas as pd

logger = logging.getLogger(__name__)


def _has_parquet_engine() -> bool:
    try:
        import pyarrow  # noqa: F401
        return True
    except ImportError:
        try:
            import fastparquet  # noqa: F401
            return True
        except ImportError:
            return False


def write_catalog_parquet(entities: List[Dict[str, Any]], output_path: Path) -> Path:
    """Writes catalog metadata to Parquet (or JSON fallback if pyarrow is absent)."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    flat_rows: List[Dict[str, Any]] = []
    for item in entities:
        row = {
            "entity_id": item.get("entity_id"),
            "name": item.get("name"),
            "entity_type": item.get("entity_type"),
            "model_archetype": item.get("model_archetype"),
            "is_public": bool(item.get("is_public", True)),
            "ticker": item.get("ticker"),
            "exchange": item.get("exchange"),
            "cik": item.get("cik"),
            "country": item.get("country"),
            "region": item.get("region"),
            "currency": item.get("currency"),
            "accounting_standard": item.get("accounting_standard"),
            "gics_sector": item.get("gics_sector"),
            "sub_industry": item.get("sub_industry"),
            "market_cap_usd": item.get("market_cap_usd"),
            "annual_revenue_usd": item.get("annual_revenue_usd"),
            "fortune_rank": item.get("fortune_rank"),
            "global500_rank": item.get("global500_rank"),
            "universe_tags": ",".join(item.get("universe_tags") or []),
            "data_source": item.get("data_source"),
        }
        flat_rows.append(row)

    if _has_parquet_engine():
        df = pd.DataFrame(flat_rows)
        df.to_parquet(output_path, index=False)
        return output_path

    fallback = output_path.with_suffix(".json")
    fallback.write_text(json.dumps(flat_rows, indent=2), encoding="utf-8")
    return fallback


def write_snapshot_parquet(
    entity_id: str,
    model_archetype: str,
    region: str,
    payload: Dict[str, Any],
    base_dir: Path,
) -> Path:
    """Writes an entity's hydrated financial snapshot to partitioned Parquet or JSON."""
    safe_id = "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in entity_id)
    part_dir = base_dir / f"archetype={model_archetype}" / f"region={region}"
    part_dir.mkdir(parents=True, exist_ok=True)
    target = part_dir / f"{safe_id}.parquet"

    if _has_parquet_engine():
        row = {"entity_id": entity_id, "payload_json": json.dumps(payload)}
        pd.DataFrame([row]).to_parquet(target, index=False)
        return target

    json_target = part_dir / f"{safe_id}.json"
    json_target.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return json_target
