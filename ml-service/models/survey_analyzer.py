import pandas as pd
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from sklearn.metrics.pairwise import cosine_similarity


BASE_DIR = Path(__file__).resolve().parents[1]
OUTPUT_PATH = BASE_DIR / "datasets" / "survey_analysis_results.csv"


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


def _get_word_cloud_responses(session_data):
    """Only free-text word-cloud answers are suitable for text clustering."""
    responses = []
    for vote in session_data.get("votes", []):
        vote_type = str(vote.get("type", "")).lower()
        response = vote.get("response")
        if vote_type == "wordcloud" and response is not None:
            cleaned = str(response).strip()
            if cleaned:
                responses.append(cleaned)
    return responses


def analyze_survey(session_data=None):
    if not session_data:
        raise ValueError("Live session data was not supplied.")

    responses = _get_word_cloud_responses(session_data)
    total = len(responses)

    if total < 3:
        raise ValueError(
            f"This session has {total} usable word-cloud text response(s). "
            "At least 3 are required for TF-IDF and K-Means survey clustering. "
            "Multiple-choice selections are not treated as text feedback."
        )

    print("\n========== ASKLY LIVE SESSION SURVEY ANALYSIS ==========")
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
            "The text responses do not contain enough variation to form "
            "valid clusters. Collect more varied word-cloud responses."
        )

    model = KMeans(n_clusters=best_k, random_state=42, n_init=10)
    labels = model.fit_predict(X)

    results_df = pd.DataFrame({
        "Response": responses,
        "Cluster": labels + 1
    })

    cluster_results = []
    topic_names = {}

    for cluster_id in sorted(results_df["Cluster"].unique()):
        group = results_df[results_df["Cluster"] == cluster_id]
        model_cluster_id = int(cluster_id) - 1
        indices = group.index.tolist()
        response_count = len(group)
        percentage = round(response_count / total * 100, 2)

        center = model.cluster_centers_[model_cluster_id]
        top_indices = center.argsort()[-5:][::-1]
        keywords = [
            str(feature_names[index])
            for index in top_indices
            if center[index] > 0
        ]

        topic = generate_topic_name(keywords)
        topic_names[int(cluster_id)] = topic

        cluster_vectors = X[indices]
        similarities = cosine_similarity(
            cluster_vectors,
            center.reshape(1, -1)
        ).flatten()
        representative_response = group.iloc[int(similarities.argmax())]["Response"]

        cluster_results.append({
            "cluster_id": int(cluster_id),
            "topic": topic,
            "response_count": int(response_count),
            "percentage": float(percentage),
            "keywords": keywords,
            "representative_response": str(representative_response),
            "responses": [str(value) for value in group["Response"].tolist()]
        })

    results_df["Topic"] = results_df["Cluster"].map(topic_names)
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    results_df.to_csv(OUTPUT_PATH, index=False)

    return {
        "total_responses": int(total),
        "number_of_clusters": int(best_k),
        "silhouette_score": float(round(best_score, 4)),
        "clusters": cluster_results,
        "source": "selected_firestore_session"
    }


if __name__ == "__main__":
    print("Run survey analysis through the FastAPI endpoint with a live session payload.")
