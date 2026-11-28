import pandas as pd
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from sklearn.metrics.pairwise import cosine_similarity


BASE_DIR = Path(__file__).resolve().parents[1]
OUTPUT_PATH = BASE_DIR / "datasets" / "survey_summary.csv"


def generate_topic_name(keywords):
    keyword_text = " ".join(keywords).lower()

    topic_rules = {
        "Hands-on Learning": [
            "practical", "hands", "laboratory", "lab",
            "real", "projects", "project"
        ],
        "Teaching Improvements": [
            "teaching", "teachers", "explain",
            "concepts", "lectures", "examples", "methodology"
        ],
        "Programming Practice": [
            "coding", "programming", "assignments", "exercises"
        ],
        "Course Understanding": [
            "difficult", "hard", "understand", "slow", "fast", "clarity"
        ]
    }

    for topic, related_words in topic_rules.items():
        if any(word in keyword_text for word in related_words):
            return topic

    if keywords:
        return f"{keywords[0].title()} Feedback"
    return "General Feedback"


def extract_summary(responses, matrix, centroid):
    if len(responses) == 1:
        return responses[0]

    similarities = cosine_similarity(
        matrix,
        centroid.reshape(1, -1)
    ).flatten()
    return responses[int(similarities.argmax())]


def _get_word_cloud_responses(session_data):
    responses = []
    for vote in session_data.get("votes", []):
        if str(vote.get("type", "")).lower() == "wordcloud":
            response = vote.get("response")
            if response is not None and str(response).strip():
                responses.append(str(response).strip())
    return responses


def generate_survey_summary(session_data=None):
    if not session_data:
        raise ValueError("Live session data was not supplied.")

    responses = _get_word_cloud_responses(session_data)
    total = len(responses)

    if total < 3:
        raise ValueError(
            f"This session has {total} usable word-cloud text response(s). "
            "At least 3 are required for TF-IDF and K-Means topic extraction. "
            "Multiple-choice selections are not treated as text feedback."
        )

    print("\n========== ASKLY LIVE SESSION FEEDBACK SUMMARY ==========")
    print("Session:", session_data.get("session_id"))
    print("Total word-cloud responses:", total)

    vectorizer = TfidfVectorizer(
        stop_words="english",
        ngram_range=(1, 2),
        max_features=1000
    )
    X = vectorizer.fit_transform(responses)
    feature_names = vectorizer.get_feature_names_out()

    best_score = -1
    best_k = None
    max_k = min(6, total - 1)

    for k in range(2, max_k + 1):
        model = KMeans(n_clusters=k, random_state=42, n_init=10)
        labels = model.fit_predict(X)

        if len(set(labels)) < 2 or len(set(labels)) >= total:
            continue

        try:
            score = silhouette_score(X, labels)
        except ValueError:
            continue

        if score > best_score:
            best_score = score
            best_k = k

    if best_k is None:
        raise ValueError(
            "The text responses do not contain enough variation to create "
            "valid topic groups. Collect more varied word-cloud responses."
        )

    final_model = KMeans(n_clusters=best_k, random_state=42, n_init=10)
    labels = final_model.fit_predict(X)

    results = []
    for cluster_id in sorted(set(labels)):
        indices = [i for i, label in enumerate(labels) if label == cluster_id]
        cluster_responses = [responses[i] for i in indices]
        cluster_matrix = X[indices]
        response_count = len(cluster_responses)
        percentage = round(response_count / total * 100, 2)

        center = final_model.cluster_centers_[cluster_id]
        top_indices = center.argsort()[-8:][::-1]
        keywords = [
            str(feature_names[index])
            for index in top_indices
            if center[index] > 0
        ]

        topic_name = generate_topic_name(keywords)
        summary = extract_summary(cluster_responses, cluster_matrix, center)

        results.append({
            "topic_id": int(cluster_id + 1),
            "topic": topic_name,
            "response_count": int(response_count),
            "percentage": float(percentage),
            "keywords": keywords,
            "summary": str(summary),
            "representative_response": str(summary),
            "responses": [str(value) for value in cluster_responses]
        })

    output_df = pd.DataFrame([
        {
            "topic_id": item["topic_id"],
            "topic": item["topic"],
            "response_count": item["response_count"],
            "percentage": item["percentage"],
            "keywords": ", ".join(item["keywords"]),
            "summary": item["summary"]
        }
        for item in results
    ])

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    output_df.to_csv(OUTPUT_PATH, index=False)

    return {
        "total_responses": int(total),
        "number_of_topics": int(best_k),
        "silhouette_score": float(round(best_score, 4)),
        "topics": results,
        "source": "selected_firestore_session",
        "summary_type": "extractive"
    }


if __name__ == "__main__":
    print("Run feedback summary through the FastAPI endpoint with a live session payload.")
