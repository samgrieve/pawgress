"""Test fixtures.

Each test gets a throwaway SQLite file and a fresh engine. The app's lifespan
is deliberately *not* run: it would start the real scheduler, and these tests
drive the jobs directly so they can control the clock.
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app import auth, db
from app.config import get_config
from app.models import Person, Pet


@pytest.fixture
def data_dir(tmp_path, monkeypatch) -> Iterator[str]:
    monkeypatch.setenv("PAWGRESS_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("PAWGRESS_DATABASE_URL", raising=False)
    get_config.cache_clear()
    db.reset_engine()
    auth.reset_secret_cache()
    yield str(tmp_path)
    db.reset_engine()
    get_config.cache_clear()


@pytest.fixture
def session(data_dir) -> Iterator[Session]:
    db.create_all()
    with db.get_session_factory()() as session:
        yield session


@pytest.fixture
def client(session) -> Iterator[TestClient]:
    # Constructed without entering the context manager on purpose: that would
    # run the lifespan, which starts the background scheduler and races with
    # tests that drive the jobs by hand.
    from app.main import app

    yield TestClient(app)


@pytest.fixture
def household(session) -> dict:
    """A configured household: one dog, four people."""
    settings = db.get_settings(session)
    settings.household_name = "Test Household"
    settings.timezone = "Europe/London"
    settings.setup_complete = True

    pet = Pet(name="Bruce", species="dog", emoji="🐶", display_order=0)
    session.add(pet)
    people = [
        Person(name=name, display_order=index)
        for index, name in enumerate(["Sam", "Libbie", "Cormac", "Lizzie"])
    ]
    session.add_all(people)
    session.commit()
    for person in people:
        session.refresh(person)
    session.refresh(pet)
    session.refresh(settings)

    return {
        "settings": settings,
        "pet": pet,
        "people": {person.name: person for person in people},
    }
