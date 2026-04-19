"""Agent Card - Individual agent status widget."""
from typing import Dict, Optional, Any
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
import asyncio


class AgentStatusColor(Enum):
    """Status colors for agent visualization."""
    IDLE = "gray"
    RUNNING = "green"
    PAUSED = "yellow"
    ERROR = "red"
    STOPPED = "dark_gray"


@dataclass
class AgentCardData:
    """Data for agent card display."""
    id: str
    name: str
    profile_id: str
    status: str = "idle"
    status_color: str = "gray"
    current_task: Optional[str] = None
    task_progress: float = 0.0
    browser_id: Optional[str] = None
    uptime_seconds: int = 0
    tasks_completed: int = 0
    last_action: str = ""
    last_action_time: Optional[datetime] = None
    error_message: Optional[str] = None
    
    @classmethod
    def from_agent_instance(cls, agent, **kwargs) -> 'AgentCardData':
        """Create card data from agent instance."""
        status_color = cls._get_status_color(agent.status)
        
        return cls(
            id=agent.id,
            name=agent.name,
            profile_id=agent.profile_id,
            status=agent.status,
            status_color=status_color,
            current_task=agent.current_task,
            **kwargs
        )
    
    @staticmethod
    def _get_status_color(status: str) -> str:
        """Get color for status."""
        color_map = {
            "idle": "gray",
            "running": "green",
            "paused": "yellow",
            "error": "red",
            "stopped": "dark_gray"
        }
        return color_map.get(status, "gray")


class AgentCard:
    """Widget for displaying individual agent status."""
    
    STATUS_ICONS = {
        "idle": "○",
        "running": "▶",
        "paused": "⏸",
        "error": "✗",
        "stopped": "■"
    }
    
    def __init__(self, agent_id: str, agent_manager=None, task_queue=None, browser_pool=None):
        self.agent_id = agent_id
        self.agent_manager = agent_manager
        self.task_queue = task_queue
        self.browser_pool = browser_pool
        self._update_callbacks = []
        self._data: Optional[AgentCardData] = None
    
    def on_update(self, callback):
        """Register update callback."""
        self._update_callbacks.append(callback)
    
    async def refresh(self):
        """Refresh agent card data."""
        if not self.agent_manager:
            return
        
        agent = await self.agent_manager.get_agent(self.agent_id)
        if not agent:
            self._data = None
            return
        
        # Get additional data
        kwargs = {}
        
        # Browser info
        if self.browser_pool:
            browser = await self.browser_pool.get_agent_browser(self.agent_id)
            if browser:
                kwargs['browser_id'] = browser.id
        
        # Task stats
        if self.task_queue:
            tasks = await self.task_queue.list_tasks(agent_id=self.agent_id)
            completed = len([t for t in tasks if t.status.value == "completed"])
            kwargs['tasks_completed'] = completed
            
            # Current running task
            running = [t for t in tasks if t.status.value == "running"]
            if running:
                kwargs['current_task'] = running[0].name
        
        # Calculate uptime
        if agent.created_at:
            uptime = int((datetime.now() - agent.created_at).total_seconds())
            kwargs['uptime_seconds'] = uptime
        
        self._data = AgentCardData.from_agent_instance(agent, **kwargs)
        
        # Notify callbacks
        for callback in self._update_callbacks:
            if asyncio.iscoroutinefunction(callback):
                await callback(self._data)
            else:
                callback(self._data)
    
    def get_data(self) -> Optional[AgentCardData]:
        """Get current card data."""
        return self._data
    
    def render_text(self, compact: bool = False) -> str:
        """Render agent card as text."""
        if not self._data:
            return f"[Agent {self.agent_id}: Not Found]"
        
        data = self._data
        icon = self.STATUS_ICONS.get(data.status, "?")
        
        if compact:
            # Compact single-line view
            task_info = f" | Task: {data.current_task}" if data.current_task else ""
            return f"{icon} {data.name} ({data.status}){task_info}"
        
        # Full card view
        lines = [
            f"┌─ Agent: {data.name} [{data.id}]",
            f"│ Status: {icon} {data.status.upper()}",
            f"│ Profile: {data.profile_id}",
        ]
        
        if data.current_task:
            progress_pct = int(data.task_progress * 100)
            bar = "█" * (progress_pct // 10) + "░" * (10 - progress_pct // 10)
            lines.append(f"│ Task: {data.current_task} [{bar}] {progress_pct}%")
        
        if data.browser_id:
            lines.append(f"│ Browser: {data.browser_id}")
        
        # Stats
        uptime_str = self._format_uptime(data.uptime_seconds)
        lines.append(f"│ Uptime: {uptime_str} | Completed: {data.tasks_completed}")
        
        if data.last_action:
            lines.append(f"│ Last: {data.last_action}")
        
        if data.error_message:
            lines.append(f"│ Error: {data.error_message}")
        
        lines.append("└")
        
        return "\n".join(lines)
    
    @staticmethod
    def _format_uptime(seconds: int) -> str:
        """Format uptime seconds to readable string."""
        if seconds < 60:
            return f"{seconds}s"
        elif seconds < 3600:
            return f"{seconds // 60}m {seconds % 60}s"
        else:
            hours = seconds // 3600
            minutes = (seconds % 3600) // 60
            return f"{hours}h {minutes}m"
    
    def render_html(self) -> str:
        """Render agent card as HTML."""
        if not self._data:
            return f'<div class="agent-card error">Agent {self.agent_id} not found</div>'
        
        data = self._data
        icon = self.STATUS_ICONS.get(data.status, "?")
        
        html = f'''
        <div class="agent-card {data.status}">
            <div class="agent-header">
                <span class="status-icon">{icon}</span>
                <span class="agent-name">{data.name}</span>
                <span class="agent-id">[{data.id}]</span>
            </div>
            <div class="agent-status">{data.status.upper()}</div>
            <div class="agent-profile">Profile: {data.profile_id}</div>
        '''
        
        if data.current_task:
            progress_pct = int(data.task_progress * 100)
            html += f'''
            <div class="agent-task">
                <div class="task-name">{data.current_task}</div>
                <div class="progress-bar">
                    <div class="progress-fill" style="width: {progress_pct}%"></div>
                </div>
                <div class="progress-text">{progress_pct}%</div>
            </div>
            '''
        
        uptime_str = self._format_uptime(data.uptime_seconds)
        html += f'''
            <div class="agent-stats">
                <span>Uptime: {uptime_str}</span>
                <span>Completed: {data.tasks_completed}</span>
            </div>
        </div>
        '''
        
        return html
    
    def get_available_actions(self) -> Dict[str, bool]:
        """Get available actions based on current status."""
        if not self._data:
            return {}
        
        status = self._data.status
        
        return {
            "start": status == "idle",
            "pause": status == "running",
            "resume": status == "paused",
            "stop": status in ["idle", "running", "paused"],
            "remove": status in ["idle", "stopped", "error"],
            "restart": status == "error"
        }
    
    async def execute_action(self, action: str) -> Dict[str, Any]:
        """Execute an action on the agent."""
        if not self.agent_manager:
            return {"success": False, "error": "No agent manager available"}
        
        try:
            if action == "pause":
                success = await self.agent_manager.pause_agent(self.agent_id)
                return {"success": success, "message": "Paused" if success else "Failed to pause"}
            
            elif action == "resume":
                success = await self.agent_manager.resume_agent(self.agent_id)
                return {"success": success, "message": "Resumed" if success else "Failed to resume"}
            
            elif action == "stop":
                success = await self.agent_manager.stop_agent(self.agent_id)
                return {"success": success, "message": "Stopped" if success else "Failed to stop"}
            
            elif action == "remove":
                success = await self.agent_manager.remove_agent(self.agent_id)
                return {"success": success, "message": "Removed" if success else "Failed to remove"}
            
            else:
                return {"success": False, "error": f"Unknown action: {action}"}
        
        except Exception as e:
            return {"success": False, "error": str(e)}


class AgentCardGrid:
    """Grid of agent cards."""
    
    def __init__(self, agent_manager=None, task_queue=None, browser_pool=None):
        self.agent_manager = agent_manager
        self.task_queue = task_queue
        self.browser_pool = browser_pool
        self.cards: Dict[str, AgentCard] = {}
    
    async def refresh_all(self):
        """Refresh all agent cards."""
        if not self.agent_manager:
            return
        
        # Get current agents
        agents = await self.agent_manager.list_agents()
        current_ids = {a.id for a in agents}
        
        # Remove cards for deleted agents
        for agent_id in list(self.cards.keys()):
            if agent_id not in current_ids:
                del self.cards[agent_id]
        
        # Add/update cards
        for agent in agents:
            if agent.id not in self.cards:
                self.cards[agent.id] = AgentCard(
                    agent.id,
                    self.agent_manager,
                    self.task_queue,
                    self.browser_pool
                )
        
        # Refresh all cards
        await asyncio.gather(
            *[card.refresh() for card in self.cards.values()],
            return_exceptions=True
        )
    
    def render_all_text(self, compact: bool = False) -> str:
        """Render all agent cards as text."""
        if not self.cards:
            return "No agents running."
        
        cards_text = []
        for card in self.cards.values():
            text = card.render_text(compact=compact)
            cards_text.append(text)
        
        if compact:
            return "\n".join(cards_text)
        else:
            return "\n\n".join(cards_text)
    
    def get_card(self, agent_id: str) -> Optional[AgentCard]:
        """Get a specific agent card."""
        return self.cards.get(agent_id)
