"""Simple file-based store for conversation_id mappings with timestamps."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, Optional
from datetime import datetime


class SessionStore:
    """Simple file-based store for conversation_id mappings."""
    
    def __init__(self, file_path: str = "conversation_ids.json"):
        # Use absolute path based on the script's directory
        if not Path(file_path).is_absolute():
            # Default to python-backend directory
            import os
            script_dir = os.path.dirname(os.path.abspath(__file__))
            self.file_path = Path(script_dir) / file_path
        else:
            self.file_path = Path(file_path)
        self._data: Dict[str, Dict[str, str]] = {}
        self._load()
    
    def _load(self) -> None:
        """Load conversation_ids from file."""
        if self.file_path.exists():
            try:
                with open(self.file_path, 'r') as f:
                    self._data = json.load(f)
            except Exception:
                self._data = {}
        else:
            self._data = {}
    
    def _save(self) -> None:
        """Save conversation_ids to file."""
        try:
            with open(self.file_path, 'w') as f:
                json.dump(self._data, f, indent=2)
        except Exception as e:
            import sys
            print(f"Error saving session store to {self.file_path}: {e}", file=sys.stderr)
            raise
    
    async def save_conversation_id(self, thread_id: str, conversation_id: str, timestamp: Optional[str] = None) -> None:
        """Save a conversation_id mapping with timestamp."""
        if timestamp is None:
            timestamp = datetime.utcnow().isoformat()
        
        self._data[thread_id] = {
            "conversation_id": conversation_id,
            "timestamp": timestamp,
        }
        self._save()
    
    async def load_conversation_id(self, thread_id: str) -> Optional[str]:
        """Load a conversation_id for a thread."""
        entry = self._data.get(thread_id)
        if entry:
            return entry.get("conversation_id")
        return None
    
    async def load_timestamp(self, thread_id: str) -> Optional[str]:
        """Load the timestamp for a thread."""
        entry = self._data.get(thread_id)
        if entry:
            return entry.get("timestamp")
        return None
    
    async def get_all_sessions(self) -> Dict[str, Dict[str, str]]:
        """Get all session data (thread_id -> {conversation_id, timestamp})."""
        return self._data.copy()
    
    async def get_all_conversation_ids(self) -> Dict[str, str]:
        """Get all conversation_id mappings (deprecated, use get_all_sessions)."""
        return {
            thread_id: entry.get("conversation_id", "") 
            for thread_id, entry in self._data.items()
        }

