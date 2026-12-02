"""Central registry importing all ORM models so SQLAlchemy/Alembic sees every table."""

from app.modules.applications.models import Application
from app.modules.cv_parser.models import CVDocument, CVProfile, ProfileSkill, Skill
from app.modules.job_parser.models import Job, JobSkill
from app.modules.job_sources.models import JobSource, UserSource
from app.modules.matching.models import JobMatch
from app.modules.notifications.models import Notification
from app.modules.saved_jobs.models import SavedJob
from app.modules.users.models import AuditLog, Invitation, PlatformSetting, User

__all__ = [
    "Application",
    "AuditLog",
    "CVDocument",
    "CVProfile",
    "Invitation",
    "Job",
    "JobMatch",
    "JobSkill",
    "JobSource",
    "Notification",
    "PlatformSetting",
    "ProfileSkill",
    "SavedJob",
    "Skill",
    "User",
    "UserSource",
]
