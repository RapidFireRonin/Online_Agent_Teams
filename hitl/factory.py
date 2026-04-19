"""Factory for creating HITL providers."""

from typing import Any, Dict, Optional, Type
from .base import HITLProvider
from .desktop_popup import DesktopPopupProvider


class HITLFactory:
    """Factory for creating HITL provider instances."""
    
    _providers: Dict[str, Type[HITLProvider]] = {
        'desktop_popup': DesktopPopupProvider,
        # Future providers will be registered here:
        # 'telegram': TelegramProvider,
        # 'slack': SlackProvider,
        # 'email': EmailProvider,
        # 'sms': SMSProvider,
    }
    
    @classmethod
    def create(
        cls,
        provider_type: str,
        config: Optional[Dict[str, Any]] = None
    ) -> HITLProvider:
        """Create a HITL provider instance.
        
        Args:
            provider_type: Type of provider to create
            config: Provider configuration
            
        Returns:
            HITLProvider instance
            
        Raises:
            ValueError: If provider type is unknown
        """
        if provider_type not in cls._providers:
            raise ValueError(
                f"Unknown HITL provider: {provider_type}. "
                f"Available: {list(cls._providers.keys())}"
            )
        
        provider_class = cls._providers[provider_type]
        return provider_class(config)
    
    @classmethod
    def register_provider(
        cls,
        name: str,
        provider_class: Type[HITLProvider]
    ):
        """Register a new HITL provider type.
        
        Args:
            name: Provider type name
            provider_class: Provider class (must inherit from HITLProvider)
        """
        if not issubclass(provider_class, HITLProvider):
            raise ValueError("Provider class must inherit from HITLProvider")
        
        cls._providers[name] = provider_class
    
    @classmethod
    def available_providers(cls) -> list:
        """Get list of available provider types."""
        return list(cls._providers.keys())
    
    @classmethod
    def create_default(cls, config: Optional[Dict[str, Any]] = None) -> HITLProvider:
        """Create default provider (desktop popup)."""
        return cls.create('desktop_popup', config)
