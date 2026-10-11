# __init__.py
"""
Task Decomposition Engine.

Converts high-level user goals into executable task graphs.

Responsibilities:
- Intent parsing
- Task decomposition
- Dependency graph generation
- Validation
- Optimization
- Complexity estimation
"""

from .models import (
    Goal,
    TaskNode,
    TaskGraph,
    TaskStatus,
    TaskPriority,
)

__all__ = [
    "Goal",
    "TaskNode",
    "TaskGraph",
    "TaskStatus",
    "TaskPriority",
]