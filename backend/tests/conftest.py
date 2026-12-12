import os
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.schema import CreateSchema, DropSchema

from app.database import postgres_url
from app.main import create_app


@pytest.fixture
def engine():
    test_value = os.environ.get("POSTGRES_TEST_URL")
    app_value = os.environ.get("DATABASE_URL")
    if not test_value or not app_value:
        pytest.fail("DATABASE_URL and isolated POSTGRES_TEST_URL are required; no setup performed.")
    test_url = postgres_url(test_value)
    app_url = postgres_url(app_value)
    if not test_url.database or not app_url.database or test_url.database == app_url.database:
        pytest.fail("Test and application database names must differ; no setup performed.")
    admin = create_engine(test_url)
    application = create_engine(app_url)
    schema = "phase1_test_" + uuid4().hex
    created = False
    scoped = None
    try:
        # Check real database identities before any DDL. Fail closed if either
        # connection fails. Even different URL aliases cannot bypass this guard.
        with application.connect() as connection:
            app_name = connection.scalar(text("SELECT current_database()"))
        with admin.connect() as connection:
            test_name = connection.scalar(text("SELECT current_database()"))
        if test_name != test_url.database or app_name != app_url.database or test_name == app_name:
            pytest.fail("Could not confirm a separate test database; no setup performed.")
        with admin.begin() as connection:
            connection.execute(CreateSchema(schema))
        created = True
        scoped = admin.execution_options(schema_translate_map={None: schema})
        yield scoped
    finally:
        if created:
            # Only the random schema created above is removed, never public data.
            with admin.begin() as connection:
                connection.execute(DropSchema(schema, cascade=True))
        admin.dispose()
        application.dispose()


@pytest.fixture
def client(engine):
    with TestClient(create_app(engine)) as client:
        yield client
