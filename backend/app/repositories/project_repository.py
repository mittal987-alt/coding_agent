from __future__ import annotations

from typing import Sequence
from uuid import UUID
from sqlalchemy.orm import Session
from sqlalchemy import or_

from app.models.project import Project
from app.repositories.base import BaseRepository


class ProjectRepository(BaseRepository[Project]):
    """
    Repository for project persistence.
    """

    def __init__(self, db: Session) -> None:
        super().__init__(db=db, model=Project)

    def get_by_id(self, project_id: UUID | str) -> Project | None:
        try:
            project_uuid = project_id if isinstance(project_id, UUID) else UUID(project_id)
        except ValueError:
            return None
        return self.get(project_uuid)

    def search(self, query: str, limit: int = 20) -> Sequence[Project]:
        return (
            self.db.query(Project)
            .filter(
                or_(
                    Project.name.ilike(f"%{query}%"),
                    Project.description.ilike(f"%{query}%"),
                )
            )
            .limit(limit)
            .all()
        )