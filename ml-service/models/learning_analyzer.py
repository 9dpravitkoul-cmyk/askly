from typing import Any, Dict, List, Optional

import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import StandardScaler


def _build_participant_data(session_data: Dict[str, Any]) -> pd.DataFrame:
    """
    Build participation metrics from the votes in one selected Askly session.

    A participant is counted if they submitted at least one valid vote.
    Participants who joined but never voted cannot be identified from the
    session's votes collection alone.
    """
    questions = session_data.get("questions") or []
    votes = session_data.get("votes") or []

    question_ids = {
        str(question.get("id"))
        for question in questions
        if question.get("id") is not None
    }
    total_questions = len(question_ids)

    if total_questions == 0:
        raise ValueError("This session has no valid questions to analyse.")

    participant_questions: Dict[str, set] = {}
    participant_vote_counts: Dict[str, int] = {}

    for vote in votes:
        participant_uid = vote.get("participantUid")
        question_id = vote.get("questionId")

        if participant_uid is None or question_id is None:
            continue

        participant_uid = str(participant_uid)
        question_id = str(question_id)

        # Only count votes belonging to questions in the selected session.
        if question_id not in question_ids:
            continue

        participant_questions.setdefault(participant_uid, set()).add(question_id)
        participant_vote_counts[participant_uid] = (
            participant_vote_counts.get(participant_uid, 0) + 1
        )

    rows: List[Dict[str, Any]] = []

    for index, (participant_uid, attempted_questions) in enumerate(
        participant_questions.items(), start=1
    ):
        questions_attempted = len(attempted_questions)
        participation_rate = (questions_attempted / total_questions) * 100

        rows.append(
            {
                # Do not expose Firebase UIDs in the dashboard or exported data.
                "participant_id": f"Participant {index}",
                "total_questions": total_questions,
                "questions_attempted": questions_attempted,
                "participation_rate": round(participation_rate, 2),
                "total_votes": participant_vote_counts.get(participant_uid, 0),
                "engagement_score": round(participation_rate / 100, 3),
            }
        )

    return pd.DataFrame(rows)


def _assign_engagement_categories(
    dataframe: pd.DataFrame,
) -> pd.DataFrame:
    """Assign understandable participation bands."""
    if dataframe.empty:
        dataframe["engagement_category"] = []
        return dataframe

    def category(rate: float) -> str:
        if rate >= 75:
            return "Highly Engaged"
        if rate >= 40:
            return "Moderately Engaged"
        return "Low Engagement"

    dataframe["engagement_category"] = dataframe["participation_rate"].apply(
        category
    )
    return dataframe


def analyze_engagement(session_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Analyse participant activity for a single live Firestore session.

    Clustering uses participation rate only. It does not evaluate correctness,
    academic knowledge, intelligence, response speed, or active-session time.
    """
    if not isinstance(session_data, dict):
        raise ValueError("Session data must be supplied as a dictionary.")

    dataframe = _build_participant_data(session_data)

    if dataframe.empty:
        return {
            "participants": [],
            "clustering_applied": False,
            "silhouette_score": None,
            "note": "No participants with valid votes were found in this session.",
        }

    dataframe = _assign_engagement_categories(dataframe)

    rates = dataframe[["participation_rate"]].astype(float)
    distinct_rates = rates["participation_rate"].nunique()
    participant_count = len(dataframe)

    clustering_applied = False
    best_silhouette: Optional[float] = None

    # K-Means needs at least 3 samples for a meaningful silhouette score,
    # and at least two distinct participation-rate values.
    if participant_count >= 3 and distinct_rates >= 2:
        scaled_rates = StandardScaler().fit_transform(rates)

        max_clusters = min(5, participant_count - 1, distinct_rates)
        best_k: Optional[int] = None

        for k in range(2, max_clusters + 1):
            model = KMeans(n_clusters=k, random_state=42, n_init=10)
            labels = model.fit_predict(scaled_rates)

            # Silhouette is undefined if every sample is assigned to one cluster
            # or every sample becomes its own cluster.
            if len(set(labels)) < 2 or len(set(labels)) >= participant_count:
                continue

            score = float(silhouette_score(scaled_rates, labels))
            if best_silhouette is None or score > best_silhouette:
                best_silhouette = score
                best_k = k

        if best_k is not None:
            final_model = KMeans(
                n_clusters=best_k,
                random_state=42,
                n_init=10,
            )
            dataframe["cluster"] = final_model.fit_predict(scaled_rates).astype(int)
            clustering_applied = True

    if not clustering_applied:
        dataframe["cluster"] = -1

    # Keep the output predictable for the frontend and CSV export.
    output_columns = [
        "participant_id",
        "total_questions",
        "questions_attempted",
        "participation_rate",
        "total_votes",
        "engagement_score",
        "engagement_category",
        "cluster",
    ]

    participants = dataframe[output_columns].to_dict(orient="records")

    note = (
        "Participants are grouped using question participation only."
        if clustering_applied
        else (
            "There is not enough varied participant data for K-Means clustering. "
            "Engagement categories are based on participation-rate thresholds."
        )
    )

    # Save a local CSV for inspection; the API response remains the source
    # used by the Askly dashboard.
    try:
        output_dir = __import__("pathlib").Path(__file__).resolve().parent.parent / "datasets"
        output_dir.mkdir(parents=True, exist_ok=True)
        dataframe[output_columns].to_csv(
            output_dir / "engagement_analysis.csv",
            index=False,
        )
    except OSError:
        # CSV export should not prevent the API from returning valid analysis.
        pass

    return {
        "participants": participants,
        "clustering_applied": clustering_applied,
        "silhouette_score": (
            round(best_silhouette, 4)
            if best_silhouette is not None
            else None
        ),
        "note": note,
    }
