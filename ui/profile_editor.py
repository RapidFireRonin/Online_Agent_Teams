"""Profile Editor - Profile creation/editing UI."""
import json
from typing import Dict, List, Optional, Any, Callable
from dataclasses import dataclass, field
from pathlib import Path
import logging

logger = logging.getLogger(__name__)


@dataclass
class ProfileFormData:
    """Form data for profile editing."""
    id: str = ""
    name: str = ""
    description: str = ""
    capabilities: List[str] = field(default_factory=list)
    headless: bool = True
    window_width: int = 1920
    window_height: int = 1080
    user_agent: str = ""
    proxy: str = ""
    max_wait_time: float = 30.0
    default_delay: float = 1.0
    retry_attempts: int = 3
    screenshot_on_error: bool = True
    respect_robots_txt: bool = True
    request_rate_limit: float = 1.0
    custom_config: str = "{}"


class ProfileEditor:
    """UI component for creating and editing agent profiles."""
    
    AVAILABLE_CAPABILITIES = [
        "browsing",
        "scraping",
        "form_filling",
        "navigation",
        "screenshot",
        "clicking",
        "typing",
        "checkout",
        "cart_management",
        "assertion",
        "data_extraction"
    ]
    
    def __init__(self, profile_manager=None):
        self.profile_manager = profile_manager
        self._change_callbacks: List[Callable] = []
        self._current_form = ProfileFormData()
    
    def on_change(self, callback: Callable):
        """Register a callback for form changes."""
        self._change_callbacks.append(callback)
    
    def _notify_change(self):
        """Notify all change listeners."""
        for callback in self._change_callbacks:
            try:
                callback(self._current_form)
            except Exception as e:
                logger.error(f"Change callback error: {e}")
    
    def load_profile(self, profile_id: str) -> bool:
        """Load a profile into the editor."""
        if not self.profile_manager:
            return False
        
        import asyncio
        try:
            profile = asyncio.run(self.profile_manager.get_profile(profile_id))
            if not profile:
                return False
            
            browser_settings = profile.browser_settings
            behavior_rules = profile.behavior_rules
            
            self._current_form = ProfileFormData(
                id=profile.id,
                name=profile.name,
                description=profile.description,
                capabilities=profile.capabilities.copy(),
                headless=browser_settings.get("headless", True),
                window_width=browser_settings.get("window_width", 1920),
                window_height=browser_settings.get("window_height", 1080),
                user_agent=browser_settings.get("user_agent", ""),
                proxy=browser_settings.get("proxy", ""),
                max_wait_time=behavior_rules.get("max_wait_time", 30.0),
                default_delay=behavior_rules.get("default_delay", 1.0),
                retry_attempts=behavior_rules.get("retry_attempts", 3),
                screenshot_on_error=behavior_rules.get("screenshot_on_error", True),
                respect_robots_txt=behavior_rules.get("respect_robots_txt", True),
                request_rate_limit=behavior_rules.get("request_rate_limit", 1.0),
                custom_config=json.dumps(profile.config, indent=2)
            )
            
            self._notify_change()
            return True
        except Exception as e:
            logger.error(f"Failed to load profile: {e}")
            return False
    
    def new_profile(self, template_id: Optional[str] = None):
        """Start a new profile, optionally from a template."""
        from models.profile import DEFAULT_TEMPLATES
        
        if template_id and template_id in DEFAULT_TEMPLATES:
            template = DEFAULT_TEMPLATES[template_id]
            base_config = template.base_config
            browser_settings = base_config.get("browser_settings", {})
            behavior_rules = base_config.get("behavior_rules", {})
            
            self._current_form = ProfileFormData(
                id="",
                name=template.name,
                description=template.description,
                capabilities=template.default_capabilities.copy(),
                headless=browser_settings.get("headless", True),
                window_width=browser_settings.get("window_width", 1920),
                window_height=browser_settings.get("window_height", 1080),
                max_wait_time=behavior_rules.get("max_wait_time", 30.0),
                default_delay=behavior_rules.get("default_delay", 1.0),
                retry_attempts=behavior_rules.get("retry_attempts", 3),
                screenshot_on_error=behavior_rules.get("screenshot_on_error", True),
                respect_robots_txt=behavior_rules.get("respect_robots_txt", True),
                request_rate_limit=behavior_rules.get("request_rate_limit", 1.0)
            )
        else:
            self._current_form = ProfileFormData()
        
        self._notify_change()
    
    def update_field(self, field_name: str, value: Any):
        """Update a form field."""
        if hasattr(self._current_form, field_name):
            setattr(self._current_form, field_name, value)
            self._notify_change()
    
    def add_capability(self, capability: str):
        """Add a capability to the profile."""
        if capability not in self._current_form.capabilities:
            self._current_form.capabilities.append(capability)
            self._notify_change()
    
    def remove_capability(self, capability: str):
        """Remove a capability from the profile."""
        if capability in self._current_form.capabilities:
            self._current_form.capabilities.remove(capability)
            self._notify_change()
    
    def validate(self) -> List[str]:
        """Validate the current form data."""
        errors = []
        form = self._current_form
        
        if not form.id or not form.id.strip():
            errors.append("Profile ID is required")
        elif not form.id.replace("_", "").replace("-", "").isalnum():
            errors.append("Profile ID must be alphanumeric (with _ or - allowed)")
        
        if not form.name or not form.name.strip():
            errors.append("Profile name is required")
        
        if form.window_width < 320 or form.window_width > 3840:
            errors.append("Window width must be between 320 and 3840")
        
        if form.window_height < 240 or form.window_height > 2160:
            errors.append("Window height must be between 240 and 2160")
        
        if form.max_wait_time < 0:
            errors.append("Max wait time must be positive")
        
        if form.retry_attempts < 0:
            errors.append("Retry attempts must be positive")
        
        try:
            json.loads(form.custom_config)
        except json.JSONDecodeError:
            errors.append("Custom config must be valid JSON")
        
        return errors
    
    def _build_profile_data(self) -> Dict[str, Any]:
        """Build profile data from form."""
        form = self._current_form
        
        return {
            "id": form.id,
            "name": form.name,
            "description": form.description,
            "capabilities": form.capabilities,
            "config": json.loads(form.custom_config),
            "browser_settings": {
                "headless": form.headless,
                "window_width": form.window_width,
                "window_height": form.window_height,
                "user_agent": form.user_agent if form.user_agent else None,
                "proxy": form.proxy if form.proxy else None
            },
            "behavior_rules": {
                "max_wait_time": form.max_wait_time,
                "default_delay": form.default_delay,
                "retry_attempts": form.retry_attempts,
                "screenshot_on_error": form.screenshot_on_error,
                "respect_robots_txt": form.respect_robots_txt,
                "request_rate_limit": form.request_rate_limit
            }
        }
    
    async def save(self) -> Dict[str, Any]:
        """Save the profile."""
        # Validate first
        errors = self.validate()
        if errors:
            return {"success": False, "errors": errors}
        
        if not self.profile_manager:
            return {"success": False, "errors": ["No profile manager available"]}
        
        try:
            profile_data = self._build_profile_data()
            
            # Check if updating or creating
            existing = await self.profile_manager.get_profile(profile_data["id"])
            if existing:
                profile = await self.profile_manager.update_profile(
                    profile_data["id"],
                    **{k: v for k, v in profile_data.items() if k != "id"}
                )
                message = f"Updated profile '{profile_data['id']}'"
            else:
                profile = await self.profile_manager.create_profile(**profile_data)
                message = f"Created profile '{profile_data['id']}'"
            
            return {
                "success": True,
                "message": message,
                "profile_id": profile.id
            }
        except Exception as e:
            logger.error(f"Failed to save profile: {e}")
            return {"success": False, "errors": [str(e)]}
    
    async def delete(self, profile_id: str) -> Dict[str, Any]:
        """Delete a profile."""
        if not self.profile_manager:
            return {"success": False, "error": "No profile manager available"}
        
        try:
            success = await self.profile_manager.delete_profile(profile_id)
            if success:
                return {
                    "success": True,
                    "message": f"Deleted profile '{profile_id}'"
                }
            else:
                return {
                    "success": False,
                    "error": f"Profile '{profile_id}' not found"
                }
        except Exception as e:
            logger.error(f"Failed to delete profile: {e}")
            return {"success": False, "error": str(e)}
    
    def get_form_data(self) -> ProfileFormData:
        """Get current form data."""
        return self._current_form
    
    def get_available_templates(self) -> List[Dict[str, str]]:
        """Get list of available templates."""
        from models.profile import DEFAULT_TEMPLATES
        
        return [
            {
                "id": t.id,
                "name": t.name,
                "description": t.description,
                "category": t.category
            }
            for t in DEFAULT_TEMPLATES.values()
        ]
    
    def render_form_text(self) -> str:
        """Render the form as text for CLI."""
        form = self._current_form
        lines = [
            "=" * 50,
            "           PROFILE EDITOR",
            "=" * 50,
            "",
            f"  ID:          {form.id or '<not set>'}",
            f"  Name:        {form.name or '<not set>'}",
            f"  Description: {form.description or '<not set>'}",
            "",
            "  Capabilities:",
        ]
        
        for cap in self.AVAILABLE_CAPABILITIES:
            marker = "[X]" if cap in form.capabilities else "[ ]"
            lines.append(f"    {marker} {cap}")
        
        lines.extend([
            "",
            "  Browser Settings:",
            f"    Headless:      {form.headless}",
            f"    Window Size:   {form.window_width}x{form.window_height}",
            f"    User Agent:    {form.user_agent or '<default>'}",
            f"    Proxy:         {form.proxy or '<none>'}",
            "",
            "  Behavior Rules:",
            f"    Max Wait Time:    {form.max_wait_time}s",
            f"    Default Delay:    {form.default_delay}s",
            f"    Retry Attempts:   {form.retry_attempts}",
            f"    Screenshot Error: {form.screenshot_on_error}",
            f"    Respect Robots:   {form.respect_robots_txt}",
            f"    Rate Limit:       {form.request_rate_limit}s",
            "",
            "=" * 50,
        ])
        
        return "\n".join(lines)
