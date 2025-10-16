"""
Large Context Handling in Agentic Systems

A comprehensive system for managing large contexts in multi-turn agent conversations,
featuring intelligent compression, hierarchical memory, and adaptive context windows.
"""

__version__ = "1.0.0"
__author__ = "Lyzr Hackathon 2025"

from .agent_system import AgentSystem
from .context_manager import ContextManager
from .memory_system import MemorySystem
from .multi_agent_system import MultiAgentSystem

__all__ = [
    "AgentSystem",
    "ContextManager", 
    "MemorySystem",
    "MultiAgentSystem"
]