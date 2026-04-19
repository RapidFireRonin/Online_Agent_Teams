"""Main Dashboard - Multi-agent monitoring UI."""
import asyncio
from typing import Dict, List, Optional, Any
from dataclasses import dataclass
from datetime import datetime
import logging

logger = logging.getLogger(__name__)


@dataclass
class DashboardMetrics:
    """Dashboard display metrics."""
    total_agents: int = 0
    active_agents: int = 0
    idle_agents: int = 0
    error_agents: int = 0
    total_tasks: int = 0
    pending_tasks: int = 0
    running_tasks: int = 0
    completed_tasks_24h: int = 0
    browsers_in_use: int = 0
    browsers_available: int = 0


class MainDashboard:
    """Multi-agent monitoring dashboard."""
    
    def __init__(
        self,
        agent_manager=None,
        task_queue=None,
        browser_pool=None,
        refresh_interval: float = 2.0
    ):
        self.agent_manager = agent_manager
        self.task_queue = task_queue
        self.browser_pool = browser_pool
        self.refresh_interval = refresh_interval
        self._running = False
        self._update_callbacks: List[callable] = []
        self._metrics = DashboardMetrics()
    
    def on_update(self, callback: callable):
        """Register a callback for dashboard updates."""
        self._update_callbacks.append(callback)
    
    async def start(self):
        """Start the dashboard monitoring loop."""
        self._running = True
        logger.info("Dashboard started")
        
        while self._running:
            await self._update_metrics()
            await self._notify_update()
            await asyncio.sleep(self.refresh_interval)
    
    def stop(self):
        """Stop the dashboard."""
        self._running = False
        logger.info("Dashboard stopped")
    
    async def _update_metrics(self):
        """Update dashboard metrics from all systems."""
        metrics = DashboardMetrics()
        
        # Agent metrics
        if self.agent_manager:
            agents = await self.agent_manager.list_agents()
            metrics.total_agents = len(agents)
            metrics.active_agents = len([a for a in agents if a.status == "running"])
            metrics.idle_agents = len([a for a in agents if a.status == "idle"])
            metrics.error_agents = len([a for a in agents if a.status == "error"])
        
        # Task metrics
        if self.task_queue:
            tasks = await self.task_queue.list_tasks()
            metrics.total_tasks = len(tasks)
            metrics.pending_tasks = len([t for t in tasks if t.status.value == "pending"])
            metrics.running_tasks = len([t for t in tasks if t.status.value == "running"])
        
        # Browser metrics
        if self.browser_pool:
            browsers = await self.browser_pool.list_browsers()
            metrics.browsers_in_use = len([b for b in browsers if b.state.value == "in_use"])
            metrics.browsers_available = len([b for b in browsers if b.state.value == "idle"])
        
        self._metrics = metrics
    
    async def _notify_update(self):
        """Notify all registered callbacks of update."""
        for callback in self._update_callbacks:
            try:
                if asyncio.iscoroutinefunction(callback):
                    await callback(self._metrics)
                else:
                    callback(self._metrics)
            except Exception as e:
                logger.error(f"Dashboard update callback error: {e}")
    
    def get_metrics(self) -> DashboardMetrics:
        """Get current metrics."""
        return self._metrics
    
    async def get_agent_details(self, agent_id: str) -> Optional[Dict[str, Any]]:
        """Get detailed information about an agent."""
        if not self.agent_manager:
            return None
        
        agent = await self.agent_manager.get_agent(agent_id)
        if not agent:
            return None
        
        # Get browser info
        browser_info = None
        if self.browser_pool:
            browser = await self.browser_pool.get_agent_browser(agent_id)
            if browser:
                browser_info = {
                    "id": browser.id,
                    "state": browser.state.value,
                    "page_count": browser.page_count
                }
        
        # Get task info
        tasks = []
        if self.task_queue:
            agent_tasks = await self.task_queue.list_tasks(agent_id=agent_id)
            tasks = [
                {
                    "id": t.id,
                    "name": t.name,
                    "status": t.status.value,
                    "priority": t.priority.value
                }
                for t in agent_tasks[-5:]  # Last 5 tasks
            ]
        
        return {
            "id": agent.id,
            "name": agent.name,
            "profile_id": agent.profile_id,
            "status": agent.status,
            "current_task": agent.current_task,
            "browser": browser_info,
            "tasks": tasks,
            "created_at": agent.created_at.isoformat() if agent.created_at else None,
            "last_active": agent.last_active.isoformat() if agent.last_active else None
        }
    
    async def get_recent_tasks(self, limit: int = 10) -> List[Dict[str, Any]]:
        """Get recent tasks across all agents."""
        if not self.task_queue:
            return []
        
        tasks = await self.task_queue.list_tasks()
        tasks = sorted(tasks, key=lambda t: t.created_at, reverse=True)[:limit]
        
        return [
            {
                "id": t.id,
                "name": t.name,
                "agent_id": t.agent_id,
                "status": t.status.value,
                "priority": t.priority.name,
                "created_at": t.created_at.isoformat() if t.created_at else None
            }
            for t in tasks
        ]
    
    async def get_system_status(self) -> Dict[str, Any]:
        """Get overall system status."""
        status = {
            "healthy": True,
            "components": {},
            "timestamp": datetime.now().isoformat()
        }
        
        # Check agent manager
        if self.agent_manager:
            try:
                count = await self.agent_manager.get_agent_count()
                status["components"]["agent_manager"] = {
                    "status": "ok",
                    "agents": count
                }
            except Exception as e:
                status["components"]["agent_manager"] = {
                    "status": "error",
                    "error": str(e)
                }
                status["healthy"] = False
        
        # Check task queue
        if self.task_queue:
            try:
                stats = await self.task_queue.get_stats()
                status["components"]["task_queue"] = {
                    "status": "ok",
                    "stats": stats
                }
            except Exception as e:
                status["components"]["task_queue"] = {
                    "status": "error",
                    "error": str(e)
                }
                status["healthy"] = False
        
        # Check browser pool
        if self.browser_pool:
            try:
                stats = await self.browser_pool.get_stats()
                status["components"]["browser_pool"] = {
                    "status": "ok",
                    "stats": stats
                }
            except Exception as e:
                status["components"]["browser_pool"] = {
                    "status": "error",
                    "error": str(e)
                }
                status["healthy"] = False
        
        return status
    
    async def execute_action(self, action: str, params: Dict[str, Any]) -> Dict[str, Any]:
        """Execute a dashboard action."""
        result = {"success": False, "message": ""}
        
        try:
            if action == "create_agent":
                if self.agent_manager:
                    agent = await self.agent_manager.create_agent(
                        profile_id=params.get("profile_id", "default"),
                        name=params.get("name")
                    )
                    result["success"] = True
                    result["message"] = f"Created agent {agent.id}"
                    result["agent_id"] = agent.id
            
            elif action == "pause_agent":
                if self.agent_manager:
                    success = await self.agent_manager.pause_agent(params["agent_id"])
                    result["success"] = success
                    result["message"] = "Agent paused" if success else "Failed to pause agent"
            
            elif action == "resume_agent":
                if self.agent_manager:
                    success = await self.agent_manager.resume_agent(params["agent_id"])
                    result["success"] = success
                    result["message"] = "Agent resumed" if success else "Failed to resume agent"
            
            elif action == "stop_agent":
                if self.agent_manager:
                    success = await self.agent_manager.stop_agent(params["agent_id"])
                    result["success"] = success
                    result["message"] = "Agent stopped" if success else "Failed to stop agent"
            
            elif action == "remove_agent":
                if self.agent_manager:
                    success = await self.agent_manager.remove_agent(params["agent_id"])
                    result["success"] = success
                    result["message"] = "Agent removed" if success else "Failed to remove agent"
            
            elif action == "cancel_task":
                if self.task_queue:
                    success = await self.task_queue.cancel_task(params["task_id"])
                    result["success"] = success
                    result["message"] = "Task cancelled" if success else "Failed to cancel task"
            
            else:
                result["message"] = f"Unknown action: {action}"
        
        except Exception as e:
            result["message"] = f"Error: {str(e)}"
            logger.error(f"Dashboard action {action} failed: {e}")
        
        return result


# Simple text-based dashboard renderer for terminal
def render_dashboard(metrics: DashboardMetrics) -> str:
    """Render dashboard metrics as text."""
    lines = [
        "=" * 50,
        "      BROWSE AGENT ENGINE - DASHBOARD",
        "=" * 50,
        "",
        f"  Agents: {metrics.total_agents} total | {metrics.active_agents} active | {metrics.idle_agents} idle | {metrics.error_agents} errors",
        f"  Tasks:  {metrics.total_tasks} total | {metrics.pending_tasks} pending | {metrics.running_tasks} running",
        f"  Browsers: {metrics.browsers_in_use} in use | {metrics.browsers_available} available",
        "",
        "=" * 50,
    ]
    return "\n".join(lines)
