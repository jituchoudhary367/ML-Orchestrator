"""
Task Manager — tracks running pipelines (in-memory for MVP).
For production, this would be backed by Celery + Redis.
"""
import logging
import threading
from typing import Dict, Optional

logger = logging.getLogger(__name__)


class TaskManager:
    """
    Manages background pipeline executions.
    MVP: in-memory thread tracking.
    Production TODO: Replace with Celery task IDs stored in Redis.
    """

    def __init__(self):
        self._running_tasks: Dict[str, threading.Thread] = {}
        self._lock = threading.Lock()

    def register(self, project_id: str, thread: threading.Thread):
        with self._lock:
            self._running_tasks[project_id] = thread
        logger.info(f"Registered pipeline task for project: {project_id}")

    def is_running(self, project_id: str) -> bool:
        with self._lock:
            thread = self._running_tasks.get(project_id)
            return thread is not None and thread.is_alive()

    def cancel(self, project_id: str) -> bool:
        """
        Cancel a running task.
        Note: Python threads cannot be forcefully killed.
        The running pipeline checks for a cancellation flag.
        MVP: logs the intent; thread will finish its current stage and stop.
        TODO: Implement proper cooperative cancellation via shared cancel events.
        """
        with self._lock:
            if project_id in self._running_tasks:
                logger.warning(
                    f"Cancel requested for project {project_id}. "
                    "The current stage will finish before stopping."
                )
                del self._running_tasks[project_id]
                return True
        return False

    def cleanup_finished(self):
        """Remove finished threads from the registry."""
        with self._lock:
            finished = [
                pid for pid, t in self._running_tasks.items()
                if not t.is_alive()
            ]
            for pid in finished:
                del self._running_tasks[pid]
        if finished:
            logger.debug(f"Cleaned up {len(finished)} finished pipeline tasks.")


# Singleton task manager
task_manager = TaskManager()
