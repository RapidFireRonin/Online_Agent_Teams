"""Enhanced SQLite schema for browse agent engine."""
import sqlite3
import json
from pathlib import Path
from typing import Dict, List, Optional, Any
from datetime import datetime
import logging

logger = logging.getLogger(__name__)


class AgentDatabase:
    """SQLite database for agent data persistence."""
    
    def __init__(self, db_path: str = "browse_engine.db"):
        self.db_path = Path(db_path)
        self._init_database()
    
    def _get_connection(self) -> sqlite3.Connection:
        """Get database connection with row factory."""
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn
    
    def _init_database(self):
        """Initialize database schema."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            
            # Agent instances table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS agents (
                    id TEXT PRIMARY KEY,
                    profile_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    status TEXT DEFAULT 'idle',
                    browser_id TEXT,
                    current_task TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    last_active TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    metadata TEXT DEFAULT '{}'
                )
            """)
            
            # Tasks history table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS tasks (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    agent_id TEXT,
                    priority INTEGER DEFAULT 2,
                    status TEXT DEFAULT 'pending',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    started_at TIMESTAMP,
                    completed_at TIMESTAMP,
                    result TEXT,
                    error TEXT,
                    metadata TEXT DEFAULT '{}',
                    FOREIGN KEY (agent_id) REFERENCES agents(id)
                )
            """)
            
            # Browser sessions table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS browser_sessions (
                    id TEXT PRIMARY KEY,
                    agent_id TEXT,
                    profile_id TEXT,
                    state TEXT DEFAULT 'idle',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    last_used TIMESTAMP,
                    page_count INTEGER DEFAULT 0,
                    metadata TEXT DEFAULT '{}',
                    FOREIGN KEY (agent_id) REFERENCES agents(id)
                )
            """)
            
            # Action log table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS action_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    agent_id TEXT,
                    task_id TEXT,
                    action_type TEXT NOT NULL,
                    target_url TEXT,
                    details TEXT,
                    success BOOLEAN DEFAULT 1,
                    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (agent_id) REFERENCES agents(id),
                    FOREIGN KEY (task_id) REFERENCES tasks(id)
                )
            """)
            
            # Profiles metadata table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS profile_metadata (
                    profile_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    description TEXT,
                    version INTEGER DEFAULT 1,
                    usage_count INTEGER DEFAULT 0,
                    last_used TIMESTAMP,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # Create indexes
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_agents_status ON agents(status)
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status)
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_action_log_agent ON action_log(agent_id)
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_action_log_time ON action_log(timestamp)
            """)
            
            conn.commit()
            logger.info("Database initialized")
    
    # Agent operations
    def save_agent(self, agent_data: Dict[str, Any]) -> bool:
        """Save or update an agent record."""
        with self._get_connection() as conn:
            try:
                metadata = json.dumps(agent_data.get('metadata', {}))
                conn.execute("""
                    INSERT OR REPLACE INTO agents 
                    (id, profile_id, name, status, browser_id, current_task, 
                     created_at, last_active, metadata)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    agent_data['id'],
                    agent_data['profile_id'],
                    agent_data['name'],
                    agent_data.get('status', 'idle'),
                    agent_data.get('browser_id'),
                    agent_data.get('current_task'),
                    agent_data.get('created_at', datetime.now().isoformat()),
                    agent_data.get('last_active', datetime.now().isoformat()),
                    metadata
                ))
                conn.commit()
                return True
            except Exception as e:
                logger.error(f"Failed to save agent: {e}")
                return False
    
    def get_agent(self, agent_id: str) -> Optional[Dict[str, Any]]:
        """Get an agent by ID."""
        with self._get_connection() as conn:
            cursor = conn.execute(
                "SELECT * FROM agents WHERE id = ?", (agent_id,)
            )
            row = cursor.fetchone()
            if row:
                return self._row_to_dict(row)
            return None
    
    def list_agents(self, status: Optional[str] = None) -> List[Dict[str, Any]]:
        """List agents with optional status filter."""
        with self._get_connection() as conn:
            if status:
                cursor = conn.execute(
                    "SELECT * FROM agents WHERE status = ? ORDER BY created_at DESC",
                    (status,)
                )
            else:
                cursor = conn.execute(
                    "SELECT * FROM agents ORDER BY created_at DESC"
                )
            return [self._row_to_dict(row) for row in cursor.fetchall()]
    
    def delete_agent(self, agent_id: str) -> bool:
        """Delete an agent record."""
        with self._get_connection() as conn:
            cursor = conn.execute("DELETE FROM agents WHERE id = ?", (agent_id,))
            conn.commit()
            return cursor.rowcount > 0
    
    # Task operations
    def save_task(self, task_data: Dict[str, Any]) -> bool:
        """Save or update a task record."""
        with self._get_connection() as conn:
            try:
                metadata = json.dumps(task_data.get('metadata', {}))
                result = json.dumps(task_data['result']) if task_data.get('result') else None
                conn.execute("""
                    INSERT OR REPLACE INTO tasks 
                    (id, name, agent_id, priority, status, created_at, 
                     started_at, completed_at, result, error, metadata)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    task_data['id'],
                    task_data['name'],
                    task_data.get('agent_id'),
                    task_data.get('priority', 2),
                    task_data.get('status', 'pending'),
                    task_data.get('created_at', datetime.now().isoformat()),
                    task_data.get('started_at'),
                    task_data.get('completed_at'),
                    result,
                    task_data.get('error'),
                    metadata
                ))
                conn.commit()
                return True
            except Exception as e:
                logger.error(f"Failed to save task: {e}")
                return False
    
    def get_task(self, task_id: str) -> Optional[Dict[str, Any]]:
        """Get a task by ID."""
        with self._get_connection() as conn:
            cursor = conn.execute(
                "SELECT * FROM tasks WHERE id = ?", (task_id,)
            )
            row = cursor.fetchone()
            if row:
                return self._row_to_dict(row)
            return None
    
    def list_tasks(
        self, 
        status: Optional[str] = None,
        agent_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """List tasks with optional filters."""
        with self._get_connection() as conn:
            query = "SELECT * FROM tasks WHERE 1=1"
            params = []
            
            if status:
                query += " AND status = ?"
                params.append(status)
            if agent_id:
                query += " AND agent_id = ?"
                params.append(agent_id)
            
            query += " ORDER BY created_at DESC"
            
            cursor = conn.execute(query, params)
            return [self._row_to_dict(row) for row in cursor.fetchall()]
    
    # Action log operations
    def log_action(self, action_data: Dict[str, Any]) -> bool:
        """Log an action to the database."""
        with self._get_connection() as conn:
            try:
                conn.execute("""
                    INSERT INTO action_log 
                    (agent_id, task_id, action_type, target_url, details, success)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (
                    action_data.get('agent_id'),
                    action_data.get('task_id'),
                    action_data['action_type'],
                    action_data.get('target_url'),
                    json.dumps(action_data.get('details', {})),
                    action_data.get('success', True)
                ))
                conn.commit()
                return True
            except Exception as e:
                logger.error(f"Failed to log action: {e}")
                return False
    
    def get_agent_actions(
        self, 
        agent_id: str,
        limit: int = 100
    ) -> List[Dict[str, Any]]:
        """Get action history for an agent."""
        with self._get_connection() as conn:
            cursor = conn.execute("""
                SELECT * FROM action_log 
                WHERE agent_id = ? 
                ORDER BY timestamp DESC 
                LIMIT ?
            """, (agent_id, limit))
            return [self._row_to_dict(row) for row in cursor.fetchall()]
    
    # Statistics
    def get_stats(self) -> Dict[str, Any]:
        """Get database statistics."""
        with self._get_connection() as conn:
            stats = {}
            
            # Agent counts by status
            cursor = conn.execute("""
                SELECT status, COUNT(*) as count 
                FROM agents 
                GROUP BY status
            """)
            stats['agents_by_status'] = {row['status']: row['count'] for row in cursor.fetchall()}
            
            # Task counts by status
            cursor = conn.execute("""
                SELECT status, COUNT(*) as count 
                FROM tasks 
                GROUP BY status
            """)
            stats['tasks_by_status'] = {row['status']: row['count'] for row in cursor.fetchall()}
            
            # Total counts
            cursor = conn.execute("SELECT COUNT(*) as count FROM agents")
            stats['total_agents'] = cursor.fetchone()['count']
            
            cursor = conn.execute("SELECT COUNT(*) as count FROM tasks")
            stats['total_tasks'] = cursor.fetchone()['count']
            
            cursor = conn.execute("SELECT COUNT(*) as count FROM action_log")
            stats['total_actions'] = cursor.fetchone()['count']
            
            # Recent activity
            cursor = conn.execute("""
                SELECT COUNT(*) as count FROM action_log 
                WHERE timestamp > datetime('now', '-24 hours')
            """)
            stats['actions_24h'] = cursor.fetchone()['count']
            
            return stats
    
    def _row_to_dict(self, row: sqlite3.Row) -> Dict[str, Any]:
        """Convert a database row to dictionary."""
        result = dict(row)
        
        # Parse JSON fields
        for key in ['metadata', 'result', 'details']:
            if key in result and result[key]:
                try:
                    result[key] = json.loads(result[key])
                except:
                    pass
        
        return result
    
    def cleanup_old_records(self, days: int = 30) -> int:
        """Clean up old records."""
        with self._get_connection() as conn:
            # Delete old completed tasks
            cursor = conn.execute("""
                DELETE FROM tasks 
                WHERE status IN ('completed', 'failed', 'cancelled')
                AND completed_at < datetime('now', '-{} days')
            """.format(days))
            tasks_deleted = cursor.rowcount
            
            # Delete old action logs
            cursor = conn.execute("""
                DELETE FROM action_log 
                WHERE timestamp < datetime('now', '-{} days')
            """.format(days))
            actions_deleted = cursor.rowcount
            
            conn.commit()
            
            total = tasks_deleted + actions_deleted
            logger.info(f"Cleaned up {total} old records")
            return total
