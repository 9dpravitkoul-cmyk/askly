import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import main
import security


class Snapshot:
    def __init__(self, data=None, exists=True, document_id="doc"):
        self._data = data or {}
        self.exists = exists
        self.id = document_id

    def to_dict(self):
        return self._data


class Query:
    def __init__(self, docs=()):
        self.docs = docs

    def order_by(self, *_args):
        return self

    def get(self):
        return self.docs


class Document:
    def __init__(self, snapshot=None, subcollections=None):
        self.snapshot = snapshot or Snapshot()
        self.subcollections = subcollections or {}

    def get(self):
        return self.snapshot

    def collection(self, name):
        return self.subcollections[name]


class Collection:
    def __init__(self, document=None, docs=()):
        self.document_value = document or Document()
        self.docs = docs

    def document(self, _document_id):
        return self.document_value

    def order_by(self, *_args):
        return Query(self.docs)

    def get(self):
        return self.docs


class SecurityApiTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(main.app)
        self.auth_patcher = patch.object(
            security.firebase_auth, "verify_id_token", return_value={"uid": "owner-1"}
        )
        self.verify_token = self.auth_patcher.start()
        self.addCleanup(self.auth_patcher.stop)

    def auth_headers(self):
        return {"Authorization": "Bearer test-token"}

    def test_missing_token_is_401(self):
        response = self.client.post("/ai/analyze-engagement", json={"session_id": "session_1"})
        self.assertEqual(response.status_code, 401)

    def test_invalid_token_is_401(self):
        self.verify_token.side_effect = ValueError("bad token")
        response = self.client.post(
            "/ai/analyze-engagement", headers=self.auth_headers(), json={"session_id": "session_1"}
        )
        self.assertEqual(response.status_code, 401)

    def test_non_owner_is_403_and_missing_session_is_404(self):
        sessions = Collection(document=Document(Snapshot({"ownerUid": "owner-2", "surveyId": "survey-1"})))
        surveys = Collection(document=Document(Snapshot({"ownerUid": "owner-1"})))
        with patch.object(security.firestore_db, "collection", side_effect=lambda name: {
            "sessions": sessions, "surveys": surveys
        }[name]):
            with self.assertRaises(HTTPException) as denied:
                security.verify_session_owner("session_1", {"uid": "owner-1"})
            self.assertEqual(denied.exception.status_code, 403)

            sessions.document_value.snapshot = Snapshot(exists=False)
            with self.assertRaises(HTTPException) as missing:
                security.verify_session_owner("session_1", {"uid": "owner-1"})
            self.assertEqual(missing.exception.status_code, 404)

    def test_authoritative_questions_and_votes_are_read_from_firestore(self):
        question = Snapshot({"id": "spoofed-id", "order": 1, "type": "wordcloud"}, document_id="q1")
        vote = Snapshot({"questionId": "q1", "participantUid": "private-uid", "response": "server answer"}, document_id="vote1")
        session_doc = Document(
            Snapshot({"ownerUid": "owner-1", "surveyId": "survey-1", "surveyTitle": "Trusted"}),
            {"votes": Query([vote])},
        )
        survey_doc = Document(
            Snapshot({"ownerUid": "owner-1"}),
            {"questions": Query([question])},
        )
        root_collections = {
            "sessions": Collection(document=session_doc),
            "surveys": Collection(document=survey_doc),
        }
        with patch.object(security.firestore_db, "collection", side_effect=root_collections.__getitem__):
            data = security.get_authorized_session_data("session_1", {"uid": "owner-1"})

        self.assertEqual(data["questions"][0]["id"], "q1")
        self.assertEqual(data["votes"][0]["response"], "server answer")
        self.assertEqual(data["votes"][0]["participantUid"], "private-uid")

    def test_malformed_session_document_is_rejected(self):
        sessions = Collection(document=Document(Snapshot(["not", "a", "map"])))
        with patch.object(security.firestore_db, "collection", return_value=sessions):
            with self.assertRaises(HTTPException) as malformed:
                security.verify_session_owner("session_1", {"uid": "owner-1"})
        self.assertEqual(malformed.exception.status_code, 422)

    def test_client_submitted_votes_and_questions_are_not_accepted(self):
        response = self.client.post(
            "/ai/analyze-survey", headers=self.auth_headers(),
            json={"session_id": "session_1", "questions": [{"id": "fake"}], "votes": [{"response": "fake"}]},
        )
        self.assertEqual(response.status_code, 422)

    def test_oversized_request_is_413(self):
        response = self.client.post(
            "/ai/analyze-engagement", headers=self.auth_headers(),
            content='{"session_id":"session_1","padding":"' + ("x" * 9000) + '"}',
        )
        self.assertEqual(response.status_code, 413)

    def test_all_ai_routes_keep_their_response_envelopes_and_hide_uids(self):
        server_data = {
            "session_id": "session_1", "survey_id": "survey-1", "survey_title": "Survey",
            "status": "closed", "questions": [],
            "votes": [{"participantUid": "private-uid-123", "questionId": "q1", "response": "answer"}],
        }
        with patch.object(main, "fetch_session_data", return_value=server_data) as fetch, \
             patch.object(main, "analyze_survey", return_value={"clusters": []}) as survey, \
             patch.object(main, "generate_survey_summary", return_value={"topics": []}) as summary, \
             patch.object(main, "analyze_engagement", return_value={
                 "participants": [{"participant_id": "Participant 1"}],
                 "clustering_applied": False, "silhouette_score": None,
             }) as engagement:
            results = []
            for path in ("/ai/analyze-survey", "/ai/summarize-survey", "/ai/analyze-engagement"):
                results.append(self.client.post(
                    path, headers=self.auth_headers(), json={"session_id": "session_1"}
                ))

        self.assertEqual([response.status_code for response in results], [200, 200, 200])
        self.assertEqual(results[0].json()["results"], {"clusters": []})
        self.assertEqual(results[1].json()["results"], {"topics": []})
        self.assertEqual(results[2].json()["results"], [{"participant_id": "Participant 1"}])
        combined = str([response.json() for response in results])
        self.assertNotIn("private-uid-123", combined)
        self.assertTrue(fetch.called and survey.called and summary.called and engagement.called)


if __name__ == "__main__":
    unittest.main()
