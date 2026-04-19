"""Main entry point for Browse Agent Engine with browser-use + Gemini."""

import asyncio
import argparse
import logging
import sys
import os
from pathlib import Path
from typing import Optional
from datetime import datetime

# Ensure dotenv loaded
from dotenv import load_dotenv
load_dotenv()

from core.agent_manager import AgentManager, AgentInstance
from core.profile_manager import ProfileManager
from core.task_queue import TaskQueue, TaskPriority
from models.database import AgentDatabase
from models.profile import AgentProfile
from llm.gemini_config import get_llm, GeminiConfig
from ui.main_dashboard import MainDashboard, render_dashboard
from ui.agent_card import AgentCardGrid

logging.basicConfig(
    level=getattr(logging, os.getenv("LOG_LEVEL", "INFO")),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Project root for absolute paths
PROJECT_ROOT = Path(__file__).parent.resolve()


class BrowseEngine:
    """Main application class coordinating browser-use agents with Gemini LLM."""
    
    def __init__(
        self,
        db_path: str = None,
        profiles_dir: str = None,
        max_concurrent_tasks: int = 2,
        default_headless: bool = True
    ):
        # Convert relative paths to absolute
        if db_path is None:
            db_path = str(PROJECT_ROOT / "browse_engine.db")
        elif not Path(db_path).is_absolute():
            db_path = str(PROJECT_ROOT / db_path)
        
        if profiles_dir is None:
            profiles_dir = str(PROJECT_ROOT / "profiles")
        elif not Path(profiles_dir).is_absolute():
            profiles_dir = str(PROJECT_ROOT / profiles_dir)
        
        self.db = AgentDatabase(db_path)
        self.profile_manager = ProfileManager(profiles_dir)
        self.agent_manager = AgentManager(default_headless=default_headless, db=self.db)
        self.task_queue = TaskQueue(max_concurrent=max_concurrent_tasks)
        self.dashboard = MainDashboard(
            agent_manager=self.agent_manager,
            task_queue=self.task_queue
        )
        self.agent_cards = AgentCardGrid(
            agent_manager=self.agent_manager
        )
        self._running = False
        self.default_headless = default_headless  # Store for agent restore
    
    async def start(self):
        """Start all engine components."""
        logger.info("Starting Browse Agent Engine with browser-use + Gemini...")
        
        # Verify Gemini API key is available
        try:
            GeminiConfig.get_api_key()
            logger.info("Gemini API key configured")
        except ValueError as e:
            logger.error(f"Gemini configuration error: {e}")
            raise
        
        # Load persisted agents from database
        await self._load_saved_agents()
        
        await self.task_queue.start()
        self._running = True
        logger.info("Engine started successfully")
    
    async def _load_saved_agents(self):
        """Load saved agents from database on startup."""
        try:
            saved_agents = self.db.list_agents()
            logger.info(f"Found {len(saved_agents)} saved agents in database")
            
            for agent_data in saved_agents:
                try:
                    agent_id = agent_data['id']
                    
                    # Skip if agent already loaded
                    if await self.agent_manager.get_agent(agent_id):
                        logger.info(f"Agent {agent_id} already loaded, skipping")
                        continue
                    
                    # Verify profile still exists
                    profile = await self.profile_manager.get_profile(agent_data['profile_id'])
                    if not profile:
                        logger.warning(f"Skipping agent {agent_id}: profile {agent_data['profile_id']} not found")
                        continue
                    
                    # Create agent WITHOUT using create_agent (to avoid DB dup and new ID)
                    metadata = agent_data.get('metadata', {})
                    
                    # Restore agent instance directly
                    from core.agent_manager import AgentInstance
                    agent = AgentInstance(
                        id=agent_id,
                        profile_id=agent_data['profile_id'],
                        name=agent_data['name'],
                        status='idle',  # Reset to idle on restart
                        task=None,
                        current_task_description=agent_data.get('current_task'),  # Restore saved task
                        created_at=datetime.fromisoformat(agent_data['created_at']) if agent_data.get('created_at') else datetime.now(),
                        last_active=datetime.fromisoformat(agent_data['last_active']) if agent_data.get('last_active') else datetime.now(),
                        metadata=metadata,
                        browser_agent=None,  # Will be created on first task
                        llm=None,  # Will be created on first task  
                        browser=None,  # Will be created on first task
                        data_folder=metadata.get('data_folder'),
                        saved_hitl_data=metadata.get('saved_hitl_data', {})
                    )
                    
                    # Recreate data folder if it doesn't exist
                    if agent.data_folder:
                        import os
                        from pathlib import Path
                        Path(agent.data_folder).mkdir(parents=True, exist_ok=True)
                        for sub in ['images', 'text', 'downloads', 'generated']:
                            (Path(agent.data_folder) / sub).mkdir(exist_ok=True)
                    
                    self.agent_manager.agents[agent_id] = agent
                    logger.info(f"Restored agent {agent_id} ({agent.name}) with task: {agent.current_task_description or 'None'}")
                    
                except Exception as e:
                    logger.error(f"Failed to restore agent {agent_data.get('id', 'unknown')}: {e}")
                    import traceback
                    logger.error(traceback.format_exc())
            
            logger.info(f"Restored {len(self.agent_manager.agents)} agents from database")
            
        except Exception as e:
            logger.error(f"Error loading saved agents: {e}")
    
    async def stop(self):
        """Stop all engine components."""
        logger.info("Stopping Browse Agent Engine...")
        self._running = False
        
        # Close all agent browsers
        agents = await self.agent_manager.list_agents()
        for agent in agents:
            await self.agent_manager.remove_agent(agent.id)
        
        await self.task_queue.stop()
        logger.info("Engine stopped")
    
    async def create_agent(
        self, 
        profile_id: str, 
        name: str = None,
        task: str = None,
        headless: Optional[bool] = None,
        llm_model: Optional[str] = None
    ) -> AgentInstance:
        """Create a new browser-use agent with Gemini LLM."""
        # Verify profile exists
        profile = await self.profile_manager.get_profile(profile_id)
        if not profile:
            raise ValueError(f"Profile '{profile_id}' not found")
        
        # Get profile settings
        browser_settings = profile.get_browser_settings_obj()
        behavior_rules = profile.get_behavior_rules_obj()
        
        # Determine headless from profile if not specified
        if headless is None:
            headless = browser_settings.headless
        
        # Create agent with browser-use + Gemini
        agent = await self.agent_manager.create_agent(
            profile_id=profile_id,
            name=name,
            task=task,
            headless=headless,
            slow_mo=int(behavior_rules.default_delay * 1000),  # Convert to ms
            llm_model=llm_model or GeminiConfig.DEFAULT_MODEL,
            llm_temperature=behavior_rules.request_rate_limit
        )
        
        # Save to database
        self.db.save_agent({
            "id": agent.id,
            "profile_id": agent.profile_id,
            "name": agent.name,
            "status": agent.status,
            "created_at": agent.created_at.isoformat() if agent.created_at else None,
            "last_active": agent.last_active.isoformat() if agent.last_active else None,
            "metadata": {
                "llm_model": llm_model or GeminiConfig.DEFAULT_MODEL,
                "headless": headless
            }
        })
        
        logger.info(f"Created browser-use agent {agent.id} with Gemini LLM (profile: {profile_id})")
        return agent
    
    async def run_agent_task(
        self, 
        agent_id: str, 
        task: str,
        max_steps: int = 100
    ):
        """Run a natural language task with the browser-use agent."""
        logger.info(f"Running task on agent {agent_id}: {task[:80]}...")
        
        result = await self.agent_manager.run_task(
            agent_id=agent_id,
            task=task,
            max_steps=max_steps
        )
        
        # Log to database
        self.db.log_action({
            "agent_id": agent_id,
            "action_type": "llm_task",
            "details": {"task": task, "result": str(result)[:500]}
        })
        
        return result
    
    async def submit_task(
        self, 
        agent_id: str, 
        task_description: str,
        max_steps: int = 100,
        priority: TaskPriority = TaskPriority.NORMAL
    ):
        """Submit a browser automation task to the queue."""
        agent = await self.agent_manager.get_agent(agent_id)
        if not agent:
            raise ValueError(f"Agent '{agent_id}' not found")
        
        async def task_func():
            return await self.run_agent_task(agent_id, task_description, max_steps)
        
        task = await self.task_queue.submit(
            name=task_description[:50],
            func=task_func,
            agent_id=agent_id,
            priority=priority
        )
        
        logger.info(f"Submitted task {task.id} for agent {agent_id}")
        return task
    
    async def get_status(self):
        """Get full system status."""
        agent_stats = {}
        agents = await self.agent_manager.list_agents()
        for agent in agents:
            agent_stats[agent.id] = {
                "status": agent.status,
                "profile": agent.profile_id,
                "current_task": agent.current_task_description,
                "last_result": str(agent.last_result)[:200] if agent.last_result else None,
                "last_error": agent.last_error
            }
        
        return {
            "agents": {
                "count": len(agents),
                "by_status": await self.agent_manager.get_agent_count(),
                "details": agent_stats
            },
            "tasks": await self.task_queue.get_stats(),
            "database": self.db.get_stats()
        }
    
    async def run_dashboard(self, duration: float = None):
        """Run the monitoring dashboard."""
        import time
        
        start_time = time.time()
        
        while self._running:
            # Clear screen (cross-platform)
            print("\033[2J\033[H" if sys.platform != "win32" else "\n" * 50)
            
            print("=" * 60)
            print("   BROWSE AGENT ENGINE - browser-use + Gemini")
            print("=" * 60)
            
            # List agents with their status
            agents = await self.agent_manager.list_agents()
            print(f"\nAgents ({len(agents)} total):")
            print("-" * 60)
            for agent in agents:
                task_info = ""
                if agent.current_task_description:
                    task_info = f" | Task: {agent.current_task_description[:40]}..."
                print(f"  {agent.id} - {agent.name} [{agent.status}] (profile: {agent.profile_id}){task_info}")
            
            # Show task queue stats
            task_stats = await self.task_queue.get_stats()
            print(f"\nTask Queue: {task_stats['pending']} pending | {task_stats['running']} running | {task_stats['completed']} completed")
            
            print("\n" + "-" * 60)
            print("Commands: create <profile> [name], run <agent_id> <task>, agents, tasks, quit")
            print("Press Ctrl+C to stop")
            
            # Check duration
            if duration and (time.time() - start_time) > duration:
                break
            
            await asyncio.sleep(3)


def list_profiles(engine: BrowseEngine):
    """List all available profiles."""
    profiles = asyncio.run(engine.profile_manager.list_profiles())
    print("\nAvailable Profiles:")
    print("-" * 50)
    for p in profiles:
        print(f"  {p.id:12} - {p.name}")
        print(f"               {p.description[:50]}...")
    print()


def list_agents(engine: BrowseEngine):
    """List all running agents."""
    agents = asyncio.run(engine.agent_manager.list_agents())
    print("\nRunning Agents:")
    print("-" * 50)
    for a in agents:
        print(f"  {a.id} - {a.name} [{a.status}] (profile: {a.profile_id})")
    print()


async def interactive_shell(engine: BrowseEngine):
    """Run interactive command shell for browser-use + Gemini."""
    print("\n" + "=" * 60)
    print("  Browse Agent Engine - Interactive Mode")
    print("  Powered by browser-use + Gemini LLM")
    print("=" * 60)
    print("\nCommands:")
    print("  create <profile> [name] [--headless]  - Create new agent")
    print("  run <agent_id> <task_description>    - Run natural language task")
    print("  agents                               - List all agents")
    print("  tasks                                - Show task queue")
    print("  status                               - System status")
    print("  quit                                 - Exit")
    print("\nExample:")
    print('  > create researcher my_bot')
    print('  > run a1f2b3c4 "Go to google.com and search for Python tutorials"')
    print("-" * 60)
    
    while True:
        try:
            cmd_input = input("\n> ").strip()
            if not cmd_input:
                continue
            
            # Parse command with quoted strings support
            import shlex
            try:
                cmd = shlex.split(cmd_input)
            except ValueError:
                cmd = cmd_input.split()
            
            if not cmd:
                continue
            
            if cmd[0] == "quit":
                break
            
            elif cmd[0] == "profiles":
                profiles = await engine.profile_manager.list_profiles()
                print(f"\n{'ID':<15} {'Name':<20} Description")
                print("-" * 60)
                for p in profiles:
                    print(f"{p.id:<15} {p.name:<20} {p.description[:30]}...")
            
            elif cmd[0] == "agents":
                agents = await engine.agent_manager.list_agents()
                if not agents:
                    print("\nNo agents running. Create one with: create <profile>")
                else:
                    print(f"\n{'ID':<10} {'Name':<15} {'Status':<10} {'Profile':<12} {'Current Task'}")
                    print("-" * 80)
                    for a in agents:
                        task = a.current_task_description or "-"
                        if len(task) > 30:
                            task = task[:27] + "..."
                        print(f"{a.id:<10} {a.name:<15} {a.status:<10} {a.profile_id:<12} {task}")
            
            elif cmd[0] == "tasks":
                tasks = await engine.task_queue.list_tasks()
                if not tasks:
                    print("\nNo tasks in queue.")
                else:
                    print(f"\n{'ID':<10} {'Name':<30} {'Status':<10} {'Agent'}")
                    print("-" * 70)
                    for t in tasks[-15:]:
                        name = t.name[:28] + ".." if len(t.name) > 30 else t.name
                        print(f"{t.id:<10} {name:<30} {t.status.value:<10} {t.agent_id or '-'}")
            
            elif cmd[0] == "status":
                status = await engine.get_status()
                import json
                print(json.dumps(status, indent=2, default=str))
            
            elif cmd[0] == "create" and len(cmd) >= 2:
                profile_id = cmd[1]
                name = None
                headless = True
                
                # Parse optional args
                for i, arg in enumerate(cmd[2:], 2):
                    if arg == "--headless":
                        headless = True
                    elif arg == "--visible":
                        headless = False
                    elif not name and not arg.startswith("--"):
                        name = arg
                
                try:
                    agent = await engine.create_agent(profile_id, name, headless=headless)
                    print(f"\nCreated agent:")
                    print(f"  ID: {agent.id}")
                    print(f"  Name: {agent.name}")
                    print(f"  Profile: {agent.profile_id}")
                    print(f"  Browser: {'headless' if headless else 'visible'}")
                    print(f"  LLM: {GeminiConfig.DEFAULT_MODEL}")
                except ValueError as e:
                    print(f"Error: {e}")
            
            elif cmd[0] == "run" and len(cmd) >= 3:
                agent_id = cmd[1]
                task_description = " ".join(cmd[2:])
                
                agent = await engine.agent_manager.get_agent(agent_id)
                if not agent:
                    print(f"Error: Agent '{agent_id}' not found")
                    continue
                
                print(f"\nRunning task on agent {agent_id}...")
                print(f"Task: {task_description[:60]}...")
                print("(This may take a while as Gemini navigates the browser)")
                
                try:
                    result = await engine.run_agent_task(agent_id, task_description)
                    print(f"\n✓ Task completed!")
                    print(f"Result: {str(result)[:200]}...")
                except Exception as e:
                    print(f"\n✗ Task failed: {e}")
            
            else:
                print("Unknown command. Type 'quit' to exit.")
        
        except KeyboardInterrupt:
            break
        except Exception as e:
            logger.error(f"Error: {e}")
            print(f"Error: {e}")
    
    print("\nExiting...")


async def main_async():
    """Async main function."""
    parser = argparse.ArgumentParser(
        description="Browse Agent Engine - browser-use + Gemini LLM",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # List available profiles
  python main.py profiles
  
  # Create an agent with researcher profile
  python main.py create researcher --name my_bot
  
  # Run a natural language task
  python main.py run a1f2b3c4 "Go to google.com and search for AI news"
  
  # Interactive mode
  python main.py interactive
        """
    )
    parser.add_argument("--profiles-dir", default="profiles", help="Profiles directory")
    parser.add_argument("--db", default="browse_engine.db", help="Database path")
    parser.add_argument("--max-tasks", type=int, default=2, help="Max concurrent tasks")
    parser.add_argument("--headless", action="store_true", default=True, help="Run browser headless")
    parser.add_argument("--visible", action="store_true", help="Run browser in visible mode")
    
    subparsers = parser.add_subparsers(dest="command", help="Commands")
    
    # Dashboard command
    subparsers.add_parser("dashboard", help="Run monitoring dashboard")
    
    # List profiles
    subparsers.add_parser("profiles", help="List available profiles")
    
    # List agents
    subparsers.add_parser("agents", help="List running agents")
    
    # Create agent
    create_parser = subparsers.add_parser("create", help="Create a new agent")
    create_parser.add_argument("profile", help="Profile ID to use")
    create_parser.add_argument("--name", help="Agent name")
    create_parser.add_argument("--task", help="Initial task to assign")
    create_parser.add_argument("--llm-model", default=GeminiConfig.FLASH_PREVIEW, help="Gemini model to use")
    
    # Run task
    run_parser = subparsers.add_parser("run", help="Run a task on an agent")
    run_parser.add_argument("agent_id", help="Agent ID")
    run_parser.add_argument("task", help="Natural language task description")
    run_parser.add_argument("--max-steps", type=int, default=100, help="Max steps")
    
    # Interactive mode
    subparsers.add_parser("interactive", help="Run interactive shell")
    
    args = parser.parse_args()
    
    # Determine headless mode
    headless = not args.visible if args.visible else args.headless
    
    # Initialize engine
    engine = BrowseEngine(
        db_path=args.db,
        profiles_dir=args.profiles_dir,
        max_concurrent_tasks=args.max_tasks,
        default_headless=headless
    )
    
    await engine.start()
    
    try:
        if args.command == "dashboard":
            await engine.run_dashboard()
        
        elif args.command == "profiles":
            profiles = await engine.profile_manager.list_profiles()
            print("\nAvailable Profiles:")
            print("-" * 60)
            for p in profiles:
                print(f"  {p.id:<15} - {p.name}")
                print(f"    {p.description}")
            print()
        
        elif args.command == "agents":
            agents = await engine.agent_manager.list_agents()
            if not agents:
                print("\nNo agents running.")
            else:
                print("\nRunning Agents:")
                print("-" * 70)
                for a in agents:
                    task = a.current_task_description or "-"
                    print(f"  {a.id} - {a.name} [{a.status}] (profile: {a.profile_id})")
                    if task != "-":
                        print(f"    Task: {task[:50]}...")
            print()
        
        elif args.command == "create":
            agent = await engine.create_agent(
                args.profile, 
                args.name,
                task=args.task,
                headless=headless,
                llm_model=args.llm_model
            )
            print(f"\nCreated browser-use agent with Gemini LLM:")
            print(f"  ID: {agent.id}")
            print(f"  Name: {agent.name}")
            print(f"  Profile: {agent.profile_id}")
            print(f"  LLM: {args.llm_model}")
            if args.task:
                print(f"  Initial task: {args.task[:50]}...")
        
        elif args.command == "run":
            agent = await engine.agent_manager.get_agent(args.agent_id)
            if not agent:
                print(f"Error: Agent '{args.agent_id}' not found")
                return
            
            print(f"\nRunning task on agent {args.agent_id}...")
            print(f"Task: {args.task}")
            print("(Gemini is controlling the browser via browser-use)")
            print("-" * 50)
            
            result = await engine.run_agent_task(args.agent_id, args.task, args.max_steps)
            
            print("\n" + "=" * 50)
            print("Task completed!")
            print(f"Result: {str(result)[:500]}...")
        
        elif args.command == "interactive":
            await interactive_shell(engine)
        
        else:
            # Default: show help
            parser.print_help()
    
    except KeyboardInterrupt:
        print("\nShutting down...")
    except Exception as e:
        logger.error(f"Error: {e}")
        print(f"\nError: {e}")
    finally:
        await engine.stop()


def main():
    """Entry point."""
    asyncio.run(main_async())


if __name__ == "__main__":
    main()
