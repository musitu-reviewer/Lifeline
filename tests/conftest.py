import os
import pytest

from musitu_infra.persistence import initialize
from musitu_infra.orchestration import initialize_checkpoints


@pytest.fixture(scope="session")
def dsn():
    runtime_dsn = os.environ["MUSITU_DATABASE_URL"]
    migration_dsn = os.environ.get("MUSITU_MIGRATION_DATABASE_URL", runtime_dsn)
    initialize(migration_dsn)
    initialize_checkpoints(migration_dsn)
    return runtime_dsn
