from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from app.schemas.competition_rag import EvidenceGenerateRequest
from app.services.competition_rag import CompetitionRAGService
from scripts.evaluate_evidence_rag import evaluate


class _Store:
    def __init__(self, rows):
        self.rows = rows

    def search(self, query: str, limit: int = 5):
        return self.rows[:limit]


class EvidenceRAGRegressionTest(unittest.TestCase):
    def service(self, store=None) -> CompetitionRAGService:
        temp = Path(tempfile.mkdtemp())
        return CompetitionRAGService(audit_path=temp / "audit.jsonl", milvus=store)

    def request(self, claim: str) -> EvidenceGenerateRequest:
        return EvidenceGenerateRequest(
            role_id="software-engineer",
            question="评估",
            candidate_claims=[claim],
        )

    def test_supported_and_blocked_paths(self):
        service = self.service()
        supported = service.generate(self.request("精通Python"))
        blocked = service.generate(self.request("精通Rust量子编译框架"))
        self.assertTrue(supported.claims[0].citations)
        self.assertTrue(supported.retrieval_trace[0].stages)
        self.assertFalse(blocked.claims)
        self.assertTrue(blocked.blocked_claims)

    def test_talent_profile_is_not_citable(self):
        service = self.service(_Store([{"candidate_id": "person-2", "score": 0.99}]))
        result = service.generate(self.request("精通Rust量子编译框架"))
        self.assertFalse(result.claims)
        self.assertEqual(result.blocked_claims[0].source_ids, [])

    def test_ascii_alias_uses_token_boundaries(self):
        result = self.service().generate(self.request("熟悉JavaScript前端开发"))
        citation_ids = {
            citation.source_id.split("@", 1)[0]
            for citation in result.claims[0].citations
        }
        self.assertIn("comp_javascript", citation_ids)
        self.assertNotIn("comp_java", citation_ids)

    def test_evidence_vector_hit_is_citable(self):
        service = self.service(
            _Store(
                [
                    {
                        "evidence_id": "resume:c1:rust",
                        "source_id": "resume:c1",
                        "label": "Rust项目",
                        "text": "使用Rust完成编译器项目",
                        "provenance": ["resume:c1"],
                        "score": 0.91,
                    }
                ]
            )
        )
        result = service.generate(self.request("具备Rust项目经历"))
        self.assertTrue(result.claims)
        self.assertEqual(result.claims[0].citations[0].source_type, "milvus")

    def test_evaluation_is_diagnostic_not_formal(self):
        root = Path(__file__).resolve().parents[1]
        output = Path(tempfile.mkdtemp()) / "report.json"
        report = evaluate(root / "data/benchmarks/rag_evaluation_v1.json", output)
        self.assertEqual(report["status"], "仅合成回归（synthetic_regression_only）")
        self.assertIsNone(report["formal_metrics"])
        self.assertEqual(
            report["diagnostic_metrics"]["faithfulness"]["unsupported_publication_rate"],
            0.0,
        )


if __name__ == "__main__":
    unittest.main()
