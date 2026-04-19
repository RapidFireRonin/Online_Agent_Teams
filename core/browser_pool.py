"""Browser Pool - Manages browser instances across agents."""
import asyncio
import uuid
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
import logging

logger = logging.getLogger(__name__)


class BrowserState(Enum):
    """Browser instance states."""
    IDLE = "idle"
    IN_USE = "in_use"
    INITIALIZING = "initializing"
    ERROR = "error"
    CLOSED = "closed"


@dataclass
class BrowserInstance:
    """Represents a managed browser instance."""
    id: str
    state: BrowserState = BrowserState.IDLE
    agent_id: Optional[str] = None
    profile_id: Optional[str] = None
    created_at: datetime = field(default_factory=datetime.now)
    last_used: Optional[datetime] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    page_count: int = 0
    
    @property
    def is_available(self) -> bool:
        return self.state == BrowserState.IDLE


class BrowserPool:
    """Pool manager for browser instances."""
    
    def __init__(self, max_browsers: int = 5, headless: bool = True):
        self.max_browsers = max_browsers
        self.headless = headless
        self.browsers: Dict[str, BrowserInstance] = {}
        self._lock = asyncio.Lock()
        self._semaphore = asyncio.Semaphore(max_browsers)
    
    async def acquire_browser(
        self, 
        agent_id: str,
        profile_id: Optional[str] = None,
        timeout: float = 30.0
    ) -> Optional[BrowserInstance]:
        """Acquire a browser instance for an agent."""
        async with self._semaphore:
            async with self._lock:
                # Try to find an available browser
                for browser in self.browsers.values():
                    if browser.is_available:
                        browser.state = BrowserState.IN_USE
                        browser.agent_id = agent_id
                        browser.profile_id = profile_id
                        browser.last_used = datetime.now()
                        logger.info(f"Reused browser {browser.id} for agent {agent_id}")
                        return browser
                
                # Create new browser if under limit
                if len(self.browsers) < self.max_browsers:
                    browser = await self._create_browser(agent_id, profile_id)
                    return browser
                
                logger.warning("No browsers available in pool")
                return None
    
    async def _create_browser(
        self, 
        agent_id: str, 
        profile_id: Optional[str] = None
    ) -> BrowserInstance:
        """Create a new browser instance."""
        browser_id = f"browser_{str(uuid.uuid4())[:8]}"
        
        browser = BrowserInstance(
            id=browser_id,
            state=BrowserState.INITIALIZING,
            agent_id=agent_id,
            profile_id=profile_id
        )
        
        self.browsers[browser_id] = browser
        
        # Simulate browser initialization
        # In real implementation, this would launch Playwright/Selenium
        await asyncio.sleep(0.1)
        
        browser.state = BrowserState.IN_USE
        browser.last_used = datetime.now()
        logger.info(f"Created browser {browser_id} for agent {agent_id}")
        return browser
    
    async def release_browser(self, browser_id: str, agent_id: str) -> bool:
        """Release a browser back to the pool."""
        async with self._lock:
            if browser_id not in self.browsers:
                return False
            
            browser = self.browsers[browser_id]
            if browser.agent_id != agent_id:
                logger.warning(f"Agent {agent_id} tried to release browser owned by {browser.agent_id}")
                return False
            
            browser.state = BrowserState.IDLE
            browser.agent_id = None
            browser.profile_id = None
            logger.info(f"Released browser {browser_id}")
            return True
    
    async def close_browser(self, browser_id: str) -> bool:
        """Close and remove a browser instance."""
        async with self._lock:
            if browser_id not in self.browsers:
                return False
            
            browser = self.browsers.pop(browser_id)
            browser.state = BrowserState.CLOSED
            logger.info(f"Closed browser {browser_id}")
            return True
    
    async def get_browser(self, browser_id: str) -> Optional[BrowserInstance]:
        """Get a browser by ID."""
        return self.browsers.get(browser_id)
    
    async def get_agent_browser(self, agent_id: str) -> Optional[BrowserInstance]:
        """Get the browser assigned to an agent."""
        for browser in self.browsers.values():
            if browser.agent_id == agent_id:
                return browser
        return None
    
    async def list_browsers(
        self, 
        state: Optional[BrowserState] = None
    ) -> List[BrowserInstance]:
        """List all browser instances."""
        browsers = list(self.browsers.values())
        if state:
            browsers = [b for b in browsers if b.state == state]
        return browsers
    
    async def get_stats(self) -> Dict[str, Any]:
        """Get pool statistics."""
        total = len(self.browsers)
        by_state = {}
        for browser in self.browsers.values():
            by_state[browser.state.value] = by_state.get(browser.state.value, 0) + 1
        
        return {
            "total": total,
            "max": self.max_browsers,
            "available": by_state.get("idle", 0),
            "in_use": by_state.get("in_use", 0),
            "by_state": by_state
        }
    
    async def cleanup_idle_browsers(self, max_idle_seconds: float = 300.0) -> int:
        """Remove browsers idle for too long."""
        async with self._lock:
            to_remove = []
            now = datetime.now()
            
            for browser_id, browser in self.browsers.items():
                if browser.state == BrowserState.IDLE and browser.last_used:
                    idle_time = (now - browser.last_used).total_seconds()
                    if idle_time > max_idle_seconds:
                        to_remove.append(browser_id)
            
            for browser_id in to_remove:
                await self.close_browser(browser_id)
            
            logger.info(f"Cleaned up {len(to_remove)} idle browsers")
            return len(to_remove)
    
    async def close_all(self):
        """Close all browsers in the pool."""
        async with self._lock:
            browser_ids = list(self.browsers.keys())
            for browser_id in browser_ids:
                await self.close_browser(browser_id)
            logger.info("Closed all browsers")
