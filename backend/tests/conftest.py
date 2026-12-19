import os
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from overhead.config import normalize_db_url  # noqa: E402

TEST_DB_URL = normalize_db_url(
    os.environ.get("TEST_DATABASE_URL", "postgresql://postgres@127.0.0.1:5432/overhead_test")
)


@pytest.fixture(scope="session")
def synthetic_dir(tmp_path_factory):
    import make_synthetic_data as gen

    out = tmp_path_factory.mktemp("synthetic")
    gen.write(gen.build(seed=7, scale=0.25), out)
    return out


@pytest.fixture(scope="session")
def satcat_df(synthetic_dir):
    from overhead.catalog import LocalDirSource, enrich_satcat, parse_satcat_csv

    return enrich_satcat(parse_satcat_csv(LocalDirSource(synthetic_dir).satcat_csv()))


def _ensure_database(url: str) -> None:
    base, name = url.rsplit("/", 1)
    admin = create_engine(base + "/postgres", isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        exists = conn.execute(text("select 1 from pg_database where datname = :n"), {"n": name}).first()
        if not exists:
            conn.execute(text(f'create database "{name}"'))
    admin.dispose()


@pytest.fixture(scope="session")
def engine():
    from overhead.db import make_engine, metadata

    try:
        _ensure_database(TEST_DB_URL)
    except Exception as exc:  # pragma: no cover
        pytest.skip(f"PostgreSQL not available for tests: {exc}")
    eng = make_engine(TEST_DB_URL)
    metadata.drop_all(eng)
    metadata.create_all(eng)
    yield eng
    eng.dispose()


@pytest.fixture(scope="session")
def loaded_engine(engine, synthetic_dir):
    from overhead.catalog import LocalDirSource
    from overhead.jobs.refresh import run_refresh

    run_refresh(engine, LocalDirSource(synthetic_dir), min_satcat_rows=100, min_gp_rows=50)
    return engine


@pytest.fixture(scope="session")
def client(loaded_engine):
    from fastapi.testclient import TestClient

    from overhead.api.main import create_app
    from overhead.config import Settings

    app = create_app(Settings(cache_ttl_s=0), engine=loaded_engine)
    with TestClient(app) as c:
        yield c
