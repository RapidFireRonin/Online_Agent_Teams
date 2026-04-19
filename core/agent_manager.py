"""Agent Manager - Manages multiple browser-use agents with Gemini LLM."""
import asyncio
import uuid
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, field
from datetime import datetime
import logging

try:
    from browser_use import Agent, Browser
    from browser_use import ChatGoogle  # browser-use's native LLM wrapper
    from browser_use import Controller  # For registering custom actions
    BROWSER_USE_AVAILABLE = True
    # BrowserConfig may not exist in newer versions
    try:
        from browser_use import BrowserConfig
    except ImportError:
        BrowserConfig = None
    # BrowserProfile for newer versions
    try:
        from browser_use.browser.profile import BrowserProfile
    except ImportError:
        BrowserProfile = None
except ImportError as e:
    BROWSER_USE_AVAILABLE = False
    Agent = None
    Browser = None
    ChatGoogle = None
    Controller = None
    BrowserConfig = None
    BrowserProfile = None
    print(f"browser-use import error: {e}")

# Fallback to langchain if browser-use's ChatGoogle not available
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
    
    # Data folder for agent files
    data_folder: Optional[str] = None
    
    # Saved HITL data for reuse (key: question pattern, value: saved response)
    saved_hitl_data: Dict[str, str] = field(default_factory=dict)


class AgentManager:
    """Manages multiple browser-use agents powered by Gemini."""
    
    def __init__(self, default_headless: bool = True, default_slow_mo: int = 0, db=None):
        self.agents: Dict[str, AgentInstance] = {}
        self._lock = asyncio.Lock()
        self.default_headless = default_headless
        self.default_slow_mo = default_slow_mo
        self.db = db  # Database for persistence
        
        # Create base data folder on Desktop
        self._setup_data_folders()
    
    def _setup_data_folders(self):
        """Create Browse_data folder on Desktop."""
        from pathlib import Path
        import os
        
        # Get Desktop path
        desktop = Path.home() / "Desktop"
        if not desktop.exists():
            # Fallback to user home if no Desktop
            desktop = Path.home()
        
        self.base_data_folder = desktop / "Browse_data"
        self.base_data_folder.mkdir(exist_ok=True)
        logger.info(f"Agent data folder: {self.base_data_folder}")
    
    def _create_agent_data_folder(self, agent_id: str) -> str:
        """Create dedicated folder for an agent."""
        agent_folder = self.base_data_folder / agent_id
        agent_folder.mkdir(exist_ok=True)
        
        # Create subfolders for different file types
        (agent_folder / "images").mkdir(exist_ok=True)
        (agent_folder / "text").mkdir(exist_ok=True)
        (agent_folder / "downloads").mkdir(exist_ok=True)
        (agent_folder / "generated").mkdir(exist_ok=True)
        
        return str(agent_folder)
    
    def _save_agent_to_db(self, agent: AgentInstance):
        """Save agent to database for persistence."""
        if self.db:
            try:
                agent_data = {
                    'id': agent.id,
                    'profile_id': agent.profile_id,
                    'name': agent.name,
                    'status': agent.status,
                    'current_task': agent.current_task_description,
                    'created_at': agent.created_at.isoformat() if agent.created_at else datetime.now().isoformat(),
                    'last_active': agent.last_active.isoformat() if agent.last_active else datetime.now().isoformat(),
                    'metadata': {
                        **agent.metadata,
                        'data_folder': agent.data_folder,
                        'saved_hitl_data': agent.saved_hitl_data,
                        'llm_model': getattr(agent.llm, 'model', None) if agent.llm else None,
                    }
                }
                self.db.save_agent(agent_data)
                logger.info(f"Saved agent {agent.id} to database")
            except Exception as e:
                logger.error(f"Failed to save agent to database: {e}")
    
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
        
        async with self._lock:
            agent_id = str(uuid.uuid4())[:8]
            
            # Get API key
            api_key = GeminiConfig.get_api_key()
            
            # Create LLM with browser-use's native ChatGoogle wrapper
            # This is what browser-use expects, not LangChain's ChatGoogleGenerativeAI
            if ChatGoogle:
                llm = ChatGoogle(
                    model=llm_model or GeminiConfig.DEFAULT_MODEL,
                    temperature=llm_temperature or GeminiConfig.DEFAULT_TEMPERATURE,
                    api_key=api_key
                )
            else:
                # Fallback - should not happen if browser-use is properly installed
                raise ImportError("browser-use ChatGoogle not available")
            
            # Create browser instance using BrowserProfile (newer API)
            if BrowserProfile:
                profile = BrowserProfile(
                    headless=headless if headless is not None else self.default_headless,
                    keep_alive=True
                )
                browser = Browser(browser_profile=profile)
            elif BrowserConfig:
                # Old API with BrowserConfig
                browser_config = BrowserConfig(
                    headless=headless if headless is not None else self.default_headless,
                    slow_mo=slow_mo if slow_mo is not None else self.default_slow_mo
                )
                browser = Browser(config=browser_config)
            else:
                # Fallback - try without parameters
                browser = Browser()
            
            # Create controller with HITL action
            controller = None
            if Controller:
                controller = Controller()
                
                @controller.action("Ask the human for input (e.g. 2FA codes, passwords, CAPTCHAs, or any assistance the agent cannot do itself)")
                async def ask_human(question: str) -> str:
                    """Request human input via HITL system."""
                    logger.info(f"Agent {agent_id} requesting human input: {question}")
                    
                    # Check if we have saved HITL data for this question pattern
                    agent = self.agents.get(agent_id)
                    if agent and agent.saved_hitl_data:
                        # Try exact match first
                        if question in agent.saved_hitl_data:
                            logger.info(f"Using saved HITL data for: {question[:50]}...")
                            return agent.saved_hitl_data[question]
                        # Try partial match
                        for saved_q, saved_a in agent.saved_hitl_data.items():
                            if saved_q.lower() in question.lower() or question.lower() in saved_q.lower():
                                logger.info(f"Using saved HITL data (partial match) for: {question[:50]}...")
                                return saved_a
                    
                    # Import HITL here to avoid circular imports
                    try:
                        from hitl import HITLFactory, HITLRequest, HITLType
                        
                        provider = HITLFactory.create_default()
                        request = HITLRequest(
                            type=HITLType.INPUT,
                            title="Agent Needs Your Help",
                            message=question,
                            agent_id=agent_id,
                            agent_name=name or f"Agent-{agent_id}",
                            timeout_seconds=300
                        )
                        
                        response = await provider.send_request(request)
                        
                        if response.approved and response.response_data:
                            # Save HITL data if user requested
                            if getattr(response, 'save_for_future', False) and agent:
                                agent.saved_hitl_data[question] = response.response_data
                                self._save_agent_to_db(agent)
                                logger.info(f"Saved HITL data for agent {agent_id}")
                            return response.response_data
                        else:
                            return "User did not provide input"
                    except Exception as e:
                        logger.error(f"HITL error: {e}")
                        return f"Error requesting human input: {e}"
                
                @controller.action("Get the path to the agent's dedicated data folder on the desktop")
                def get_agent_data_folder() -> str:
                    """Returns the path to the agent's data folder for saving files."""
                    agent = self.agents.get(agent_id)
                    if agent and agent.data_folder:
                        return agent.data_folder
                    return "Error: No data folder assigned"
                
                @controller.action("Save text content to a file in the agent's data folder")
                def save_text_file(filename: str, content: str, subfolder: str = "text") -> str:
                    """Save text content to a file. Use subfolder 'text', 'generated', or 'downloads'."""
                    agent = self.agents.get(agent_id)
                    if not agent or not agent.data_folder:
                        return "Error: No data folder assigned"
                    
                    import os
                    from pathlib import Path
                    
                    # Sanitize filename
                    safe_filename = Path(filename).name
                    folder_path = Path(agent.data_folder) / subfolder
                    folder_path.mkdir(exist_ok=True)
                    
                    file_path = folder_path / safe_filename
                    try:
                        with open(file_path, 'w', encoding='utf-8') as f:
                            f.write(content)
                        return f"File saved to: {file_path}"
                    except Exception as e:
                        return f"Error saving file: {e}"
                
                @controller.action("Save CSV data to a file in the agent's data folder")
                def save_csv_file(filename: str, csv_content: str, subfolder: str = "generated") -> str:
                    """Save CSV content to a file. Default subfolder is 'generated'."""
                    agent = self.agents.get(agent_id)
                    if not agent or not agent.data_folder:
                        return "Error: No data folder assigned"
                    
                    import os
                    from pathlib import Path
                    
                    # Ensure .csv extension
                    if not filename.endswith('.csv'):
                        filename += '.csv'
                    
                    safe_filename = Path(filename).name
                    folder_path = Path(agent.data_folder) / subfolder
                    folder_path.mkdir(exist_ok=True)
                    
                    file_path = folder_path / safe_filename
                    try:
                        with open(file_path, 'w', encoding='utf-8', newline='') as f:
                            f.write(csv_content)
                        return f"CSV saved to: {file_path}"
                    except Exception as e:
                        return f"Error saving CSV: {e}"
                
                @controller.action("Read a file from the agent's data folder")
                def read_data_file(filename: str, subfolder: str = "text") -> str:
                    """Read content from a file in the agent's data folder."""
                    agent = self.agents.get(agent_id)
                    if not agent or not agent.data_folder:
                        return "Error: No data folder assigned"
                    
                    from pathlib import Path
                    
                    file_path = Path(agent.data_folder) / subfolder / filename
                    try:
                        with open(file_path, 'r', encoding='utf-8') as f:
                            return f.read()
                    except Exception as e:
                        return f"Error reading file: {e}"
            
            # Create browser-use agent
            browser_agent = None
            if task:
                # Get agent folder for reference
                agent_folder = data_folder if 'data_folder' in locals() else "Browse_data/<agent_id>"
                
                # Enhance task to inform agent about human assistance and data folder
                enhanced_task = f"""{task}

IMPORTANT INSTRUCTIONS:
1. If you encounter login forms, CAPTCHAs, 2FA codes, or any situation requiring credentials or human verification, use the 'ask_human' action to request assistance. Do not assume the task is complete if you reach a login screen - ask the human for the credentials needed to proceed.

2. You have a dedicated folder for saving files at: {agent_folder}
   - Use 'get_agent_data_folder' to confirm the exact path
   - Use 'save_text_file', 'save_csv_file', or 'save_image_file' to save data to your folder
   - The folder has subdirectories: images/, text/, downloads/, generated/
   - ALWAYS save files to your dedicated folder, not the current working directory
   - When asked to save to "my folder" or "the folder on desktop", use your agent data folder"""
                
                browser_agent = Agent(
                    task=enhanced_task,
                    llm=llm,
                    browser=browser,
                    controller=controller,
                    max_failures=5,
                    max_actions_per_step=4
                )
            
            # Create agent data folder
            data_folder = self._create_agent_data_folder(agent_id)
            
            # Restore saved HITL data from metadata if exists
            saved_hitl_data = (metadata or {}).get('saved_hitl_data', {})
            
            agent = AgentInstance(
                id=agent_id,
                profile_id=profile_id,
                name=name or f"Agent-{agent_id}",
                task=task,
                metadata=metadata or {},
                browser_agent=browser_agent,
                llm=llm,
                browser=browser,
                data_folder=data_folder,
                saved_hitl_data=saved_hitl_data
            )
            
            self.agents[agent_id] = agent
            
            # Save to database for persistence
            self._save_agent_to_db(agent)
            
            logger.info(f"Created browser-use agent {agent_id} with Gemini LLM (profile: {profile_id})")
            logger.info(f"Agent data folder: {data_folder}")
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
                # Create controller with HITL action
                controller = None
                if Controller:
                    controller = Controller()
                    
                    @controller.action("Ask the human for input (e.g. 2FA codes, passwords, CAPTCHAs, or any assistance the agent cannot do itself)")
                    async def ask_human(question: str) -> str:
                        """Request human input via HITL system."""
                        logger.info(f"Agent {agent_id} requesting human input: {question}")
                        
                        # Check if we have saved HITL data for this question pattern
                        if agent.saved_hitl_data:
                            # Try exact match first
                            if question in agent.saved_hitl_data:
                                logger.info(f"Using saved HITL data for: {question[:50]}...")
                                return agent.saved_hitl_data[question]
                            # Try partial match
                            for saved_q, saved_a in agent.saved_hitl_data.items():
                                if saved_q.lower() in question.lower() or question.lower() in saved_q.lower():
                                    logger.info(f"Using saved HITL data (partial match) for: {question[:50]}...")
                                    return saved_a
                        
                        try:
                            from hitl import HITLFactory, HITLRequest, HITLType
                            
                            provider = HITLFactory.create_default()
                            request = HITLRequest(
                                type=HITLType.INPUT,
                                title="Agent Needs Your Help",
                                message=question,
                                agent_id=agent_id,
                                agent_name=agent.name,
                                timeout_seconds=300
                            )
                            
                            response = await provider.send_request(request)
                            
                            if response.approved and response.response_data:
                                # Save HITL data if user requested
                                if getattr(response, 'save_for_future', False):
                                    agent.saved_hitl_data[question] = response.response_data
                                    self._save_agent_to_db(agent)
                                    logger.info(f"Saved HITL data for agent {agent_id}")
                                return response.response_data
                            else:
                                return "User did not provide input"
                        except Exception as e:
                            logger.error(f"HITL error: {e}")
                            return f"Error requesting human input: {e}"
                
                # Enhance task to inform agent about human assistance
                enhanced_task = f"""{task}

IMPORTANT: If you encounter login forms, CAPTCHAs, 2FA codes, or any situation requiring credentials or human verification, use the 'ask_human' action to request assistance. Do not assume the task is complete if you reach a login screen - ask the human for the credentials needed to proceed."""
                
                # Create agent with new task
                agent.browser_agent = Agent(
                    task=enhanced_task,
                    llm=agent.llm,
                    browser=agent.browser,
                    controller=controller,
                    max_failures=5,
                    max_actions_per_step=4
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
                # Clear browser_agent so it can be recreated for next task
                # (browser-use Agent cannot be reused after run() due to event bus shutdown)
                agent.browser_agent = None
            
            logger.info(f"Agent {agent_id} completed task successfully")
            return result
            
        except Exception as e:
            async with self._lock:
                agent.status = "error"
                agent.last_error = str(e)
                agent.current_task_description = None
                agent.browser_agent = None  # Clear for recreation
            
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
