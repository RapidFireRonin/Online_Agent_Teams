"""Agent Manager - Manages multiple browser-use agents with Gemini LLM."""
import asyncio
import uuid
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, field
from datetime import datetime
import logging

try:
    from browser_use import Agent, Browser, BrowserConfig
    BROWSER_USE_AVAILABLE = True
except ImportError:
    BROWSER_USE_AVAILABLE = False
    Agent = None
    Browser = None
    BrowserConfig = None

try:
    from langchain_google_genai import ChatGoogleGenerativeAI
    LANGCHAIN_AVAILABLE = True
except ImportError:
    LANGCHAIN_AVAILABLE = False
    ChatGoogleGenerativeAI = None

from llm.gemini_config import get_llm, GeminiConfig

logger = logging.getLogger(__name__)


@dataclass
class AgentInstance:
    """Represents a running browser-use agent instance."""
    id: str
    profile_id: str
    name: str
    status: str = "idle"  # idle, running, paused, error
    task: Optional[str] = None
    current_task_description: Optional[str] = None
    created_at: datetime = field(default_factory=datetime.now)
    last_active: datetime = field(default_factory=datetime.now)
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    # browser-use components
    browser_agent: Optional[Agent] = None
    llm: Optional[ChatGoogleGenerativeAI] = None
    browser: Optional[Browser] = None
    
    # Results
    last_result: Optional[Any] = None
    last_error: Optional[str] = None


class AgentManager:
    """Manages multiple browser-use agents powered by Gemini."""
    
    def __init__(self, default_headless: bool = True, default_slow_mo: int = 0):
        self.agents: Dict[str, AgentInstance] = {}
        self._lock = asyncio.Lock()
        self.default_headless = default_headless
        self.default_slow_mo = default_slow_mo
    
    async def create_agent(
        self, 
        profile_id: str, 
        name: Optional[str] = None,
        task: Optional[str] = None,
        headless: Optional[bool] = None,
        slow_mo: Optional[int] = None,
        llm_model: Optional[str] = None,
        llm_temperature: Optional[float] = None,
        metadata: Optional[Dict] = None
    ) -> AgentInstance:
        """Create a new browser-use agent with Gemini LLM."""
        if not BROWSER_USE_AVAILABLE:
            raise ImportError(
                "browser-use is not installed. "
                "Install with: pip install browser-use>=0.1.40"
            )
        
        if not LANGCHAIN_AVAILABLE:
            raise ImportError(
                "langchain-google-genai is not installed. "
                "Install with: pip install langchain-google-genai>=2.0.0"
            )
        
        async with self._lock:
            agent_id = str(uuid.uuid4())[:8]
            
            # Create LLM with Gemini
            llm = get_llm(
                model=llm_model,
                temperature=llm_temperature
            )
            
            # Create browser configuration
            browser_config = BrowserConfig(
                headless=headless if headless is not None else self.default_headless,
                slow_mo=slow_mo if slow_mo is not None else self.default_slow_mo
            )
            
            # Create browser instance
            browser = Browser(config=browser_config)
            
            # Create browser-use agent
            browser_agent = None
            if task:
                browser_agent = Agent(
                    task=task,
                    llm=llm,
                    browser=browser
                )
            
            agent = AgentInstance(
                id=agent_id,
                profile_id=profile_id,
                name=name or f"Agent-{agent_id}",
                task=task,
                metadata=metadata or {},
                browser_agent=browser_agent,
                llm=llm,
                browser=browser
            )
            
            self.agents[agent_id] = agent
            logger.info(f"Created browser-use agent {agent_id} with Gemini LLM (profile: {profile_id})")
            return agent
    
    async def run_task(
        self,
        agent_id: str,
        task: str,
        max_steps: int = 100
    ) -> Any:
        """Run a task with the browser-use agent."""
        async with self._lock:
            agent = self.agents.get(agent_id)
            if not agent:
                raise ValueError(f"Agent {agent_id} not found")
            
            if not agent.browser_agent:
                # Create agent with new task
                agent.browser_agent = Agent(
                    task=task,
                    llm=agent.llm,
                    browser=agent.browser
                )
            else:
                # Update task
                agent.browser_agent.task = task
            
            agent.status = "running"
            agent.current_task_description = task
            agent.last_active = datetime.now()
        
        logger.info(f"Agent {agent_id} running task: {task[:100]}...")
        
        try:
            # Run the browser-use agent
            result = await agent.browser_agent.run(max_steps=max_steps)
            
            async with self._lock:
                agent.status = "idle"
                agent.last_result = result
                agent.last_error = None
                agent.current_task_description = None
                agent.last_active = datetime.now()
            
            logger.info(f"Agent {agent_id} completed task successfully")
            return result
            
        except Exception as e:
            async with self._lock:
                agent.status = "error"
                agent.last_error = str(e)
                agent.current_task_description = None
            
            logger.error(f"Agent {agent_id} failed: {e}")
            raise
    
    async def get_agent(self, agent_id: str) -> Optional[AgentInstance]:
        """Get an agent by ID."""
        return self.agents.get(agent_id)
    
    async def list_agents(
        self, 
        status: Optional[str] = None,
        profile_id: Optional[str] = None
    ) -> List[AgentInstance]:
        """List all agents with optional filters."""
        agents = list(self.agents.values())
        if status:
            agents = [a for a in agents if a.status == status]
        if profile_id:
            agents = [a for a in agents if a.profile_id == profile_id]
        return agents
    
    async def update_agent_status(
        self, 
        agent_id: str, 
        status: str,
        current_task: Optional[str] = None
    ) -> bool:
        """Update agent status."""
        async with self._lock:
            if agent_id not in self.agents:
                return False
            agent = self.agents[agent_id]
            agent.status = status
            agent.last_active = datetime.now()
            if current_task is not None:
                agent.current_task_description = current_task
            logger.info(f"Agent {agent_id} status: {status}")
            return True
    
    async def remove_agent(self, agent_id: str) -> bool:
        """Remove an agent and close its browser."""
        async with self._lock:
            if agent_id not in self.agents:
                return False
            
            agent = self.agents[agent_id]
            
            # Close browser if open
            if agent.browser:
                try:
                    await agent.browser.close()
                except Exception as e:
                    logger.warning(f"Error closing browser for agent {agent_id}: {e}")
            
            self.agents.pop(agent_id)
            logger.info(f"Removed agent {agent_id}")
            return True
    
    async def get_agent_count(self, status: Optional[str] = None) -> int:
        """Get count of agents, optionally filtered by status."""
        if status:
            return len([a for a in self.agents.values() if a.status == status])
        return len(self.agents)
    
    async def pause_agent(self, agent_id: str) -> bool:
        """Pause an agent."""
        return await self.update_agent_status(agent_id, "paused")
    
    async def resume_agent(self, agent_id: str) -> bool:
        """Resume a paused agent."""
        return await self.update_agent_status(agent_id, "idle")
    
    async def stop_agent(self, agent_id: str) -> bool:
        """Stop an agent."""
        return await self.update_agent_status(agent_id, "stopped")
