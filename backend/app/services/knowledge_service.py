"""
Knowledge Service — embeds completed runs into Qdrant for RAG-enhanced planning.
"""
import json
import logging
import hashlib
from typing import Optional

from sqlalchemy.orm import Session

from config import settings

logger = logging.getLogger(__name__)


class KnowledgeService:
    """
    Embeds pipeline run summaries into Qdrant and retrieves similar past runs
    to enhance the Planner Agent's context.
    Uses sentence-transformers for local embedding (no external API calls needed).
    """

    COLLECTION = "ml_orchestrator_runs"

    def _get_client(self):
        try:
            from qdrant_client import QdrantClient
            return QdrantClient(url=settings.QDRANT_URL, timeout=5)
        except Exception:
            return None

    def _get_embedder(self):
        try:
            from sentence_transformers import SentenceTransformer
            return SentenceTransformer("all-MiniLM-L6-v2")
        except Exception:
            return None

    def _ensure_collection(self, client):
        try:
            from qdrant_client.models import VectorParams, Distance
            collections = [c.name for c in client.get_collections().collections]
            if self.COLLECTION not in collections:
                client.create_collection(
                    collection_name=self.COLLECTION,
                    vectors_config=VectorParams(size=384, distance=Distance.COSINE),
                )
        except Exception as e:
            logger.warning(f"Qdrant collection ensure failed: {e}")

    def embed_run(self, project_id: str, state, db: Session):
        """Embed the completed pipeline run summary into Qdrant."""
        client = self._get_client()
        embedder = self._get_embedder()
        if not client or not embedder:
            logger.debug("Qdrant or sentence-transformers not available — skipping embedding")
            return

        try:
            self._ensure_collection(client)

            # Build a text summary to embed
            summary_text = (
                f"Objective: {state.objective}. "
                f"Problem type: {state.problem_type}. "
                f"Best model: {state.best_model_name}. "
                f"Score: {state.best_model_score}. "
                f"Features: {', '.join(state.selected_features[:10])}."
            )
            vector = embedder.encode(summary_text).tolist()

            payload = {
                "project_id": project_id,
                "objective": state.objective,
                "problem_type": state.problem_type,
                "best_model_name": state.best_model_name,
                "best_model_score": state.best_model_score,
                "metric_name": state.evaluation_report.get("primary_metric_name"),
                "summary": summary_text,
                "self_heal_count": len(state.error_log),
            }

            point_id = int(hashlib.md5(project_id.encode()).hexdigest(), 16) % (10 ** 9)

            from qdrant_client.models import PointStruct
            client.upsert(
                collection_name=self.COLLECTION,
                points=[PointStruct(id=point_id, vector=vector, payload=payload)],
            )
            logger.info(f"[KnowledgeService] Embedded run for project {project_id}")
        except Exception as e:
            logger.warning(f"[KnowledgeService] Embedding failed: {e}")

    def find_similar_runs(self, objective: str, top_k: int = 5) -> list[dict]:
        """Query Qdrant for past runs similar to the given objective."""
        client = self._get_client()
        embedder = self._get_embedder()
        if not client or not embedder:
            return []

        try:
            vector = embedder.encode(objective).tolist()
            results = client.search(
                collection_name=self.COLLECTION,
                query_vector=vector,
                limit=top_k,
                score_threshold=0.5,
            )
            return [
                {
                    "project_id": r.payload.get("project_id"),
                    "objective": r.payload.get("objective"),
                    "best_model_name": r.payload.get("best_model_name"),
                    "best_model_score": r.payload.get("best_model_score"),
                    "similarity_score": r.score,
                }
                for r in results
            ]
        except Exception as e:
            logger.warning(f"[KnowledgeService] Similarity search failed: {e}")
            return []
