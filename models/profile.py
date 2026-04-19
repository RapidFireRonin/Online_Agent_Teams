"""Profile data models for agent profiles."""
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any
from datetime import datetime


@dataclass
class BrowserSettings:
    """Browser configuration settings."""
    headless: bool = True
    window_width: int = 1920
    window_height: int = 1080
    user_agent: Optional[str] = None
    proxy: Optional[str] = None
    download_dir: Optional[str] = None
    extensions: List[str] = field(default_factory=list)
    extra_args: List[str] = field(default_factory=list)
    
    def dict(self) -> Dict[str, Any]:
        return {
            "headless": self.headless,
            "window_width": self.window_width,
            "window_height": self.window_height,
            "user_agent": self.user_agent,
            "proxy": self.proxy,
            "download_dir": self.download_dir,
            "extensions": self.extensions,
            "extra_args": self.extra_args
        }


@dataclass
class BehaviorRules:
    """Agent behavior and interaction rules."""
    max_wait_time: float = 30.0
    default_delay: float = 1.0
    retry_attempts: int = 3
    screenshot_on_error: bool = True
    respect_robots_txt: bool = True
    request_rate_limit: float = 1.0  # seconds between requests
    allowed_domains: List[str] = field(default_factory=list)
    blocked_domains: List[str] = field(default_factory=list)
    
    def dict(self) -> Dict[str, Any]:
        return {
            "max_wait_time": self.max_wait_time,
            "default_delay": self.default_delay,
            "retry_attempts": self.retry_attempts,
            "screenshot_on_error": self.screenshot_on_error,
            "respect_robots_txt": self.respect_robots_txt,
            "request_rate_limit": self.request_rate_limit,
            "allowed_domains": self.allowed_domains,
            "blocked_domains": self.blocked_domains
        }


@dataclass
class AgentProfile:
    """Complete agent profile definition."""
    id: str
    name: str
    description: str = ""
    version: int = 1
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)
    
    # Core configuration
    config: Dict[str, Any] = field(default_factory=dict)
    capabilities: List[str] = field(default_factory=list)
    
    # Browser settings
    browser_settings: Dict[str, Any] = field(default_factory=dict)
    
    # Behavior rules
    behavior_rules: Dict[str, Any] = field(default_factory=dict)
    
    # Authentication
    auth_config: Dict[str, Any] = field(default_factory=dict)
    
    # Custom data
    custom_data: Dict[str, Any] = field(default_factory=dict)
    
    def __post_init__(self):
        """Ensure datetime fields are proper datetime objects."""
        if isinstance(self.created_at, str):
            self.created_at = datetime.fromisoformat(self.created_at)
        if isinstance(self.updated_at, str):
            self.updated_at = datetime.fromisoformat(self.updated_at)
    
    def dict(self) -> Dict[str, Any]:
        """Convert profile to dictionary."""
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "version": self.version,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "config": self.config,
            "capabilities": self.capabilities,
            "browser_settings": self.browser_settings,
            "behavior_rules": self.behavior_rules,
            "auth_config": self.auth_config,
            "custom_data": self.custom_data
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'AgentProfile':
        """Create profile from dictionary."""
        return cls(**data)
    
    def get_browser_settings_obj(self) -> BrowserSettings:
        """Get browser settings as object."""
        return BrowserSettings(**self.browser_settings)
    
    def get_behavior_rules_obj(self) -> BehaviorRules:
        """Get behavior rules as object."""
        return BehaviorRules(**self.behavior_rules)
    
    def has_capability(self, capability: str) -> bool:
        """Check if profile has a specific capability."""
        return capability in self.capabilities
    
    def add_capability(self, capability: str):
        """Add a capability to the profile."""
        if capability not in self.capabilities:
            self.capabilities.append(capability)
    
    def remove_capability(self, capability: str):
        """Remove a capability from the profile."""
        if capability in self.capabilities:
            self.capabilities.remove(capability)
    
    def is_domain_allowed(self, domain: str) -> bool:
        """Check if a domain is allowed for this agent."""
        rules = self.get_behavior_rules_obj()
        
        if rules.blocked_domains and domain in rules.blocked_domains:
            return False
        
        if rules.allowed_domains:
            return domain in rules.allowed_domains
        
        return True


@dataclass
class ProfileTemplate:
    """Template for creating new profiles."""
    id: str
    name: str
    description: str
    base_config: Dict[str, Any] = field(default_factory=dict)
    default_capabilities: List[str] = field(default_factory=list)
    category: str = "general"
    
    def dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "base_config": self.base_config,
            "default_capabilities": self.default_capabilities,
            "category": self.category
        }


# Predefined profile templates
DEFAULT_TEMPLATES = {
    "researcher": ProfileTemplate(
        id="researcher",
        name="Web Researcher",
        description="Optimized for web research and data collection",
        default_capabilities=["browsing", "scraping", "form_filling", "navigation"],
        base_config={
            "browser_settings": {
                "headless": True,
                "window_width": 1920,
                "window_height": 1080
            },
            "behavior_rules": {
                "max_wait_time": 30.0,
                "retry_attempts": 3,
                "respect_robots_txt": True,
                "request_rate_limit": 2.0
            }
        },
        category="research"
    ),
    "shopper": ProfileTemplate(
        id="shopper",
        name="E-commerce Shopper",
        description="Optimized for e-commerce and shopping tasks",
        default_capabilities=["browsing", "form_filling", "checkout", "cart_management"],
        base_config={
            "browser_settings": {
                "headless": False,
                "window_width": 1920,
                "window_height": 1080
            },
            "behavior_rules": {
                "max_wait_time": 60.0,
                "retry_attempts": 5,
                "screenshot_on_error": True
            }
        },
        category="ecommerce"
    ),
    "tester": ProfileTemplate(
        id="tester",
        name="Web Tester",
        description="Optimized for testing and QA automation",
        default_capabilities=["browsing", "form_filling", "clicking", "screenshot", "assertion"],
        base_config={
            "browser_settings": {
                "headless": True,
                "window_width": 1280,
                "window_height": 720
            },
            "behavior_rules": {
                "max_wait_time": 10.0,
                "retry_attempts": 1,
                "screenshot_on_error": True,
                "respect_robots_txt": False
            }
        },
        category="testing"
    )
}
