import os
from collections.abc import Iterator
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.conninfo import make_conninfo

from server.app import create_app
from server.local import private_postgres
from server.settings import Settings

from .sample import write_samples


@pytest.fixture(scope="session")
def server_url() -> Iterator[str]:
    if given := os.environ.get("TEST_DATABASE_URL"):
        yield given
    else:
        with private_postgres() as url:
            yield url


@pytest.fixture(scope="session")
def folders(tmp_path_factory):
    return write_samples(tmp_path_factory.mktemp("demo"))


@pytest.fixture
def settings(server_url, folders) -> Iterator[Settings]:
    name = f"test_{uuid4().hex}"
    with psycopg.connect(server_url, autocommit=True) as conn:
        conn.execute(f"CREATE DATABASE {name}")
    yield Settings(make_conninfo(server_url, dbname=name), runs_per_day=3, samples=folders[0], seed=folders[1])
    with psycopg.connect(server_url, autocommit=True) as conn:
        conn.execute(f"DROP DATABASE {name} WITH (FORCE)")


class Api:
    """Calls the API as one of the four people."""

    def __init__(self, client: TestClient):
        self.client, self.pool = client, client.app.state.pool

    def get(self, path: str):
        return self.client.get(f"/api{path}")

    def send(self, user: str, path: str, body: dict | None = None, method: str = "POST"):
        return self.client.request(method, f"/api{path}", json=body, headers={"X-User": user})

    def ok(self, user: str, path: str, body: dict | None = None, method: str = "POST") -> dict:
        reply = self.send(user, path, body, method)
        assert reply.status_code == 200, reply.text
        return reply.json()

    def refused(self, status: int, words: str, user: str, path: str, body: dict | None = None, method: str = "POST") -> None:
        reply = self.send(user, path, body, method)
        assert (reply.status_code, list(reply.json())) == (status, ["error"]), reply.text
        assert words in reply.json()["error"]

    def correct(self, id: str, fact: str, value: str, user: str = "ines") -> dict:
        return self.ok(user, f"/submissions/{id}/facts/{fact}", {"value": value}, "PATCH")

    def accept_all(self, id: str, user: str) -> None:
        for item in self.get(f"/submissions/{id}").json()["prepared"]["items"]:
            self.ok(user, f"/submissions/{id}/items/{item['id']}/acknowledge")

    def record(self, id: str) -> list[dict]:
        reply = self.get(f"/submissions/{id}/record")
        assert reply.headers["X-Record-Intact"] == "true"
        return reply.json()


@pytest.fixture
def api(settings) -> Iterator[Api]:
    with TestClient(create_app(settings), raise_server_exceptions=False) as client:
        yield Api(client)
