"""Profile Manager - CRUD operations for agent profiles."""
import json
import os
from pathlib import Path
from typing import Dict, List, Optional
import logging
from models.profile import AgentProfile

logger = logging.getLogger(__name__)


class ProfileManager:
    """Manages agent profiles with CRUD operations."""
    
    def __init__(self, profiles_dir: str = "profiles"):
        self.profiles_dir = Path(profiles_dir)
        self.profiles_dir.mkdir(exist_ok=True)
        self._profiles_cache: Dict[str, AgentProfile] = {}
    
    def _get_profile_path(self, profile_id: str) -> Path:
        """Get the file path for a profile."""
        return self.profiles_dir / f"{profile_id}.json"
    
    async def create_profile(
        self, 
        profile_id: str,
        name: str,
        description: str = "",
        config: Optional[Dict] = None,
        capabilities: Optional[List[str]] = None,
        browser_settings: Optional[Dict] = None,
        behavior_rules: Optional[Dict] = None
    ) -> AgentProfile:
        """Create a new agent profile."""
        profile_path = self._get_profile_path(profile_id)
        
        if profile_path.exists():
            raise ValueError(f"Profile '{profile_id}' already exists")
        
        profile = AgentProfile(
            id=profile_id,
            name=name,
            description=description,
            config=config or {},
            capabilities=capabilities or [],
            browser_settings=browser_settings or {},
            behavior_rules=behavior_rules or {}
        )
        
        await self._save_profile_to_disk(profile)
        self._profiles_cache[profile_id] = profile
        logger.info(f"Created profile: {profile_id}")
        return profile
    
    async def get_profile(self, profile_id: str) -> Optional[AgentProfile]:
        """Get a profile by ID."""
        # Check cache first
        if profile_id in self._profiles_cache:
            return self._profiles_cache[profile_id]
        
        # Load from disk
        profile_path = self._get_profile_path(profile_id)
        if not profile_path.exists():
            return None
        
        try:
            with open(profile_path, 'r') as f:
                data = json.load(f)
            profile = AgentProfile(**data)
            self._profiles_cache[profile_id] = profile
            return profile
        except Exception as e:
            logger.error(f"Failed to load profile {profile_id}: {e}")
            return None
    
    async def update_profile(
        self, 
        profile_id: str,
        **updates
    ) -> Optional[AgentProfile]:
        """Update an existing profile."""
        profile = await self.get_profile(profile_id)
        if not profile:
            return None
        
        # Update fields
        for key, value in updates.items():
            if hasattr(profile, key) and value is not None:
                setattr(profile, key, value)
        
        profile.version += 1
        await self._save_profile_to_disk(profile)
        self._profiles_cache[profile_id] = profile
        logger.info(f"Updated profile: {profile_id}")
        return profile
    
    async def delete_profile(self, profile_id: str) -> bool:
        """Delete a profile."""
        profile_path = self._get_profile_path(profile_id)
        
        if not profile_path.exists():
            return False
        
        try:
            profile_path.unlink()
            self._profiles_cache.pop(profile_id, None)
            logger.info(f"Deleted profile: {profile_id}")
            return True
        except Exception as e:
            logger.error(f"Failed to delete profile {profile_id}: {e}")
            return False
    
    async def list_profiles(self) -> List[AgentProfile]:
        """List all available profiles."""
        profiles = []
        for file_path in self.profiles_dir.glob("*.json"):
            profile_id = file_path.stem
            profile = await self.get_profile(profile_id)
            if profile:
                profiles.append(profile)
        return profiles
    
    async def duplicate_profile(
        self, 
        source_id: str, 
        new_id: str,
        new_name: Optional[str] = None
    ) -> Optional[AgentProfile]:
        """Duplicate an existing profile."""
        source = await self.get_profile(source_id)
        if not source:
            return None
        
        profile_data = source.dict()
        profile_data['id'] = new_id
        profile_data['name'] = new_name or f"{source.name} (Copy)"
        profile_data['version'] = 1
        
        new_profile = AgentProfile(**profile_data)
        await self._save_profile_to_disk(new_profile)
        self._profiles_cache[new_id] = new_profile
        logger.info(f"Duplicated profile {source_id} to {new_id}")
        return new_profile
    
    async def _save_profile_to_disk(self, profile: AgentProfile):
        """Save a profile to disk."""
        profile_path = self._get_profile_path(profile.id)
        with open(profile_path, 'w') as f:
            json.dump(profile.dict(), f, indent=2, default=str)
    
    async def export_profile(self, profile_id: str, export_path: str) -> bool:
        """Export a profile to a specific path."""
        profile = await self.get_profile(profile_id)
        if not profile:
            return False
        
        try:
            with open(export_path, 'w') as f:
                json.dump(profile.dict(), f, indent=2, default=str)
            return True
        except Exception as e:
            logger.error(f"Failed to export profile: {e}")
            return False
    
    async def import_profile(self, import_path: str, new_id: Optional[str] = None) -> Optional[AgentProfile]:
        """Import a profile from a file."""
        try:
            with open(import_path, 'r') as f:
                data = json.load(f)
            
            if new_id:
                data['id'] = new_id
            
            profile = AgentProfile(**data)
            profile.version = 1
            await self._save_profile_to_disk(profile)
            self._profiles_cache[profile.id] = profile
            logger.info(f"Imported profile: {profile.id}")
            return profile
        except Exception as e:
            logger.error(f"Failed to import profile: {e}")
            return None
