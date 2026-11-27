"""
End-to-End Lineage and Provenance Tracking Engine.

Connects and tracks relationships between:
- Original datasets and dataset versions
- Cleaning transformations and preprocessors
- Feature engineering sets and selected features
- Model training configurations, MLflow runs, and model checkpoints
- Evaluation reports, SHAP metrics, and quality gates
- Deployment artifacts and monitoring drift runs
"""
from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.database.models.evidence import ProvenanceEdgeModel
from app.evidence.schemas import ProvenanceEdge

logger = logging.getLogger("ml_orchestrator.evidence.provenance")


class ProvenanceTracker:
    """
    Manages the directed acyclic graph of artifact and execution provenance.
    """

    def __init__(self, db: Session | None = None):
        self.db = db
        self._edges_by_id: dict[str, ProvenanceEdge] = {}
        self._outgoing_edges: dict[str, list[str]] = {}  # source_id -> list[edge_id]
        self._incoming_edges: dict[str, list[str]] = {}  # target_id -> list[edge_id]
        self._workflow_edges: dict[str, list[str]] = {}  # workflow_id -> list[edge_id]

    def record_edge(
        self,
        *,
        workflow_id: str,
        project_id: str,
        source_node_type: str,
        source_node_id: str,
        target_node_type: str,
        target_node_id: str,
        relationship_type: str,
        metadata: dict[str, Any] | None = None,
        persist: bool = True,
    ) -> ProvenanceEdge:
        """Record a directed provenance relationship."""
        edge = ProvenanceEdge(
            edge_id=f"edge_{uuid.uuid4().hex[:16]}",
            workflow_id=workflow_id,
            project_id=project_id,
            source_node_type=source_node_type,
            source_node_id=source_node_id,
            target_node_type=target_node_type,
            target_node_id=target_node_id,
            relationship_type=relationship_type,
            metadata=metadata or {},
            created_at=datetime.now(timezone.utc),
        )

        self._edges_by_id[edge.edge_id] = edge
        self._outgoing_edges.setdefault(source_node_id, []).append(edge.edge_id)
        self._incoming_edges.setdefault(target_node_id, []).append(edge.edge_id)
        self._workflow_edges.setdefault(workflow_id, []).append(edge.edge_id)

        if persist and self.db is not None:
            try:
                db_model = ProvenanceEdgeModel(
                    edge_id=edge.edge_id,
                    workflow_id=edge.workflow_id,
                    project_id=edge.project_id,
                    source_node_type=edge.source_node_type,
                    source_node_id=edge.source_node_id,
                    target_node_type=edge.target_node_type,
                    target_node_id=edge.target_node_id,
                    relationship_type=edge.relationship_type,
                    metadata_json=json.dumps(edge.metadata) if edge.metadata else None,
                    created_at=edge.created_at,
                )
                self.db.add(db_model)
                self.db.flush()
            except Exception as exc:
                logger.warning(f"Failed to persist ProvenanceEdge to DB: {exc}")

        return edge

    def get_upstream_lineage(self, target_node_id: str, depth: int = 10) -> list[ProvenanceEdge]:
        """Traverse incoming edges backwards to find all ancestor nodes up to depth."""
        visited: set[str] = set()
        result: list[ProvenanceEdge] = []
        queue = [target_node_id]

        current_depth = 0
        while queue and current_depth < depth:
            next_queue = []
            for node in queue:
                edge_ids = self._incoming_edges.get(node, [])
                for e_id in edge_ids:
                    if e_id not in visited:
                        visited.add(e_id)
                        edge = self._edges_by_id.get(e_id)
                        if edge:
                            result.append(edge)
                            next_queue.append(edge.source_node_id)
            queue = next_queue
            current_depth += 1

        return result

    def get_downstream_lineage(self, source_node_id: str, depth: int = 10) -> list[ProvenanceEdge]:
        """Traverse outgoing edges forwards to find all descendant nodes up to depth."""
        visited: set[str] = set()
        result: list[ProvenanceEdge] = []
        queue = [source_node_id]

        current_depth = 0
        while queue and current_depth < depth:
            next_queue = []
            for node in queue:
                edge_ids = self._outgoing_edges.get(node, [])
                for e_id in edge_ids:
                    if e_id not in visited:
                        visited.add(e_id)
                        edge = self._edges_by_id.get(e_id)
                        if edge:
                            result.append(edge)
                            next_queue.append(edge.target_node_id)
            queue = next_queue
            current_depth += 1

        return result

    def get_lineage_graph(self, workflow_id: str) -> dict[str, Any]:
        """Export the full provenance graph for a workflow."""
        edge_ids = self._workflow_edges.get(workflow_id, [])
        edges = [self._edges_by_id[eid] for eid in edge_ids if eid in self._edges_by_id]

        nodes: dict[str, dict[str, Any]] = {}
        serialized_edges = []

        for e in edges:
            nodes[e.source_node_id] = {"id": e.source_node_id, "type": e.source_node_type}
            nodes[e.target_node_id] = {"id": e.target_node_id, "type": e.target_node_type}
            serialized_edges.append({
                "edge_id": e.edge_id,
                "source": e.source_node_id,
                "target": e.target_node_id,
                "relationship": e.relationship_type,
                "metadata": e.metadata,
                "created_at": e.created_at.isoformat(),
            })

        return {
            "workflow_id": workflow_id,
            "nodes": list(nodes.values()),
            "edges": serialized_edges,
        }


default_provenance_tracker = ProvenanceTracker()
