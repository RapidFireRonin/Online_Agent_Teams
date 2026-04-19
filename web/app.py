"""FastAPI Web Application with beautiful HTML/CSS UI."""

import asyncio
import json
import os
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware

# Load environment
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from main import BrowseEngine
from llm.gemini_config import GeminiConfig
from hitl import HITLFactory, HITLRequest, HITLType

# Global engine instance
engine: Optional[BrowseEngine] = None

# Store for scheduled/pending tasks per agent
_pending_tasks: Dict[str, List[Dict]] = {}
_scheduled_tasks: Dict[str, List[Dict]] = {}

# Get project root (parent of web/ directory)
PROJECT_ROOT = Path(__file__).parent.parent


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application lifespan."""
    global engine
    engine = BrowseEngine(
        db_path=str(PROJECT_ROOT / "browse_engine.db"),
        profiles_dir=str(PROJECT_ROOT / "profiles"),
        default_headless=True
    )
    await engine.start()
    yield
    if engine:
        await engine.stop()


app = FastAPI(
    title="Browse Agent Engine",
    description="Multi-agent browser automation with Gemini",
    version="0.1.0",
    lifespan=lifespan
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Static files
static_dir = Path(__file__).parent / "static"
static_dir.mkdir(exist_ok=True)
app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")


# ===== HTML PAGE =====

@app.get("/", response_class=HTMLResponse)
async def root():
    """Main UI page."""
    return HTMLResponse(content=HTML_TEMPLATE)


# ===== API ENDPOINTS =====

@app.get("/api/status")
async def get_status():
    """Get system status."""
    if not engine:
        return {"error": "Engine not started"}
    
    agents = await engine.agent_manager.list_agents()
    tasks = await engine.task_queue.list_tasks()
    
    return {
        "running": True,
        "agents": {
            "count": len(agents),
            "list": [
                {
                    "id": a.id,
                    "name": a.name,
                    "profile": a.profile_id,
                    "status": a.status,
                    "task": a.current_task_description,
                    "data_folder": a.data_folder,
                    "saved_hitl_count": len(a.saved_hitl_data)
                }
                for a in agents
            ]
        },
        "tasks": {
            "count": len(tasks),
            "pending": len([t for t in tasks if t.status.value == "pending"]),
            "running": len([t for t in tasks if t.status.value == "running"]),
            "completed": len([t for t in tasks if t.status.value == "completed"]),
        }
    }


@app.get("/api/profiles")
async def get_profiles():
    """Get all profiles."""
    if not engine:
        return {"profiles": []}
    
    profiles = await engine.profile_manager.list_profiles()
    return {
        "profiles": [
            {
                "id": p.id,
                "name": p.name,
                "description": p.description
            }
            for p in profiles
        ]
    }


@app.post("/api/agents")
async def create_agent(data: Dict[str, Any]):
    """Create a new agent."""
    if not engine:
        return {"error": "Engine not started"}
    
    try:
        agent = await engine.create_agent(
            profile_id=data.get("profile"),
            name=data.get("name"),
            headless=data.get("headless", True),
            llm_model=data.get("model", GeminiConfig.FLASH_PREVIEW)
        )
        return {
            "success": True,
            "agent": {
                "id": agent.id,
                "name": agent.name,
                "profile": agent.profile_id,
                "status": agent.status
            }
        }
    except Exception as e:
        return {"error": str(e)}


@app.post("/api/agents/{agent_id}/task")
async def run_task(agent_id: str, data: Dict[str, Any]):
    """Run a task on an agent."""
    if not engine:
        return {"error": "Engine not started"}
    
    try:
        result = await engine.run_agent_task(
            agent_id,
            data.get("task"),
            max_steps=data.get("max_steps", 100)
        )
        return {
            "success": True,
            "result": str(result)[:1000] if result else None
        }
    except Exception as e:
        return {"error": str(e)}


@app.delete("/api/agents/{agent_id}")
async def delete_agent(agent_id: str):
    """Delete an agent."""
    if not engine:
        return {"error": "Engine not started"}
    
    success = await engine.agent_manager.remove_agent(agent_id)
    return {"success": success}


@app.post("/api/agents/{agent_id}/hitl/save")
async def save_hitl_data(agent_id: str, data: Dict[str, Any]):
    """Save HITL data to agent for future reuse."""
    if not engine:
        return {"error": "Engine not started"}
    
    try:
        agent = await engine.agent_manager.get_agent(agent_id)
        if not agent:
            return {"error": "Agent not found"}
        
        # Add HITL data to agent's saved_hitl_data
        question = data.get("question", "")
        response = data.get("response", "")
        
        if question and response:
            agent.saved_hitl_data[question] = response
            # Update agent in DB with new HITL data
            engine.agent_manager._save_agent_to_db(agent)
            print(f"Saved HITL data for agent {agent_id}: {question[:50]}...")
            return {"success": True, "message": "HITL data saved for future use"}
        
        return {"success": False, "message": "Missing question or response"}
    except Exception as e:
        return {"error": str(e)}


@app.get("/api/agents/{agent_id}/hitl")
async def get_hitl_data(agent_id: str):
    """Get saved HITL data for an agent."""
    if not engine:
        return {"error": "Engine not started"}
    
    try:
        agent = await engine.agent_manager.get_agent(agent_id)
        if not agent:
            return {"error": "Agent not found"}
        
        return {"saved_hitl_data": agent.saved_hitl_data}
    except Exception as e:
        return {"error": str(e)}


@app.post("/api/agents/{agent_id}/task/save")
async def save_task(agent_id: str, data: Dict[str, Any]):
    """Save a task without running it."""
    if not engine:
        return {"error": "Engine not started"}
    
    if agent_id not in _pending_tasks:
        _pending_tasks[agent_id] = []
    
    task_data = {
        "task": data.get("task"),
        "max_steps": data.get("max_steps", 100),
        "saved_at": datetime.now().isoformat(),
        "status": "pending"
    }
    
    _pending_tasks[agent_id].append(task_data)
    
    return {
        "success": True,
        "message": "Task saved successfully",
        "task": task_data
    }


@app.post("/api/agents/{agent_id}/schedule")
async def schedule_task(agent_id: str, data: Dict[str, Any]):
    """Schedule a task for future execution."""
    if not engine:
        return {"error": "Engine not started"}
    
    schedule_config = data.get("schedule", {})
    
    task_data = {
        "task": data.get("task"),
        "max_steps": data.get("max_steps", 100),
        "schedule": {
            "type": schedule_config.get("type", "once"),
            "run_at": schedule_config.get("run_at"),
            "interval_minutes": schedule_config.get("interval_minutes", 60),
            "enabled": schedule_config.get("enabled", True)
        },
        "created_at": datetime.now().isoformat(),
        "status": "scheduled"
    }
    
    if agent_id not in _scheduled_tasks:
        _scheduled_tasks[agent_id] = []
    
    _scheduled_tasks[agent_id].append(task_data)
    
    # Log to console for visibility
    print(f"[SCHEDULER] Task scheduled for agent {agent_id}:")
    print(f"  Task: {task_data['task'][:60]}...")
    print(f"  Schedule: {task_data['schedule']}")
    
    return {
        "success": True,
        "message": "Task scheduled successfully",
        "task": task_data
    }


@app.get("/api/agents/{agent_id}/tasks")
async def get_agent_tasks(agent_id: str):
    """Get pending and scheduled tasks for an agent."""
    return {
        "pending": _pending_tasks.get(agent_id, []),
        "scheduled": _scheduled_tasks.get(agent_id, [])
    }


@app.get("/api/tasks")
async def get_tasks():
    """Get all tasks."""
    if not engine:
        return {"tasks": []}
    
    tasks = await engine.task_queue.list_tasks()
    return {
        "tasks": [
            {
                "id": t.id,
                "name": t.name,
                "status": t.status.value,
                "agent_id": t.agent_id,
                "created_at": t.created_at.isoformat() if t.created_at else None
            }
            for t in sorted(tasks, key=lambda x: x.created_at or datetime.min, reverse=True)[:20]
        ]
    }


@app.post("/api/hitl")
async def send_hitl(data: Dict[str, Any]):
    """Send HITL request."""
    try:
        hitl_type = HITLType(data.get("type", "input"))
        request = HITLRequest(
            type=hitl_type,
            title=data.get("title", "Input Required"),
            message=data.get("message", ""),
            agent_id=data.get("agent_id", "unknown"),
            agent_name=data.get("agent_name", "Agent"),
            options=data.get("options", []),
            timeout_seconds=data.get("timeout", 300)
        )
        
        provider = HITLFactory.create_default()
        async with provider:
            response = await provider.send_request(request)
        
        return {
            "success": True,
            "approved": response.approved,
            "data": response.response_data
        }
    except Exception as e:
        return {"error": str(e)}


# ===== WEBSOCKET =====

class ConnectionManager:
    """Manage WebSocket connections."""
    
    def __init__(self):
        self.active_connections: List[WebSocket] = []
    
    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)
    
    def disconnect(self, websocket: WebSocket):
        self.active_connections.remove(websocket)
    
    async def broadcast(self, message: Dict):
        """Broadcast message to all clients."""
        disconnected = []
        for connection in self.active_connections:
            try:
                await connection.send_json(message)
            except:
                disconnected.append(connection)
        
        for conn in disconnected:
            if conn in self.active_connections:
                self.active_connections.remove(conn)


manager = ConnectionManager()


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """WebSocket for real-time updates."""
    await manager.connect(websocket)
    try:
        while True:
            data = await websocket.receive_text()
            try:
                msg = json.loads(data)
                if msg.get("action") == "ping":
                    await websocket.send_json({"type": "pong"})
            except:
                pass
    except WebSocketDisconnect:
        manager.disconnect(websocket)


# ===== HTML TEMPLATE =====

HTML_TEMPLATE = '''
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Browse Agent Engine - browser-use + Gemini 3.x</title>
    <style>
        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }
        
        :root {
            --bg-primary: #0f0f1a;
            --bg-secondary: #1e1e2e;
            --bg-card: #313244;
            --bg-hover: #45475a;
            
            --accent-blue: #89b4fa;
            --accent-green: #a6e3a1;
            --accent-red: #f38ba8;
            --accent-yellow: #fab387;
            --accent-purple: #cba6f7;
            
            --text-primary: #cdd6f4;
            --text-secondary: #a6adc8;
            --text-muted: #6c7086;
            
            --border-color: #585b70;
            --shadow: 0 4px 20px rgba(0,0,0,0.3);
        }
        
        body {
            font-family: 'Segoe UI', system-ui, -apple-system, sans-serif;
            background: var(--bg-primary);
            color: var(--text-primary);
            min-height: 100vh;
            line-height: 1.6;
        }
        
        /* Layout */
        .container {
            display: grid;
            grid-template-columns: 260px 1fr;
            min-height: 100vh;
        }
        
        /* Sidebar */
        .sidebar {
            background: var(--bg-secondary);
            border-right: 1px solid var(--border-color);
            padding: 24px 16px;
            display: flex;
            flex-direction: column;
            gap: 24px;
        }
        
        .logo {
            display: flex;
            align-items: center;
            gap: 12px;
            padding-bottom: 20px;
            border-bottom: 1px solid var(--border-color);
        }
        
        .logo-icon {
            width: 44px;
            height: 44px;
            background: linear-gradient(135deg, var(--accent-blue), var(--accent-purple));
            border-radius: 12px;
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 24px;
        }
        
        .logo-text h1 {
            font-size: 18px;
            font-weight: 700;
            color: var(--text-primary);
        }
        
        .logo-text span {
            font-size: 12px;
            color: var(--text-secondary);
        }
        
        .nav-section {
            display: flex;
            flex-direction: column;
            gap: 8px;
        }
        
        .nav-section h3 {
            font-size: 11px;
            text-transform: uppercase;
            letter-spacing: 1px;
            color: var(--text-muted);
            padding: 0 12px;
        }
        
        .nav-btn {
            display: flex;
            align-items: center;
            gap: 12px;
            padding: 12px 16px;
            border: none;
            background: transparent;
            color: var(--text-secondary);
            font-size: 14px;
            border-radius: 8px;
            cursor: pointer;
            transition: all 0.2s ease;
        }
        
        .nav-btn:hover {
            background: var(--bg-hover);
            color: var(--text-primary);
        }
        
        .nav-btn.active {
            background: var(--accent-blue);
            color: var(--bg-secondary);
        }
        
        .nav-btn .icon {
            font-size: 18px;
            width: 24px;
            text-align: center;
        }
        
        /* Main Content */
        .main {
            display: flex;
            flex-direction: column;
            overflow: hidden;
        }
        
        .header {
            display: flex;
            align-items: center;
            justify-content: space-between;
            padding: 20px 32px;
            border-bottom: 1px solid var(--border-color);
            background: var(--bg-secondary);
        }
        
        .header h2 {
            font-size: 24px;
            font-weight: 600;
        }
        
        .status-bar {
            display: flex;
            align-items: center;
            gap: 8px;
            padding: 6px 14px;
            background: var(--bg-card);
            border-radius: 20px;
            font-size: 13px;
        }
        
        .status-dot {
            width: 8px;
            height: 8px;
            border-radius: 50%;
            background: var(--accent-green);
            animation: pulse 2s infinite;
        }
        
        @keyframes pulse {
            0%, 100% { opacity: 1; }
            50% { opacity: 0.5; }
        }
        
        .content {
            flex: 1;
            padding: 32px;
            overflow-y: auto;
        }
        
        /* Cards */
        .card-grid {
            display: grid;
            grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
            gap: 20px;
            margin-bottom: 32px;
        }
        
        .stat-card {
            background: var(--bg-card);
            border-radius: 16px;
            padding: 24px;
            border: 1px solid var(--border-color);
            transition: all 0.2s ease;
        }
        
        .stat-card:hover {
            border-color: var(--accent-blue);
            transform: translateY(-2px);
        }
        
        .stat-card .icon {
            width: 48px;
            height: 48px;
            border-radius: 12px;
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 24px;
            margin-bottom: 16px;
        }
        
        .stat-card.blue .icon { background: rgba(137, 180, 250, 0.2); }
        .stat-card.green .icon { background: rgba(166, 227, 161, 0.2); }
        .stat-card.yellow .icon { background: rgba(250, 179, 135, 0.2); }
        .stat-card.purple .icon { background: rgba(203, 166, 247, 0.2); }
        
        .stat-card h3 {
            font-size: 32px;
            font-weight: 700;
            margin-bottom: 4px;
        }
        
        .stat-card p {
            color: var(--text-secondary);
            font-size: 14px;
        }
        
        /* Tables */
        .section {
            background: var(--bg-card);
            border-radius: 16px;
            border: 1px solid var(--border-color);
            overflow: hidden;
            margin-bottom: 24px;
        }
        
        .section-header {
            display: flex;
            align-items: center;
            justify-content: space-between;
            padding: 20px 24px;
            border-bottom: 1px solid var(--border-color);
        }
        
        .section-header h3 {
            font-size: 18px;
            font-weight: 600;
        }
        
        .btn {
            display: inline-flex;
            align-items: center;
            gap: 8px;
            padding: 10px 18px;
            border: none;
            border-radius: 8px;
            font-size: 14px;
            font-weight: 500;
            cursor: pointer;
            transition: all 0.2s ease;
        }
        
        .btn-primary {
            background: var(--accent-blue);
            color: var(--bg-secondary);
        }
        
        .btn-primary:hover {
            background: #74a0e8;
            transform: translateY(-1px);
        }
        
        .btn-danger {
            background: var(--accent-red);
            color: var(--bg-secondary);
        }
        
        .btn-secondary {
            background: var(--bg-hover);
            color: var(--text-primary);
        }
        
        .btn-secondary:hover {
            background: var(--border-color);
        }
        
        /* Table */
        .table-container {
            overflow-x: auto;
        }
        
        table {
            width: 100%;
            border-collapse: collapse;
        }
        
        th {
            text-align: left;
            padding: 14px 24px;
            font-size: 12px;
            text-transform: uppercase;
            letter-spacing: 0.5px;
            color: var(--text-muted);
            font-weight: 600;
            border-bottom: 1px solid var(--border-color);
        }
        
        td {
            padding: 16px 24px;
            border-bottom: 1px solid var(--border-color);
            font-size: 14px;
        }
        
        tr:last-child td {
            border-bottom: none;
        }
        
        tr:hover td {
            background: var(--bg-hover);
        }
        
        .status-badge {
            display: inline-flex;
            align-items: center;
            gap: 6px;
            padding: 4px 12px;
            border-radius: 20px;
            font-size: 12px;
            font-weight: 500;
        }
        
        .status-idle {
            background: rgba(166, 227, 161, 0.15);
            color: var(--accent-green);
        }
        
        .status-running {
            background: rgba(137, 180, 250, 0.15);
            color: var(--accent-blue);
        }
        
        .status-error {
            background: rgba(243, 139, 168, 0.15);
            color: var(--accent-red);
        }
        
        /* Modal */
        .modal-overlay {
            position: fixed;
            top: 0;
            left: 0;
            right: 0;
            bottom: 0;
            background: rgba(15, 15, 26, 0.8);
            backdrop-filter: blur(8px);
            display: flex;
            align-items: center;
            justify-content: center;
            z-index: 1000;
            opacity: 0;
            visibility: hidden;
            transition: all 0.3s ease;
        }
        
        .modal-overlay.active {
            opacity: 1;
            visibility: visible;
        }
        
        .modal {
            background: var(--bg-card);
            border-radius: 20px;
            border: 1px solid var(--border-color);
            width: 90%;
            max-width: 500px;
            max-height: 90vh;
            overflow-y: auto;
            transform: scale(0.9);
            transition: all 0.3s ease;
        }
        
        .modal-overlay.active .modal {
            transform: scale(1);
        }
        
        .modal-header {
            padding: 24px 28px;
            border-bottom: 1px solid var(--border-color);
        }
        
        .modal-header h3 {
            font-size: 20px;
            font-weight: 600;
        }
        
        .modal-body {
            padding: 28px;
        }
        
        .form-group {
            margin-bottom: 20px;
        }
        
        .form-group label {
            display: block;
            margin-bottom: 8px;
            font-size: 14px;
            font-weight: 500;
            color: var(--text-secondary);
        }
        
        .form-group input,
        .form-group select,
        .form-group textarea {
            width: 100%;
            padding: 12px 16px;
            background: var(--bg-secondary);
            border: 1px solid var(--border-color);
            border-radius: 10px;
            color: var(--text-primary);
            font-size: 14px;
            font-family: inherit;
            transition: all 0.2s ease;
        }
        
        .form-group input:focus,
        .form-group select:focus,
        .form-group textarea:focus {
            outline: none;
            border-color: var(--accent-blue);
        }
        
        .form-group textarea {
            min-height: 100px;
            resize: vertical;
        }
        
        .checkbox-group {
            display: flex;
            align-items: center;
            gap: 12px;
            padding: 8px 0;
        }
        
        .checkbox-group input[type="checkbox"] {
            width: 20px;
            height: 20px;
            accent-color: var(--accent-blue);
        }
        
        .modal-footer {
            display: flex;
            gap: 12px;
            justify-content: flex-end;
            padding: 20px 28px;
            border-top: 1px solid var(--border-color);
        }
        
        /* Tabs */
        .tabs {
            display: flex;
            gap: 8px;
            padding: 0 24px;
            border-bottom: 1px solid var(--border-color);
        }
        
        .tab {
            padding: 12px 20px;
            border: none;
            background: transparent;
            color: var(--text-secondary);
            font-size: 14px;
            font-weight: 500;
            cursor: pointer;
            border-bottom: 2px solid transparent;
            margin-bottom: -1px;
            transition: all 0.2s ease;
        }
        
        .tab:hover {
            color: var(--text-primary);
        }
        
        .tab.active {
            color: var(--accent-blue);
            border-bottom-color: var(--accent-blue);
        }
        
        .tab-content {
            display: none;
        }
        
        .tab-content.active {
            display: block;
        }
        
        /* Log */
        .log-container {
            background: var(--bg-secondary);
            border-radius: 12px;
            padding: 20px;
            font-family: 'JetBrains Mono', 'Fira Code', monospace;
            font-size: 13px;
            line-height: 1.8;
            max-height: 400px;
            overflow-y: auto;
            color: var(--text-secondary);
        }
        
        .log-entry {
            margin-bottom: 4px;
        }
        
        .log-time {
            color: var(--text-muted);
        }
        
        .log-info { color: var(--accent-blue); }
        .log-success { color: var(--accent-green); }
        .log-error { color: var(--accent-red); }
        .log-warning { color: var(--accent-yellow); }
        
        /* Empty State */
        .empty-state {
            text-align: center;
            padding: 60px 20px;
            color: var(--text-secondary);
        }
        
        .empty-state .icon {
            font-size: 48px;
            margin-bottom: 16px;
            opacity: 0.5;
        }
        
        .hidden {
            display: none !important;
        }
        
        /* Responsive */
        @media (max-width: 768px) {
            .container {
                grid-template-columns: 1fr;
            }
            .sidebar {
                display: none;
            }
        }
    </style>
</head>
<body>
    <div class="container">
        <aside class="sidebar">
            <div class="logo">
                <div class="logo-icon">🌐</div>
                <div class="logo-text">
                    <h1>Browse Agent</h1>
                    <span>Gemini 3.x + browser-use</span>
                </div>
            </div>
            
            <nav class="nav-section">
                <h3>Navigation</h3>
                <button class="nav-btn active" data-view="dashboard">
                    <span class="icon">📊</span> Dashboard
                </button>
                <button class="nav-btn" data-view="agents">
                    <span class="icon">🤖</span> Agents
                </button>
                <button class="nav-btn" data-view="tasks">
                    <span class="icon">📋</span> Tasks
                </button>
                <button class="nav-btn" data-view="profiles">
                    <span class="icon">👤</span> Profiles
                </button>
                <button class="nav-btn" data-view="logs">
                    <span class="icon">📝</span> Logs
                </button>
            </nav>
            
            <nav class="nav-section" style="margin-top: auto;">
                <h3>Actions</h3>
                <button class="nav-btn" onclick="showCreateAgentModal()">
                    <span class="icon">➕</span> New Agent
                </button>
            </nav>
        </aside>
        
        <main class="main">
            <header class="header">
                <h2 id="page-title">Dashboard</h2>
                <div class="status-bar">
                    <div class="status-dot"></div>
                    <span id="connection-status">Connected</span>
                </div>
            </header>
            
            <div class="content">
                <!-- Dashboard View -->
                <div id="dashboard-view" class="view">
                    <div class="card-grid">
                        <div class="stat-card blue">
                            <div class="icon">🤖</div>
                            <h3 id="stat-agents">0</h3>
                            <p>Active Agents</p>
                        </div>
                        <div class="stat-card green">
                            <div class="icon">✅</div>
                            <h3 id="stat-tasks">0</h3>
                            <p>Tasks Completed</p>
                        </div>
                        <div class="stat-card yellow">
                            <div class="icon">⏳</div>
                            <h3 id="stat-pending">0</h3>
                            <p>Pending Tasks</p>
                        </div>
                        <div class="stat-card purple">
                            <div class="icon">⚡</div>
                            <h3 id="stat-running">0</h3>
                            <p>Running Tasks</p>
                        </div>
                    </div>
                    
                    <div class="section">
                        <div class="section-header">
                            <h3>🚀 Quick Start</h3>
                        </div>
                        <div class="modal-body" style="padding: 28px;">
                            <p style="margin-bottom: 20px; color: var(--text-secondary);">
                                Welcome to Browse Agent Engine! This system uses Gemini LLM to control browsers autonomously.
                            </p>
                            <div style="display: flex; gap: 12px; flex-wrap: wrap;">
                                <button class="btn btn-primary" onclick="showCreateAgentModal()">
                                    🤖 Create Your First Agent
                                </button>
                                <button class="btn btn-secondary" onclick="switchView(\'agents\')">
                                    📋 View Agents
                                </button>
                            </div>
                        </div>
                    </div>
                </div>
                
                <!-- Agents View -->
                <div id="agents-view" class="view hidden">
                    <div class="section">
                        <div class="section-header">
                            <h3>🤖 Agents</h3>
                            <button class="btn btn-primary" onclick="showCreateAgentModal()">
                                ➕ Create Agent
                            </button>
                        </div>
                        <div class="table-container">
                            <table id="agents-table">
                                <thead>
                                    <tr>
                                        <th>ID</th>
                                        <th>Name</th>
                                        <th>Profile</th>
                                        <th>Status</th>
                                        <th>Current Task</th>
                                        <th>Actions</th>
                                    </tr>
                                </thead>
                                <tbody id="agents-tbody">
                                    <tr><td colspan="7" class="empty-state">No agents yet. Create one to get started!</td></tr>
                                </tbody>
                            </table>
                        </div>
                    </div>
                </div>
                
                <!-- Tasks View -->
                <div id="tasks-view" class="view hidden">
                    <div class="section">
                        <div class="section-header">
                            <h3>📋 Task Queue</h3>
                        </div>
                        <div class="table-container">
                            <table id="tasks-table">
                                <thead>
                                    <tr>
                                        <th>ID</th>
                                        <th>Task</th>
                                        <th>Status</th>
                                        <th>Agent</th>
                                        <th>Created</th>
                                    </tr>
                                </thead>
                                <tbody id="tasks-tbody">
                                    <tr><td colspan="5" class="empty-state">No tasks in queue</td></tr>
                                </tbody>
                            </table>
                        </div>
                    </div>
                </div>
                
                <!-- Profiles View -->
                <div id="profiles-view" class="view hidden">
                    <div class="section">
                        <div class="section-header">
                            <h3>👤 Agent Profiles</h3>
                        </div>
                        <div class="table-container">
                            <table id="profiles-table">
                                <thead>
                                    <tr>
                                        <th>ID</th>
                                        <th>Name</th>
                                        <th>Description</th>
                                    </tr>
                                </thead>
                                <tbody id="profiles-tbody">
                                    <tr><td colspan="3" class="empty-state">Loading profiles...</td></tr>
                                </tbody>
                            </table>
                        </div>
                    </div>
                </div>
                
                <!-- Logs View -->
                <div id="logs-view" class="view hidden">
                    <div class="section">
                        <div class="section-header">
                            <h3>📝 System Logs</h3>
                            <button class="btn btn-secondary" onclick="clearLogs()">Clear</button>
                        </div>
                        <div class="log-container" id="log-container">
                            <div class="log-entry"><span class="log-time">--:--:--</span> System ready...</div>
                        </div>
                    </div>
                </div>
            </div>
        </main>
    </div>
    
    <!-- Create Agent Modal -->
    <div class="modal-overlay" id="create-agent-modal">
        <div class="modal">
            <div class="modal-header">
                <h3>🤖 Create New Agent</h3>
            </div>
            <div class="modal-body">
                <div class="form-group">
                    <label>Agent Name</label>
                    <input type="text" id="agent-name" placeholder="My Research Bot" value="Agent-1">
                </div>
                <div class="form-group">
                    <label>Profile</label>
                    <select id="agent-profile">
                        <option value="">Loading profiles...</option>
                    </select>
                </div>
                <div class="form-group">
                    <label>Gemini Model</label>
                    <select id="agent-model">
                        <option value="gemini-3-flash-preview">gemini-3-flash-preview (Fast)</option>
                        <option value="gemini-3.1-pro-preview">gemini-3.1-pro-preview (Powerful)</option>
                        <option value="gemini-3.1-flash-lite-preview">gemini-3.1-flash-lite-preview (Light)</option>
                    </select>
                </div>
                <div class="form-group checkbox-group">
                    <input type="checkbox" id="agent-headless" checked>
                    <label for="agent-headless" style="margin: 0;">Run headless (no visible browser)</label>
                </div>
            </div>
            <div class="modal-footer">
                <button class="btn btn-secondary" onclick="hideModal(\'create-agent-modal\')">Cancel</button>
                <button class="btn btn-primary" onclick="createAgent()">Create Agent</button>
            </div>
        </div>
    </div>
    
    <!-- Run Task Modal -->
    <div class="modal-overlay" id="run-task-modal">
        <div class="modal" style="max-width: 700px;">
            <div class="modal-header">
                <h3>🚀 Setup & Run Task</h3>
            </div>
            <div class="modal-body">
                <div class="form-group">
                    <label>Agent ID</label>
                    <input type="text" id="task-agent-id" readonly>
                </div>
                <div class="form-group">
                    <label>Task Description</label>
                    <textarea id="task-description" rows="4" placeholder="e.g., Go to google.com and search for Python tutorials"></textarea>
                    <small style="color: var(--text-muted); display: block; margin-top: 4px;">Define the task here first, then run it when ready</small>
                </div>
                <div class="form-group">
                    <label>Max Steps</label>
                    <input type="number" id="task-max-steps" value="100" min="10" max="500">
                </div>
                
                <!-- Scheduler Section -->
                <div class="form-group" style="margin-top: 20px; padding-top: 20px; border-top: 1px solid var(--border-color);">
                    <label style="display: flex; align-items: center; gap: 8px;">
                        <input type="checkbox" id="enable-scheduler" onchange="toggleScheduler()">
                        <span>Enable Scheduler (Optional)</span>
                    </label>
                    <small style="color: var(--text-muted); display: block; margin-top: 4px;">Schedule this and future tasks to run automatically</small>
                </div>
                
                <div id="scheduler-config" style="display: none;">
                    <div class="form-group">
                        <label>Schedule Type</label>
                        <select id="schedule-type">
                            <option value="once">Run Once (at specific time)</option>
                            <option value="interval">Recurring Interval</option>
                            <option value="daily">Daily</option>
                            <option value="weekly">Weekly</option>
                        </select>
                    </div>
                    <div class="form-group">
                        <label>Run At (for "once" or first run)</label>
                        <input type="datetime-local" id="schedule-time">
                    </div>
                    <div class="form-group" id="interval-config" style="display: none;">
                        <label>Interval (minutes)</label>
                        <input type="number" id="schedule-interval" value="60" min="5" max="10080">
                    </div>
                    <div class="form-group">
                        <label style="display: flex; align-items: center; gap: 8px;">
                            <input type="checkbox" id="schedule-enabled" checked>
                            <span>Schedule Active</span>
                        </label>
                    </div>
                </div>
            </div>
            <div class="modal-footer" style="justify-content: space-between;">
                <div>
                    <button class="btn btn-secondary" onclick="hideModal(\'run-task-modal\')">Cancel</button>
                </div>
                <div style="display: flex; gap: 10px;">
                    <button class="btn btn-primary" onclick="saveTask()" style="background: var(--accent-purple);">
                        💾 Save Task
                    </button>
                    <button class="btn btn-primary" onclick="runTask()">
                        ▶️ Run Now
                    </button>
                </div>
            </div>
        </div>
    </div>
    
    <!-- Edit Task Modal -->
    <div class="modal-overlay" id="edit-task-modal">
        <div class="modal">
            <div class="modal-header">
                <h3>✏️ Edit Task</h3>
            </div>
            <div class="modal-body">
                <div class="form-group">
                    <label>Agent ID</label>
                    <input type="text" id="edit-task-agent-id" readonly>
                </div>
                <div class="form-group">
                    <label>Task Description</label>
                    <textarea id="edit-task-description" rows="4" placeholder="Enter task description..."></textarea>
                </div>
                <div class="form-group">
                    <label>Max Steps</label>
                    <input type="number" id="edit-task-max-steps" value="100" min="10" max="500">
                </div>
            </div>
            <div class="modal-footer">
                <button class="btn btn-secondary" onclick="hideModal(\'edit-task-modal\')">Cancel</button>
                <button class="btn btn-primary" onclick="saveTaskEdit()">💾 Save Task</button>
            </div>
        </div>
    </div>
    
    <script>
        // State
        let ws = null;
        let reconnectInterval = null;
        let currentAgentId = null;
        
        // Initialize
        document.addEventListener(\'DOMContentLoaded\', () => {
            loadProfiles();
            refreshData();
            connectWebSocket();
            setupNavigation();
            
            // Auto-refresh every 5 seconds
            setInterval(refreshData, 5000);
        });
        
        // WebSocket
        function connectWebSocket() {
            const wsUrl = `ws://${window.location.host}/ws`;
            ws = new WebSocket(wsUrl);
            
            ws.onopen = () => {
                log(\'WebSocket connected\', \'info\');
                document.getElementById(\'connection-status\').textContent = \'Connected\';
                document.querySelector(\'.status-dot\').style.background = \'var(--accent-green)\';
            };
            
            ws.onclose = () => {
                log(\'WebSocket disconnected\', \'warning\');
                document.getElementById(\'connection-status\').textContent = \'Disconnected\';
                document.querySelector(\'.status-dot\').style.background = \'var(--accent-red)\';
                
                // Reconnect after 3 seconds
                setTimeout(connectWebSocket, 3000);
            };
            
            ws.onmessage = (event) => {
                const data = JSON.parse(event.data);
                handleWebSocketMessage(data);
            };
        }
        
        function handleWebSocketMessage(data) {
            if (data.type === \'agent_update\' || data.type === \'task_update\') {
                refreshData();
            }
        }
        
        // Navigation
        function setupNavigation() {
            document.querySelectorAll(\'.nav-btn[data-view]\').forEach(btn => {
                btn.addEventListener(\'click\', () => {
                    const view = btn.dataset.view;
                    switchView(view);
                });
            });
        }
        
        function switchView(view) {
            // Update nav buttons
            document.querySelectorAll(\'.nav-btn[data-view]').forEach(btn => {
                btn.classList.remove(\'active\');
                if (btn.dataset.view === view) btn.classList.add(\'active\');
            });
            
            // Update views
            document.querySelectorAll(\'.view\').forEach(v => v.classList.add(\'hidden\'));
            document.getElementById(`${view}-view`).classList.remove(\'hidden\');
            
            // Update title
            const titles = {
                dashboard: \'Dashboard\',
                agents: \'Agents\',
                tasks: \'Tasks\',
                profiles: \'Profiles\',
                logs: \'Logs\'
            };
            document.getElementById(\'page-title\').textContent = titles[view];
            
            // Refresh data for the view
            if (view === \'agents\') loadAgents();
            if (view === \'tasks\') loadTasks();
            if (view === \'profiles\') loadProfiles();
        }
        
        // Data Loading
        async function refreshData() {
            try {
                const response = await fetch(\'/api/status\');
                const data = await response.json();
                
                if (data.error) {
                    log(data.error, \'error\');
                    return;
                }
                
                document.getElementById(\'stat-agents\').textContent = data.agents.count;
                document.getElementById(\'stat-tasks\').textContent = data.tasks.completed;
                document.getElementById(\'stat-pending\').textContent = data.tasks.pending;
                document.getElementById(\'stat-running\').textContent = data.tasks.running;
                
                // Refresh tables if visible
                if (!document.getElementById(\'agents-view\').classList.contains(\'hidden\')) {
                    renderAgentsTable(data.agents.list);
                }
            } catch (err) {
                log(`Failed to refresh: ${err.message}`, \'error\');
            }
        }
        
        async function loadAgents() {
            await refreshData();
        }
        
        async function loadTasks() {
            try {
                const response = await fetch(\'/api/tasks\');
                const data = await response.json();
                renderTasksTable(data.tasks);
            } catch (err) {
                log(`Failed to load tasks: ${err.message}`, \'error\');
            }
        }
        
        async function loadProfiles() {
            try {
                const response = await fetch(\'/api/profiles\');
                const data = await response.json();
                
                // Update profiles table
                renderProfilesTable(data.profiles);
                
                // Update create agent modal dropdown
                const select = document.getElementById(\'agent-profile\');
                select.innerHTML = \'\';
                
                if (data.profiles.length === 0) {
                    select.innerHTML = \'<option value="">No profiles found</option>\';
                } else {
                    data.profiles.forEach(p => {
                        const option = document.createElement(\'option\');
                        option.value = p.id;
                        option.textContent = `${p.name} (${p.id})`;
                        select.appendChild(option);
                    });
                }
            } catch (err) {
                log(`Failed to load profiles: ${err.message}`, \'error\');
            }
        }
        
        // Rendering
        function renderAgentsTable(agents) {
            const tbody = document.getElementById(\'agents-tbody\');
            
            if (agents.length === 0) {
                tbody.innerHTML = \'<tr><td colspan="7" class="empty-state">No agents yet. Create one to get started!</td></tr>\';
                return;
            }
            
            tbody.innerHTML = agents.map(a => `
                <tr>
                    <td>${a.id}</td>
                    <td>${a.name}</td>
                    <td>${a.profile}</td>
                    <td><span class="status-badge status-${a.status}">${a.status}</span></td>
                    <td>
                        <div style="max-width: 250px; overflow: hidden; text-overflow: ellipsis;">${a.task || \'-\'}</div>
                        ${a.data_folder ? `<small style="color: var(--text-muted);">📁 ${a.data_folder.split(\'/\').pop() || a.data_folder.split(\'\\\\\').pop()}</small>` : \'\'}
                    </td>
                    <td>
                        <button class="btn btn-secondary" onclick="showEditTaskModal(\'${a.id}\', \'${(a.task || \'\').replace(/\\\'/g, "\\\\\'")}\')" style="padding: 6px 12px; font-size: 12px;">✏️ Edit</button>
                        <button class="btn btn-primary" onclick="runAgentTask(\'${a.id}\', \'${(a.task || \'\').replace(/\\\'/g, "\\\\\'")}\')" style="padding: 6px 12px; font-size: 12px; margin-left: 4px;">▶️ Run</button>
                        <button class="btn btn-success" onclick="showRunTaskModal(\'${a.id}\')" style="padding: 6px 12px; font-size: 12px; margin-left: 4px;" title="Setup new task">🆕 New</button>
                        <button class="btn btn-danger" onclick="deleteAgent(\'${a.id}\')" style="padding: 6px 12px; font-size: 12px; margin-left: 4px;">🗑️</button>
                    </td>
                </tr>
            `).join(\'\');
        }
        
        function renderTasksTable(tasks) {
            const tbody = document.getElementById(\'tasks-tbody\');
            
            if (tasks.length === 0) {
                tbody.innerHTML = \'<tr><td colspan="5" class="empty-state">No tasks in queue</td></tr>\';
                return;
            }
            
            tbody.innerHTML = tasks.map(t => `
                <tr>
                    <td>${t.id}</td>
                    <td>${t.name}</td>
                    <td><span class="status-badge status-${t.status}">${t.status}</span></td>
                    <td>${t.agent_id || \'-\'}</td>
                    <td>${new Date(t.created_at).toLocaleString()}</td>
                </tr>
            `).join(\'\');
        }
        
        function renderProfilesTable(profiles) {
            const tbody = document.getElementById(\'profiles-tbody\');
            
            if (profiles.length === 0) {
                tbody.innerHTML = \'<tr><td colspan="3" class="empty-state">No profiles found</td></tr>\';
                return;
            }
            
            tbody.innerHTML = profiles.map(p => `
                <tr>
                    <td>${p.id}</td>
                    <td>${p.name}</td>
                    <td>${p.description}</td>
                </tr>
            `).join(\'\');
        }
        
        // Actions
        function showCreateAgentModal() {
            document.getElementById(\'create-agent-modal\').classList.add(\'active\');
            loadProfiles(); // Refresh profiles
        }
        
        function showRunTaskModal(agentId) {
            currentAgentId = agentId;
            document.getElementById(\'task-agent-id\').value = agentId;
            document.getElementById(\'run-task-modal\').classList.add(\'active\');
        }
        
        function showEditTaskModal(agentId, currentTask) {
            document.getElementById(\'edit-task-agent-id\').value = agentId;
            document.getElementById(\'edit-task-description\').value = currentTask || \'\';
            document.getElementById(\'edit-task-modal\').classList.add(\'active\');
        }
        
        async function saveTaskEdit() {
            const agentId = document.getElementById(\'edit-task-agent-id\').value;
            const task = document.getElementById(\'edit-task-description\').value;
            const maxSteps = parseInt(document.getElementById(\'edit-task-max-steps\').value);
            
            if (!task.trim()) {
                alert(\'Please enter a task description\');
                return;
            }
            
            try {
                const response = await fetch(`/api/agents/${agentId}/task/save`, {
                    method: \'POST\',
                    headers: { \'Content-Type\': \'application/json\' },
                    body: JSON.stringify({ task, max_steps: maxSteps })
                });
                
                const data = await response.json();
                
                if (data.error) {
                    log(`Failed to save task: ${data.error}`, \'error\');
                    alert(\'Failed: \' + data.error);
                } else {
                    log(`Task updated for agent ${agentId}`, \'success\');
                    hideModal(\'edit-task-modal\');
                    refreshData();
                }
            } catch (err) {
                log(`Save error: ${err.message}`, \'error\');
                alert(\'Error: \' + err.message);
            }
        }
        
        // Scheduler functions
        function toggleScheduler() {
            const enabled = document.getElementById(\'enable-scheduler\').checked;
            const configDiv = document.getElementById(\'scheduler-config\');
            configDiv.style.display = enabled ? \'block\' : \'none\';
            
            // Set default time to now + 1 hour
            if (enabled && !document.getElementById(\'schedule-time\').value) {
                const now = new Date();
                now.setHours(now.getHours() + 1);
                now.setMinutes(0);
                const isoString = now.toISOString().slice(0, 16);
                document.getElementById(\'schedule-time\').value = isoString;
            }
        }
        
        // Show/hide interval config based on schedule type
        document.getElementById(\'schedule-type\')?.addEventListener(\'change\', function() {
            const intervalConfig = document.getElementById(\'interval-config\');
            intervalConfig.style.display = this.value === \'interval\' ? \'block\' : \'none\';
        });
        
        async function saveTask() {
            const agentId = document.getElementById(\'task-agent-id\').value;
            const task = document.getElementById(\'task-description\').value;
            const maxSteps = parseInt(document.getElementById(\'task-max-steps\').value);
            
            if (!task.trim()) {
                alert(\'Please enter a task description\');
                return;
            }
            
            // Check if scheduler is enabled
            const schedulerEnabled = document.getElementById(\'enable-scheduler\').checked;
            
            if (schedulerEnabled) {
                const scheduleType = document.getElementById(\'schedule-type\').value;
                const scheduleTime = document.getElementById(\'schedule-time\').value;
                const scheduleInterval = parseInt(document.getElementById(\'schedule-interval\').value);
                const isActive = document.getElementById(\'schedule-enabled\').checked;
                
                if (scheduleType === \'once\' && !scheduleTime) {
                    alert(\'Please select a run time for the scheduled task\');
                    return;
                }
                
                // Save scheduled task
                try {
                    const response = await fetch(`/api/agents/${agentId}/schedule`, {
                        method: \'POST\',
                        headers: { \'Content-Type\': \'application/json\' },
                        body: JSON.stringify({
                            task,
                            max_steps: maxSteps,
                            schedule: {
                                type: scheduleType,
                                run_at: scheduleTime,
                                interval_minutes: scheduleInterval,
                                enabled: isActive
                            }
                        })
                    });
                    
                    const data = await response.json();
                    
                    if (data.error) {
                        log(`Failed to schedule task: ${data.error}`, \'error\');
                        alert(\'Failed: \' + data.error);
                    } else {
                        log(`Task scheduled for agent ${agentId}`, \'success\');
                        hideModal(\'run-task-modal\');
                        alert(\'Task saved and scheduled!\');
                    }
                } catch (err) {
                    log(`Schedule error: ${err.message}`, \'error\');
                    alert(\'Error: \' + err.message);
                }
            } else {
                // Just save as pending task (no schedule)
                try {
                    const response = await fetch(`/api/agents/${agentId}/task/save`, {
                        method: \'POST\',
                        headers: { \'Content-Type\': \'application/json\' },
                        body: JSON.stringify({ task, max_steps: maxSteps })
                    });
                    
                    const data = await response.json();
                    
                    if (data.error) {
                        log(`Failed to save task: ${data.error}`, \'error\');
                    } else {
                        log(`Task saved for agent ${agentId}`, \'success\');
                        hideModal(\'run-task-modal\');
                        alert(\'Task saved! Click "Run Now" to execute when ready.\');
                    }
                } catch (err) {
                    log(`Save error: ${err.message}`, \'error\');
                    alert(\'Error: \' + err.message);
                }
            }
        }
        
        function hideModal(id) {
            document.getElementById(id).classList.remove(\'active\');
        }
        
        async function createAgent() {
            const name = document.getElementById(\'agent-name\').value;
            const profile = document.getElementById(\'agent-profile\').value;
            const model = document.getElementById(\'agent-model\').value;
            const headless = document.getElementById(\'agent-headless\').checked;
            
            if (!profile) {
                alert(\'Please select a profile\');
                return;
            }
            
            try {
                const response = await fetch(\'/api/agents\', {
                    method: \'POST\',
                    headers: { \'Content-Type\': \'application/json\' },
                    body: JSON.stringify({ name, profile, model, headless })
                });
                
                const data = await response.json();
                
                if (data.error) {
                    log(`Failed to create agent: ${data.error}`, \'error\');
                    alert(\'Failed: \' + data.error);
                } else {
                    log(`Created agent: ${data.agent.id}`, \'success\');
                    hideModal(\'create-agent-modal\');
                    refreshData();
                    switchView(\'agents\');
                }
            } catch (err) {
                log(`Error: ${err.message}`, \'error\');
                alert(\'Error: \' + err.message);
            }
        }
        
        async function runAgentTask(agentId, task) {
            if (!task || !task.trim()) {
                alert(\'No task set for this agent. Please edit the task first.\');
                return;
            }
            
            log(`Running task on ${agentId}: ${task.substring(0, 50)}...`, \'info\');
            
            try {
                const response = await fetch(`/api/agents/${agentId}/task`, {
                    method: \'POST\',
                    headers: { \'Content-Type\': \'application/json\' },
                    body: JSON.stringify({ task, max_steps: 100 })
                });
                
                const data = await response.json();
                
                if (data.error) {
                    log(`Task failed: ${data.error}`, \'error\');
                    alert(\'Task failed: \' + data.error);
                } else {
                    log(\'Task completed successfully\', \'success\');
                    alert(\'Task completed! Result: \' + (data.result?.substring(0, 200) || \'No result\'));
                    refreshData();
                }
            } catch (err) {
                log(`Task error: ${err.message}`, \'error\');
                alert(\'Error: \' + err.message);
            }
        }
        
        async function runTask() {
            const agentId = document.getElementById(\'task-agent-id\').value;
            const task = document.getElementById(\'task-description\').value;
            const maxSteps = parseInt(document.getElementById(\'task-max-steps\').value);
            
            if (!task.trim()) {
                alert(\'Please enter a task description\');
                return;
            }
            
            hideModal(\'run-task-modal\');
            await runAgentTask(agentId, task);
        }
        
        async function deleteAgent(agentId) {
            if (!confirm(`Delete agent ${agentId}?`)) return;
            
            try {
                const response = await fetch(`/api/agents/${agentId}`, { method: \'DELETE\' });
                const data = await response.json();
                
                if (data.success) {
                    log(`Deleted agent: ${agentId}`, \'success\');
                    refreshData();
                } else {
                    log(`Failed to delete agent: ${agentId}`, \'error\');
                }
            } catch (err) {
                log(`Delete error: ${err.message}`, \'error\');
            }
        }
        
        // Logging
        function log(message, level = \'info\') {
            const container = document.getElementById(\'log-container\');
            const time = new Date().toLocaleTimeString();
            const entry = document.createElement(\'div\');
            entry.className = `log-entry log-${level}`;
            entry.innerHTML = `<span class="log-time">[${time}]</span> ${message}`;
            container.appendChild(entry);
            container.scrollTop = container.scrollHeight;
        }
        
        function clearLogs() {
            document.getElementById(\'log-container\').innerHTML = \'\';
        }
        
        // Close modals on escape
        document.addEventListener(\'keydown\', (e) => {
            if (e.key === \'Escape\') {
                document.querySelectorAll(\'.modal-overlay.active\').forEach(m => {
                    m.classList.remove(\'active\');
                });
            }
        });
        
        // Close modal on backdrop click
        document.querySelectorAll(\'.modal-overlay\').forEach(overlay => {
            overlay.addEventListener(\'click\', (e) => {
                if (e.target === overlay) {
                    overlay.classList.remove(\'active\');
                }
            });
        });
    </script>
</body>
</html>
'''
