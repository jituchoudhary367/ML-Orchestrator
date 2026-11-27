"""
Knowledge Service — embeds completed runs into Qdrant for RAG-enhanced planning.
"""
import hashlib
import logging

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
            from qdrant_client.models import Distance, VectorParams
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

    def find_similar_runs(
        self,
        objective: str,
        top_k: int = 5,
        workflow_id: str | None = None,
        current_project_id: str | None = None,
        allowed_project_ids: list[str] | None = None,
    ) -> list[dict]:
        """Query Qdrant for past runs similar to the given objective with tenant scoping & evidence grounding."""
        client = self._get_client()
        embedder = self._get_embedder()
        if not client or not embedder:
            return []

        try:
            vector = embedder.encode(objective).tolist()
            query_filter = None
            if allowed_project_ids is not None:
                if not allowed_project_ids:
                    return []
                from qdrant_client.models import FieldCondition, Filter, MatchAny
                query_filter = Filter(
                    must=[FieldCondition(key="project_id", match=MatchAny(any=allowed_project_ids))]
                )
            results = client.search(
                collection_name=self.COLLECTION,
                query_vector=vector,
                query_filter=query_filter,
                limit=top_k,
                score_threshold=0.5,
            )
            runs = []
            for r in results:
                payload = r.payload or {}
                pid = payload.get("project_id")
                if allowed_project_ids is not None and pid not in allowed_project_ids:
                    continue
                from app.llm.client import sanitize_untrusted_text
                run_dict = {
                    "project_id": pid,
                    "objective": sanitize_untrusted_text(payload.get("objective"), max_len=500),
                    "best_model_name": sanitize_untrusted_text(payload.get("best_model_name"), max_len=120),
                    "best_model_score": payload.get("best_model_score"),
                    "similarity_score": r.score,
                    "evidence_type": "rag_reference",
                    "source_type": "qdrant",
                }

                # Register as RAG evidence if workflow context is provided
                if workflow_id and current_project_id:
                    try:
                        from app.evidence.registry import default_evidence_registry
                        from app.evidence.schemas import EvidenceRecord
                        from app.evidence.types import EvidenceType, SourceType, VerificationOutcome

                        ev = EvidenceRecord(
                            evidence_type=EvidenceType.RAG_REFERENCE,
                            source_type=SourceType.QDRANT,
                            source_identifier="ml_orchestrator_runs",
                            workflow_id=workflow_id,
                            project_id=current_project_id,
                            agent_id="planner",
                            execution_id=f"rag_exec_{workflow_id[:8]}",
                            verification_status=VerificationOutcome.VERIFIED,
                            metadata={"similarity_score": r.score, "past_project_id": payload.get("project_id")},
                            payload_summary=run_dict,
                        )
                        default_evidence_registry.register_evidence(ev)
                        run_dict["evidence_id"] = ev.evidence_id
                    except Exception as reg_err:
                        logger.debug(f"Failed to register RAG evidence in registry: {reg_err}")

                runs.append(run_dict)
            return runs
        except Exception as e:
            logger.warning(f"[KnowledgeService] Similarity search failed: {e}")
            return []
