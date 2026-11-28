
import logging
import os

from fastapi import (
    FastAPI,
    HTTPException,
    Depends
)

from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from starlette.responses import JSONResponse

# ML modules
from models.survey_analyzer import analyze_survey
from models.summary_generator import generate_survey_summary
from models.learning_analyzer import analyze_engagement

# Firebase security
from security import (
    verify_firebase_token,
    get_authorized_session_data
)

# ==========================================
# 1. LOGGING
# ==========================================

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("askly-ai")

# ==========================================
# 2. FASTAPI APPLICATION
# ==========================================

app = FastAPI(
    title="Askly AI",
    description="Secure Machine Learning Backend for Askly",
    version="2.2.0"
)

# ==========================================
# 3. CORS CONFIGURATION
# ==========================================

def configured_origins():
    defaults = [
        "http://localhost:3001", "http://127.0.0.1:3001",
        "http://localhost:5173", "http://127.0.0.1:5173",
        "http://localhost:3000", "http://127.0.0.1:3000",
    ]
    configured = os.getenv("CORS_ORIGINS")
    if configured is not None:
        return [origin.strip().rstrip("/") for origin in configured.split(",") if origin.strip()]
    if os.getenv("RENDER") or os.getenv("ENVIRONMENT", "").lower() == "production":
        return ["https://askly-sand.vercel.app"]
    return defaults


class RequestSizeLimitMiddleware:
    """Bound request buffering, including requests without Content-Length."""

    def __init__(self, app, max_bytes=8192):
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        content_length = next(
            (value for name, value in scope.get("headers", []) if name.lower() == b"content-length"),
            None,
        )
        if content_length is not None:
            try:
                if int(content_length) > self.max_bytes:
                    await self._reject(send)
                    return
            except ValueError:
                await self._reject(send)
                return

        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            if message["type"] != "http.request":
                continue
            chunk = message.get("body", b"")
            if len(body) + len(chunk) > self.max_bytes:
                await self._reject(send)
                return
            body.extend(chunk)
            if not message.get("more_body", False):
                break

        first_message = True

        async def replay_receive():
            nonlocal first_message
            if first_message:
                first_message = False
                return {"type": "http.request", "body": bytes(body), "more_body": False}
            return await receive()

        await self.app(scope, replay_receive, send)

    @staticmethod
    async def _reject(send):
        response = JSONResponse(status_code=413, content={"detail": "Request body is too large."})
        await send({"type": "http.response.start", "status": 413, "headers": list(response.headers.raw)})
        await send({"type": "http.response.body", "body": response.body})


app.add_middleware(RequestSizeLimitMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=configured_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ==========================================
# 4. REQUEST SCHEMA
# ==========================================

class SessionAnalysisRequest(BaseModel):

    session_id: str = Field(
        ...,
        min_length=1,
        max_length=128,
        pattern=r"^[A-Za-z0-9_-]+$"
    )

    model_config = {"extra": "forbid"}

# ==========================================
# 5. SECURE FIRESTORE DATA RETRIEVAL
# ==========================================

def fetch_session_data(
    session_id: str,
    decoded_token: dict
):
    """
    Retrieve session questions and votes directly
    from Firestore after verifying session ownership.

    Browser-submitted questions and votes are not trusted.
    """

    session_data = get_authorized_session_data(
        session_id,
        decoded_token
    )

    if not session_data.get("questions"):
        raise HTTPException(
            status_code=422,
            detail="This session has no questions to analyse."
        )

    return session_data

# ==========================================
# 6. ERROR HANDLING
# ==========================================

def handle_analysis_error(error: Exception):

    if isinstance(error, HTTPException):
        raise error

    if isinstance(error, ValueError):
        raise HTTPException(
            status_code=422,
            detail=str(error)[:300]
        )

    logger.exception("Askly AI analysis failed")

    raise HTTPException(
        status_code=500,
        detail="An internal error occurred during AI analysis."
    )

# ==========================================
# 7. HOME AND HEALTH ENDPOINTS
# ==========================================

@app.get("/")
def home():

    return {
        "message": "Welcome to Askly AI",
        "status": "Running",
        "service": "Askly Machine Learning Backend",
        "version": "2.2.0"
    }

@app.get("/health")
def health():

    return {
        "status": "healthy",
        "service": "Askly ML Service"
    }

# ==========================================
# 8. SURVEY ANALYSIS ENDPOINT
# ==========================================

@app.post("/ai/analyze-survey")
def analyze_survey_api(
    payload: SessionAnalysisRequest,
    decoded_token: dict = Depends(verify_firebase_token)
):

    try:

        session_data = fetch_session_data(
            payload.session_id,
            decoded_token
        )

        results = analyze_survey(session_data)

        return {
            "status": "success",
            "message": "Live session survey clustering completed",
            "session_id": session_data["session_id"],
            "results": results
        }

    except Exception as error:
        handle_analysis_error(error)

# ==========================================
# 9. FEEDBACK SUMMARY ENDPOINT
# ==========================================

@app.post("/ai/summarize-survey")
def summarize_survey_api(
    payload: SessionAnalysisRequest,
    decoded_token: dict = Depends(verify_firebase_token)
):

    try:

        session_data = fetch_session_data(
            payload.session_id,
            decoded_token
        )

        results = generate_survey_summary(session_data)

        return {
            "status": "success",
            "message": "Live session feedback summary completed",
            "session_id": session_data["session_id"],
            "results": results
        }

    except Exception as error:
        handle_analysis_error(error)

# ==========================================
# 10. ENGAGEMENT ANALYSIS ENDPOINT
# ==========================================

@app.post("/ai/analyze-engagement")
def analyze_engagement_api(
    payload: SessionAnalysisRequest,
    decoded_token: dict = Depends(verify_firebase_token)
):

    try:

        session_data = fetch_session_data(
            payload.session_id,
            decoded_token
        )

        results = analyze_engagement(session_data)

        return {
            "status": "success",
            "message": "Live session engagement analysis completed",
            "session_id": session_data["session_id"],
            "total_participants": len(
                results["participants"]
            ),
            "clustering_applied": results["clustering_applied"],
            "silhouette_score": results["silhouette_score"],
            "results": results["participants"]
        }

    except Exception as error:
        handle_analysis_error(error)

# ==========================================
# 11. API INFORMATION
# ==========================================

@app.get("/api-info")
def api_info():

    return {
        "project": "Askly",
        "version": "2.2.0",

        "available_features": [
            "Live Session Survey Analysis (TF-IDF + K-Means)",
            "Live Session Feedback Summary (extractive)",
            "Live Session Engagement Intelligence"
        ],

        "security": [
            "Firebase ID Token Verification",
            "Firestore Session Ownership Verification",
            "Server-side Questions and Votes Retrieval",
            "Browser-submitted Analysis Data Not Trusted"
        ],

        "request_body": "Selected session ID only",

        "documentation": "/docs"
    }
