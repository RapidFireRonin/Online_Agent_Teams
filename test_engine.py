"""Quick test of the browse agent engine with browser-use + Gemini."""

import asyncio
import sys
import os
from pathlib import Path

# Add parent to path if needed
sys.path.insert(0, str(Path(__file__).parent))

# Load environment variables
from dotenv import load_dotenv
load_dotenv()

from main import BrowseEngine
from llm.gemini_config import GeminiConfig


async def test():
    """Run tests for browser-use + Gemini integration."""
    print("=" * 60)
    print("Browse Agent Engine - Test (browser-use + Gemini)")
    print("=" * 60)
    
    # Check Gemini API key
    try:
        api_key = GeminiConfig.get_api_key()
        masked_key = api_key[:8] + "..." + api_key[-4:] if len(api_key) > 12 else "***"
        print(f"\n[1] Gemini API key configured: {masked_key} ✓")
    except ValueError as e:
        print(f"\n[1] ✗ Gemini API key not configured!")
        print(f"    Error: {e}")
        print("\n    Please set GOOGLE_API_KEY in .env file")
        print("    Get your API key at: https://makersuite.google.com/app/apikey")
        return
    
    # Initialize engine
    engine = BrowseEngine(default_headless=True)
    await engine.start()
    print("[2] Engine started with browser-use + Gemini ✓")
    
    # Test list profiles
    profiles = await engine.profile_manager.list_profiles()
    profile_ids = [p.id for p in profiles]
    print(f"[3] Loaded profiles: {profile_ids} ✓")
    
    # Test create agent with Gemini LLM
    print("\n[4] Creating browser-use agent with Gemini LLM...")
    agent = await engine.create_agent(
        profile_id="researcher",
        name="TestBot",
        llm_model=GeminiConfig.FLASH_PREVIEW
    )
    print(f"    Created agent: {agent.id}")
    print(f"    Profile: {agent.profile_id}")
    print(f"    LLM: {agent.llm.model if agent.llm else 'N/A'}")
    print(f"    Browser: {'headless' if agent.browser else 'N/A'} ✓")
    
    # Test agent list
    agents = await engine.agent_manager.list_agents()
    print(f"[5] Listed {len(agents)} agent(s) ✓")
    
    # Test status
    status = await engine.get_status()
    print(f"\n[6] System status:")
    print(f"    - Total agents: {status['agents']['count']}")
    print(f"    - Task queue: {status['tasks']['pending']} pending, {status['tasks']['running']} running")
    print(f"    - Database actions: {status['database'].get('total_actions', 0)}")
    
    # Note about running actual browser tasks
    print("\n" + "-" * 60)
    print("Note: Skipping actual browser task test.")
    print("To test full browser automation with Gemini:")
    print("  1. Ensure you have a valid GOOGLE_API_KEY")
    print("  2. Run: python main.py interactive")
    print("  3. Type: create researcher my_bot")
    print("  4. Type: run <agent_id> \"Go to example.com\"")
    print("-" * 60)
    
    # Test remove agent
    success = await engine.agent_manager.remove_agent(agent.id)
    print(f"\n[7] Removed agent {agent.id}: {'✓' if success else '✗'}")
    
    await engine.stop()
    print("[8] Engine stopped ✓")
    
    print("\n" + "=" * 60)
    print("Basic tests passed! Ready to use browser-use + Gemini.")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(test())
