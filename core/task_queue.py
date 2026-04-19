"""Task Queue - Queue system for parallel tasks."""
import asyncio
import uuid
from typing import Dict, List, Optional, Callable, Any
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
import logging

logger = logging.getLogger(__name__)


class TaskPriority(Enum):
    """Task priority levels."""
    CRITICAL = 0
    HIGH = 1
    NORMAL = 2
    LOW = 3


class TaskStatus(Enum):
    """Task status states."""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass
class Task:
    """Represents a queued task."""
    id: str
    name: str
    func: Callable
    args: tuple = field(default_factory=tuple)
    kwargs: Dict[str, Any] = field(default_factory=dict)
    priority: TaskPriority = TaskPriority.NORMAL
    status: TaskStatus = TaskStatus.PENDING
    agent_id: Optional[str] = None
    created_at: datetime = field(default_factory=datetime.now)
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    result: Any = None
    error: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def __lt__(self, other: 'Task') -> bool:
        # For priority queue ordering (lower priority value = higher priority)
        return self.priority.value < other.priority.value


class TaskQueue:
    """Priority queue system for parallel task execution."""
    
    def __init__(self, max_concurrent: int = 3):
        self.max_concurrent = max_concurrent
        self.tasks: Dict[str, Task] = {}
        self._queue: asyncio.PriorityQueue = asyncio.PriorityQueue()
        self._running: Dict[str, asyncio.Task] = {}
        self._semaphore = asyncio.Semaphore(max_concurrent)
        self._lock = asyncio.Lock()
        self._worker_task: Optional[asyncio.Task] = None
        self._shutdown = False
    
    async def start(self):
        """Start the queue worker."""
        if self._worker_task is None or self._worker_task.done():
            self._shutdown = False
            self._worker_task = asyncio.create_task(self._worker())
            logger.info("Task queue started")
    
    async def stop(self):
        """Stop the queue worker."""
        self._shutdown = True
        
        # Cancel all running tasks
        for task in self._running.values():
            task.cancel()
        
        if self._worker_task:
            self._worker_task.cancel()
            try:
                await self._worker_task
            except asyncio.CancelledError:
                pass
        
        logger.info("Task queue stopped")
    
    async def submit(
        self,
        name: str,
        func: Callable,
        args: tuple = (),
        kwargs: Optional[Dict] = None,
        priority: TaskPriority = TaskPriority.NORMAL,
        agent_id: Optional[str] = None,
        metadata: Optional[Dict] = None
    ) -> Task:
        """Submit a task to the queue."""
        task_id = str(uuid.uuid4())[:8]
        task = Task(
            id=task_id,
            name=name,
            func=func,
            args=args,
            kwargs=kwargs or {},
            priority=priority,
            agent_id=agent_id,
            metadata=metadata or {}
        )
        
        self.tasks[task_id] = task
        await self._queue.put(task)
        logger.info(f"Submitted task {task_id}: {name}")
        return task
    
    async def _worker(self):
        """Main worker loop processing tasks."""
        while not self._shutdown:
            try:
                # Wait for a task with timeout to check shutdown
                task = await asyncio.wait_for(
                    self._queue.get(), 
                    timeout=1.0
                )
            except asyncio.TimeoutError:
                continue
            except asyncio.CancelledError:
                break
            
            async with self._semaphore:
                if self._shutdown:
                    break
                await self._execute_task(task)
    
    async def _execute_task(self, task: Task):
        """Execute a single task."""
        task.status = TaskStatus.RUNNING
        task.started_at = datetime.now()
        
        logger.info(f"Executing task {task.id}: {task.name}")
        
        try:
            # Run the task function
            if asyncio.iscoroutinefunction(task.func):
                result = await task.func(*task.args, **task.kwargs)
            else:
                result = task.func(*task.args, **task.kwargs)
            
            task.result = result
            task.status = TaskStatus.COMPLETED
            logger.info(f"Task {task.id} completed successfully")
            
        except Exception as e:
            task.error = str(e)
            task.status = TaskStatus.FAILED
            logger.error(f"Task {task.id} failed: {e}")
        
        finally:
            task.completed_at = datetime.now()
    
    async def get_task(self, task_id: str) -> Optional[Task]:
        """Get a task by ID."""
        return self.tasks.get(task_id)
    
    async def cancel_task(self, task_id: str) -> bool:
        """Cancel a pending task."""
        task = self.tasks.get(task_id)
        if not task or task.status != TaskStatus.PENDING:
            return False
        
        task.status = TaskStatus.CANCELLED
        logger.info(f"Cancelled task {task_id}")
        return True
    
    async def list_tasks(
        self,
        status: Optional[TaskStatus] = None,
        agent_id: Optional[str] = None
    ) -> List[Task]:
        """List tasks with optional filters."""
        tasks = list(self.tasks.values())
        if status:
            tasks = [t for t in tasks if t.status == status]
        if agent_id:
            tasks = [t for t in tasks if t.agent_id == agent_id]
        return tasks
    
    async def get_stats(self) -> Dict[str, Any]:
        """Get queue statistics."""
        by_status = {}
        for task in self.tasks.values():
            by_status[task.status.value] = by_status.get(task.status.value, 0) + 1
        
        return {
            "total": len(self.tasks),
            "pending": by_status.get("pending", 0),
            "running": by_status.get("running", 0),
            "completed": by_status.get("completed", 0),
            "failed": by_status.get("failed", 0),
            "max_concurrent": self.max_concurrent,
            "current_running": len(self._running)
        }
    
    async def wait_for_task(self, task_id: str, timeout: Optional[float] = None) -> Optional[Task]:
        """Wait for a task to complete."""
        task = self.tasks.get(task_id)
        if not task:
            return None
        
        start_time = datetime.now()
        while task.status in (TaskStatus.PENDING, TaskStatus.RUNNING):
            if timeout and (datetime.now() - start_time).total_seconds() > timeout:
                return None
            await asyncio.sleep(0.1)
        
        return task
    
    async def clear_completed(self, max_age_seconds: Optional[float] = None) -> int:
        """Clear completed/failed/cancelled tasks."""
        to_remove = []
        now = datetime.now()
        
        for task_id, task in self.tasks.items():
            if task.status in (TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.CANCELLED):
                if max_age_seconds and task.completed_at:
                    age = (now - task.completed_at).total_seconds()
                    if age > max_age_seconds:
                        to_remove.append(task_id)
                else:
                    to_remove.append(task_id)
        
        for task_id in to_remove:
            self.tasks.pop(task_id, None)
        
        logger.info(f"Cleared {len(to_remove)} completed tasks")
        return len(to_remove)
