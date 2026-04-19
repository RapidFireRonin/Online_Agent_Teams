"""Base classes for Human-in-the-Loop providers."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, Optional
import uuid


class HITLType(Enum):
    """Types of HITL interactions."""
    CODE_2FA = "code_2fa"           # 2FA/MFA codes
    CAPTCHA = "captcha"             # CAPTCHA solving
    CONFIRMATION = "confirmation"   # Yes/No confirmation
    INPUT = "input"                 # Text input
    SELECT = "select"               # Selection from options
    REVIEW = "review"               # Review content before proceeding
    ERROR = "error"                 # Error resolution
    CUSTOM = "custom"               # Custom interaction


@dataclass
class HITLRequest:
    """Request for human input."""
    type: HITLType
    title: str
    message: str
    agent_id: str
    agent_name: str
    
    # Optional fields based on type
    options: list = field(default_factory=list)  # For SELECT type
    timeout_seconds: int = 300  # 5 minute default
    context: Dict[str, Any] = field(default_factory=dict)
    
    # Auto-generated
    request_id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    created_at: datetime = field(default_factory=datetime.now)
    
    def to_dict(self) -> Dict:
        """Convert to dictionary."""
        return {
            'request_id': self.request_id,
            'type': self.type.value,
            'title': self.title,
            'message': self.message,
            'agent_id': self.agent_id,
            'agent_name': self.agent_name,
            'options': self.options,
            'timeout_seconds': self.timeout_seconds,
            'context': self.context,
            'created_at': self.created_at.isoformat()
        }


@dataclass
class HITLResponse:
    """Response from human."""
    request_id: str
    approved: bool
    response_data: Any = None
    
    # Auto-generated
    responded_at: datetime = field(default_factory=datetime.now)
    provider_type: str = ""
    
    def to_dict(self) -> Dict:
        """Convert to dictionary."""
        return {
            'request_id': self.request_id,
            'approved': self.approved,
            'response_data': self.response_data,
            'responded_at': self.responded_at.isoformat(),
            'provider_type': self.provider_type
        }


class HITLProvider(ABC):
    """Abstract base class for HITL providers."""
    
    provider_type: str = ""
    
    def __init__(self, config: Dict[str, Any] = None):
        self.config = config or {}
        self._active = False
    
    @abstractmethod
    async def initialize(self) -> bool:
        """Initialize the provider."""
        pass
    
    @abstractmethod
    async def shutdown(self):
        """Shutdown the provider."""
        pass
    
    @abstractmethod
    async def send_request(self, request: HITLRequest) -> HITLResponse:
        """Send request and wait for human response."""
        pass
    
    @abstractmethod
    async def is_available(self) -> bool:
        """Check if provider is available to receive requests."""
        pass
    
    async def __aenter__(self):
        await self.initialize()
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.shutdown()
