import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app as classifier


class FakeOllamaClient:
    def __init__(self, content: dict | list[dict]):
        self.content = content
        self.calls = 0

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        return None

    async def post(self, _url: str, **_kwargs):
        if isinstance(self.content, list):
            content = self.content[self.calls]
        else:
            content = self.content
        self.calls += 1
        request = httpx.Request("POST", "http://ollama.test/api/chat")
        return httpx.Response(
            200,
            request=request,
            json={"message": {"content": json.dumps(content)}},
        )


class ReconcileEmailTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.email = classifier.ReconcileEmailRequest(
            email_id="gmail-message-1",
            sender="Recruiting <jobs@example.com>",
            subject="Application update",
            body_snippet="Thank you for applying.",
        )

    async def classify(self, content: dict):
        with patch.object(
            classifier.httpx,
            "AsyncClient",
            return_value=FakeOllamaClient(content),
        ):
            return await classifier.reconcile_email(self.email)

    async def test_unrelated_email_is_flagged_false_and_has_enum_status(self):
        result = await self.classify(
            {
                "is_job_related": False,
                "status": "Review",
                "company": "N/A",
                "role": "N/A",
                "confidence": 0.99,
            }
        )
        self.assertFalse(result.is_job_related)
        self.assertEqual(result.status, classifier.ApplicationStatus.REVIEW)

    async def test_related_email_uses_only_allowed_status(self):
        result = await self.classify(
            {
                "is_job_related": True,
                "status": "Interviewing",
                "company": "Example Co",
                "role": "Engineer",
                "confidence": 0.95,
            }
        )
        self.assertTrue(result.is_job_related)
        self.assertEqual(result.status, classifier.ApplicationStatus.INTERVIEWING)

    async def test_batch_classifies_each_email_in_one_ollama_call(self):
        second_email = classifier.ReconcileEmailRequest(
            email_id="gmail-message-2",
            sender="Hiring <jobs@example.org>",
            subject="Interview invitation",
            body_snippet="We would like to schedule an interview.",
        )
        content = {
            "results": [
                {
                    "index": 1,
                    "is_job_related": True,
                    "status": "Interviewing",
                    "company": "Example Org",
                    "role": "Designer",
                    "confidence": 0.91,
                },
                {
                    "index": 0,
                    "is_job_related": True,
                    "status": "Applied",
                    "company": "Example Co",
                    "role": "Engineer",
                    "confidence": 0.96,
                },
            ]
        }
        with patch.object(
            classifier.httpx,
            "AsyncClient",
            return_value=FakeOllamaClient(content),
        ) as client_factory:
            result = await classifier.reconcile_emails(
                classifier.ReconcileEmailBatchRequest(
                    emails=[self.email, second_email],
                )
            )

        client_factory.assert_called_once()
        self.assertEqual(
            [item.email_id for item in result.results],
            [self.email.email_id, second_email.email_id],
        )
        self.assertEqual(
            [item.status for item in result.results],
            [
                classifier.ApplicationStatus.APPLIED,
                classifier.ApplicationStatus.INTERVIEWING,
            ],
        )
        self.assertEqual(len(result.results), 2)

    async def test_explicit_application_updates_override_false_model_classification(self):
        rejection = classifier.ReconcileEmailRequest(
            email_id="gmail-rejection",
            sender="Recruitment <jobs@example.com>",
            subject="Update on your job application",
            body_snippet="We regret to inform you that we will not be moving forward.",
        )
        acknowledgment = classifier.ReconcileEmailRequest(
            email_id="gmail-acknowledgment",
            sender="Careers <careers@example.org>",
            subject="Thanks for considering Example Corp",
            body_snippet="Thank you for your interest in the Software Engineer role.",
        )
        response = {
            "results": [
                {
                    "index": 0,
                    "is_job_related": False,
                    "status": "Review",
                    "company": "Example Corp",
                    "role": "Engineer",
                    "confidence": 0.85,
                },
                {
                    "index": 1,
                    "is_job_related": False,
                    "status": "Applied",
                    "company": "Example Corp",
                    "role": "Engineer",
                    "confidence": 0.85,
                },
            ]
        }
        with patch.object(
            classifier.httpx,
            "AsyncClient",
            return_value=FakeOllamaClient(response),
        ):
            result = await classifier.reconcile_emails(
                classifier.ReconcileEmailBatchRequest(
                    emails=[rejection, acknowledgment]
                )
            )

        self.assertTrue(all(item.is_job_related for item in result.results))
        self.assertEqual(
            [item.status for item in result.results],
            [
                classifier.ApplicationStatus.REJECTED,
                classifier.ApplicationStatus.REVIEW,
            ],
        )
        self.assertEqual([item.confidence for item in result.results], [0.85, 0.85])

    async def test_incomplete_batch_retries_smaller_batches(self):
        first_email = classifier.ReconcileEmailRequest(
            email_id="gmail-message-1",
            sender="Sender <sender@example.com>",
            subject="Update",
            body_snippet="A message.",
        )
        second_email = classifier.ReconcileEmailRequest(
            email_id="gmail-message-2",
            sender="Sender <sender@example.org>",
            subject="Update",
            body_snippet="Another message.",
        )
        third_email = classifier.ReconcileEmailRequest(
            email_id="gmail-message-3",
            sender="Sender <sender@example.net>",
            subject="News",
            body_snippet="More content.",
        )
        fourth_email = classifier.ReconcileEmailRequest(
            email_id="gmail-message-4",
            sender="Sender <sender@example.edu>",
            subject="Notice",
            body_snippet="Some content.",
        )
        responses = [
            {"results": [
                {"index": 1, "is_job_related": True, "status": "Interviewing",
                 "company": "Example Org", "role": "Designer", "confidence": 0.91},
                {"index": 3, "is_job_related": True, "status": "Review",
                 "company": "Example U", "role": "Analyst", "confidence": 0.80},
            ]},
            {"results": [
                {"index": 0, "is_job_related": True, "status": "Applied",
                 "company": "Example Co", "role": "Engineer", "confidence": 0.96},
                {"index": 1, "is_job_related": True, "status": "Rejected",
                 "company": "Example Net", "role": "Engineer", "confidence": 0.92},
            ]},
        ]
        fake_client = FakeOllamaClient(responses)
        with patch.object(
            classifier.httpx,
            "AsyncClient",
            return_value=fake_client,
        ) as client_factory:
            result = await classifier.reconcile_emails(
                classifier.ReconcileEmailBatchRequest(
                    emails=[first_email, second_email, third_email, fourth_email]
                )
            )

        self.assertEqual(client_factory.call_count, 2)
        self.assertEqual(
            [item.email_id for item in result.results],
            [
                first_email.email_id,
                second_email.email_id,
                third_email.email_id,
                fourth_email.email_id,
            ],
        )
        self.assertEqual(
            [item.status for item in result.results],
            [
                classifier.ApplicationStatus.APPLIED,
                classifier.ApplicationStatus.INTERVIEWING,
                classifier.ApplicationStatus.REJECTED,
                classifier.ApplicationStatus.REVIEW,
            ],
        )

    async def test_invalid_batch_logs_ollama_output_and_validation_error(self):
        with patch.object(
            classifier.httpx,
            "AsyncClient",
            return_value=FakeOllamaClient({"results": []}),
        ):
            with self.assertLogs(classifier.logger, level="WARNING") as captured:
                with self.assertRaises(HTTPException):
                    await classifier.reconcile_emails(
                        classifier.ReconcileEmailBatchRequest(emails=[self.email])
                    )

        self.assertIn("Ollama returned an invalid batch classification", captured.output[0])
        self.assertIn('"results": []', captured.output[0])

    async def test_low_confidence_related_email_routes_to_review(self):
        result = await self.classify(
            {
                "is_job_related": True,
                "status": "Rejected",
                "company": "Example Co",
                "role": "Engineer",
                "confidence": 0.4,
            }
        )
        self.assertTrue(result.is_job_related)
        self.assertEqual(result.status, classifier.ApplicationStatus.REVIEW)

    async def test_unknown_status_is_rejected(self):
        with self.assertRaises(HTTPException) as raised:
            await self.classify(
                {
                    "is_job_related": True,
                    "status": "Maybe",
                    "company": "Example Co",
                    "role": "Engineer",
                    "confidence": 0.95,
                }
            )
        self.assertEqual(raised.exception.status_code, 502)

    def test_schema_contains_only_the_application_status_enum(self):
        self.assertEqual(
            classifier.classification_schema()["$defs"]["ApplicationStatus"]["enum"],
            ["Applied", "Interviewing", "Rejected", "Review"],
        )
        self.assertEqual(
            classifier.batch_classification_schema()["properties"]["results"]["items"][
                "$ref"
            ],
            "#/$defs/OllamaBatchResult",
        )


if __name__ == "__main__":
    unittest.main()
