
import logging

from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from firebase_admin_config import firebase_auth, firestore_db

security_scheme = HTTPBearer(auto_error=False)
logger = logging.getLogger("askly-ai.security")

# ==========================================
# 1. FIREBASE TOKEN VERIFICATION
# ==========================================

def verify_firebase_token(
    credentials: HTTPAuthorizationCredentials = Depends(security_scheme)
):
    """Verify the Firebase ID token."""

    if credentials is None:
        raise HTTPException(
            status_code=401,
            detail="Authentication token is required."
        )

    try:
        decoded_token = firebase_auth.verify_id_token(
            credentials.credentials
        )
        return decoded_token

    except Exception as error:
        logger.warning("Firebase token verification failed (%s)", type(error).__name__)
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired authentication token."
        )

# ==========================================
# 2. SESSION OWNERSHIP VERIFICATION
# ==========================================

def verify_session_owner(session_id: str, decoded_token: dict):
    """Verify that the authenticated host owns this session."""

    session_ref = firestore_db.collection("sessions").document(session_id)
    session_document = session_ref.get()

    if not session_document.exists:
        raise HTTPException(
            status_code=404,
            detail="Session not found."
        )

    session_data = session_document.to_dict()
    if not isinstance(session_data, dict):
        raise HTTPException(status_code=422, detail="Session data is malformed.")

    owner_uid = session_data.get("ownerUid")
    authenticated_uid = decoded_token.get("uid")

    if not owner_uid or owner_uid != authenticated_uid:
        raise HTTPException(
            status_code=403,
            detail="You are not authorized to analyse this session."
        )

    survey_id = session_data.get("surveyId")

    if not isinstance(survey_id, str) or not survey_id:
        raise HTTPException(
            status_code=422,
            detail="This session has no associated survey."
        )

    # Ensure the referenced parent survey still exists and belongs to the same
    # owner. This prevents analyses over orphaned or inconsistent references.
    survey_document = firestore_db.collection("surveys").document(str(survey_id)).get()
    if not survey_document.exists:
        raise HTTPException(status_code=404, detail="Session survey not found.")
    survey_data = survey_document.to_dict()
    if not isinstance(survey_data, dict):
        raise HTTPException(status_code=422, detail="Session survey data is malformed.")
    if survey_data.get("ownerUid") != authenticated_uid:
        raise HTTPException(status_code=403, detail="You are not authorized to analyse this session.")

    return session_data

# ==========================================
# 3. RETRIEVE AUTHORITATIVE FIRESTORE DATA
# ==========================================

def get_authorized_session_data(
    session_id: str,
    decoded_token: dict
):
    """
    Verify ownership and retrieve the actual questions and votes
    directly from Firestore.

    Browser-submitted questions and votes are never trusted.
    """

    # Verify session ownership first.
    session_data = verify_session_owner(
        session_id,
        decoded_token
    )

    survey_id = session_data["surveyId"]

    # Retrieve questions directly from Firestore.
    questions_ref = (
        firestore_db
        .collection("surveys")
        .document(survey_id)
        .collection("questions")
    )

    questions_snapshot = questions_ref.order_by("order").get()

    questions = []

    for document in questions_snapshot:
        question_data = document.to_dict()
        if not isinstance(question_data, dict):
            continue
        questions.append({**question_data, "id": document.id})

    if not questions:
        raise HTTPException(
            status_code=422,
            detail="This session has no questions to analyse."
        )

    # Retrieve votes directly from the selected session.
    votes_ref = (
        firestore_db
        .collection("sessions")
        .document(session_id)
        .collection("votes")
    )

    votes_snapshot = votes_ref.get()

    votes = []

    for document in votes_snapshot:
        vote_data = document.to_dict()
        if not isinstance(vote_data, dict):
            continue
        votes.append({**vote_data, "id": document.id})

    # Keep only votes belonging to questions in this survey.
    question_ids = {
        str(question["id"])
        for question in questions
    }

    valid_votes = []

    for vote in votes:
        question_id = vote.get("questionId")
        participant_uid = vote.get("participantUid")

        if question_id is None or participant_uid is None:
            continue

        if str(question_id) not in question_ids:
            continue

        # Participant UIDs are required internally for engagement grouping,
        # but never leave the AI service in its response.
        valid_votes.append(vote)

    # This is the only session data that should reach the ML modules.
    return {
        "session_id": session_id,
        "survey_id": survey_id,
        "survey_title": session_data.get(
            "surveyTitle",
            "Untitled survey"
        ),
        "status": session_data.get("status", "unknown"),
        "questions": questions,
        "votes": valid_votes
    }
