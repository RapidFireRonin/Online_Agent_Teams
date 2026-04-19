"""Browse Agent Engine - Multi-agent browser automation system."""

__version__ = "1.0.0"
__author__ = "Browse Agent Team"

from core.agent_manager import AgentManager, AgentInstance
from core.profile_manager import ProfileManager
from core.browser_pool import BrowserPool, BrowserInstance, BrowserState
from core.task_queue import TaskQueue, Task, TaskPriority, TaskStatus
from models.profile import AgentProfile, BrowserSettings, BehaviorRules
from models.database import AgentDatabase

__all__ = [
    "AgentManager",
    "AgentInstance", 
    "ProfileManager",
    "BrowserPool",
    "BrowserInstance",
    "BrowserState",
    "TaskQueue",
    "Task",
    "TaskPriority",
    "TaskStatus",
    "AgentProfile",
    "BrowserSettings",
    "BehaviorRules",
    "AgentDatabase",
]
