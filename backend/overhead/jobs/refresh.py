"""Daily refresh: download -> clean -> store -> recompute charts -> retrain model.

Run by GitHub Actions on a schedule (see .github/workflows/refresh.yml):

    python -m overhead.jobs.refresh                 # from CelesTrak
    python -m overhead.jobs.refresh --from-dir data/synthetic   # offline

If anything essential fails, nothing in the database changes: the site
keeps serving yesterday's data and the workflow run is marked failed.
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from datetime import UTC, datetime

from sqlalchemy import Engine

from ..catalog import (
    DEFAULT_GP_SOURCES,
    CelesTrakClient,
    CelesTrakError,
    DataSource,
    GPSource,
    LocalDirSource,
    build_stats,
    enrich_satcat,
    merge_gp_sources,
    parse_gp_csv,
    parse_satcat_csv,
)
from ..config import get_settings
from ..db import init_db, make_engine, repo
from ..ml import train_and_evaluate

log = logging.getLogger("overhead.refresh")


def run_refresh(
    engine: Engine,
    source: DataSource,
    gp_sources: tuple[GPSource, ...] = DEFAULT_GP_SOURCES,
    train: bool = True,
    min_satcat_rows: int = 1000,
    min_gp_rows: int = 500,
    now: datetime | None = None,
) -> dict:
    init_db(engine)
    run_id = repo.start_run(engine)
    t0 = time.monotonic()
    details: dict = {"gp_sources": {}, "warnings": []}
    try:
        sc = enrich_satcat(parse_satcat_csv(source.satcat_csv()))
        details["satcat_rows"] = int(len(sc))
        log.info("SATCAT: %d objects (%d on orbit)", len(sc), int(sc["ON_ORBIT"].sum()))

        frames = {}
        for gp_source in gp_sources:
            try:
                frames[gp_source.key] = parse_gp_csv(source.gp_csv(gp_source))
                details["gp_sources"][gp_source.key] = int(len(frames[gp_source.key]))
                log.info("GP %-20s %6d objects", gp_source.key, len(frames[gp_source.key]))
            except CelesTrakError as exc:
                if gp_source.required:
                    raise
                details["warnings"].append(f"{gp_source.key}: {exc}")
                log.warning("skipping %s: %s", gp_source.key, exc)
                if getattr(source, "halted", None) is not None:
                    log.warning("CelesTrak returned an error; making no further requests this run")
                    break
        gp = merge_gp_sources(frames)
        details["gp_objects"] = int(len(gp))

        # Refuse to replace good data with an obviously broken download.
        if len(sc) < min_satcat_rows or len(gp) < min_gp_rows:
            raise RuntimeError(f"too little data (satcat={len(sc)}, gp={len(gp)}); keeping previous data")

        chart_stats = build_stats(sc, gp_count=len(gp), now=now)
        repo.save_catalog(engine, sc, gp, chart_stats)
        log.info("stored catalog, elements and chart datasets")

        if train:
            result = train_and_evaluate(sc)
            version = result.trained_at.strftime("%Y%m%d-%H%M")
            model_id = repo.save_model(engine, result.model_bytes(), result.metrics, version)
            gb = result.metrics["model_comparison"]["gradient_boosting"]
            details["model"] = {"id": model_id, "version": version, "macro_f1": gb["macro_f1"]}

        details["duration_s"] = round(time.monotonic() - t0, 1)
        repo.finish_run(engine, run_id, "success", details)
        log.info("refresh finished in %.1fs", details["duration_s"])
        return details
    except Exception as exc:
        details["error"] = f"{type(exc).__name__}: {exc}"
        details["duration_s"] = round(time.monotonic() - t0, 1)
        repo.finish_run(engine, run_id, "failed", details)
        log.error("refresh failed: %s", details["error"])
        raise


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Refresh Overhead's catalog from CelesTrak")
    ap.add_argument("--from-dir", help="read CSVs from a local folder instead of CelesTrak")
    ap.add_argument("--no-train", action="store_true", help="skip retraining the classifier")
    ap.add_argument("--min-satcat", type=int, default=1000)
    ap.add_argument("--min-gp", type=int, default=500)
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    settings = get_settings()
    engine = make_engine(settings.sqlalchemy_url)
    if args.from_dir:
        source: DataSource = LocalDirSource(args.from_dir)
    else:
        source = CelesTrakClient(settings.celestrak_base_url, settings.user_agent)
    try:
        run_refresh(
            engine,
            source,
            train=not args.no_train,
            min_satcat_rows=args.min_satcat,
            min_gp_rows=args.min_gp,
            now=datetime.now(UTC),
        )
    except Exception:
        return 1
    finally:
        if isinstance(source, CelesTrakClient):
            source.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
