"""Tests for /api/ready and /api/health endpoints — all external deps mocked."""
import pytest
from unittest.mock import patch, MagicMock


@pytest.fixture
def client():
    """Return a TestClient with all storage dependencies mocked.

    We patch at the deps level because FastAPI resolves dependencies from
    app.api.deps, and the deps module imports classes with ``from X import C``
    which creates its own module-level reference.
    """
    with (
        patch("app.db.session.create_engine", return_value=MagicMock()),
        patch("app.api.deps.ElasticsearchClient") as es_cls,
        patch("app.api.deps.get_settings") as mock_get_settings,
        patch("app.services.milvus_talent.TalentVectorStore") as milvus_cls,
    ):
        # ES
        es_cls.return_value.ping.return_value = True
        es_cls.return_value.count.return_value = 546
        # Milvus — patched at import location in storage.py
        milvus_cls.return_value.health.return_value = {"status": "ok"}
        # Settings
        mock_get_settings.return_value = MagicMock(
            milvus_uri="tcp://localhost:19530",
            milvus_token="",
            milvus_collection="test",
            talent_vector_dim=1536,
            neo4j_uri="bolt://localhost:7687",
            neo4j_username="neo4j",
            neo4j_password="password",
            neo4j_database="neo4j",
            mysql_url="sqlite://",
        )
        # MySQL / Neo4j — replace the modules-level singletons
        with (
            patch("app.api.deps._job_repository", MagicMock()) as mysql,
            patch("app.api.deps._graph_repository", MagicMock()) as neo4j,
        ):
            mysql.ping.return_value = True
            mysql.count.side_effect = lambda tbl: {
                "job_postings": 546, "demo_homepage_jobs": 10
            }.get(tbl, 0)
            neo4j.ping.return_value = True
            neo4j.count_nodes.return_value = 2010
            neo4j.count_edges.return_value = 1130

            from app.main import app
            from fastapi.testclient import TestClient
            yield TestClient(app)


class TestHealthLiveness:

    def test_health_returns_ok(self, client):
        response = client.get("/api/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        for s in ("mysql", "neo4j", "elasticsearch", "milvus"):
            assert data["storage"][s] == "connected"

    def test_health_degraded_when_mysql_down(self, client):
        import app.api.deps as _deps
        _deps._job_repository.ping.side_effect = Exception("connection refused")
        response = client.get("/api/health")
        data = response.json()
        assert data["status"] == "degraded", f"Expected degraded, got: {data}"

    def test_health_includes_fingerprint(self, client):
        with patch.dict("os.environ", {"SOURCE_FINGERPRINT": "abc123def"}):
            response = client.get("/api/health")
            data = response.json()
            assert data.get("sourceFingerprint") == "abc123def"


class TestReadyEndpoint:

    def test_ready_when_data_present(self, client):
        response = client.get("/api/ready")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ready", f"Expected ready, got: {data}"
        assert data["data"]["mysqlJobPostings"] == 546
        assert data["data"]["elasticsearchJobDocs"] == 546
        assert data["data"]["neo4jNodes"] == 2010
        assert data["data"]["neo4jEdges"] == 1130

    def test_ready_degraded_on_es_mismatch(self, client):
        import app.api.deps as _deps
        _deps.ElasticsearchClient.return_value.count.return_value = 500
        response = client.get("/api/ready")
        data = response.json()
        assert data["status"] == "degraded", f"Expected degraded, got: {data}"

    def test_ready_not_ready_when_es_empty(self, client):
        import app.api.deps as _deps
        _deps.ElasticsearchClient.return_value.count.return_value = 0
        response = client.get("/api/ready")
        data = response.json()
        assert data["status"] != "ready"

    def test_ready_not_ready_when_mysql_empty(self, client):
        import app.api.deps as _deps
        _deps._job_repository.count.side_effect = lambda tbl: 0
        response = client.get("/api/ready")
        data = response.json()
        assert data["status"] == "not_ready"


class TestPublicEndpoints:

    def test_health_is_public(self, client):
        response = client.get("/api/health")
        assert response.status_code == 200

    def test_ready_is_public(self, client):
        response = client.get("/api/ready")
        assert response.status_code == 200

    def test_search_jobs_requires_auth(self, client):
        response = client.get("/api/search/jobs?page=1&page_size=3")
        assert response.status_code == 401

    def test_analysis_skills_requires_auth(self, client):
        response = client.get("/api/analysis/skills")
        assert response.status_code == 401
