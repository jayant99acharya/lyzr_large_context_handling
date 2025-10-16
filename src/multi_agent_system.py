"""
Multi-Agent System - Coordinates multiple agents with shared context handling.

This module enables multiple specialized agents to work together while sharing
context efficiently and maintaining coherent conversations across agent handoffs.
"""

import asyncio
import json
import logging
from typing import Dict, List, Any, Optional, Set, Tuple
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
import uuid

from .agent_system import AgentSystem, AgentConfig
from .context_manager import ContextManager, Message
from .memory_system import MemorySystem

logger = logging.getLogger(__name__)


class AgentRole(Enum):
    """Predefined agent roles with specific capabilities."""
    COORDINATOR = "coordinator"
    ANALYST = "analyst"
    RESEARCHER = "researcher"
    WRITER = "writer"
    CODER = "coder"
    REVIEWER = "reviewer"
    SPECIALIST = "specialist"


@dataclass
class AgentCapability:
    """Defines what an agent can do."""
    name: str
    description: str
    keywords: List[str]
    priority: int = 1


@dataclass
class SharedContext:
    """Context that can be shared between agents."""
    id: str
    content: str
    source_agent: str
    context_type: str  # "finding", "analysis", "data", "conclusion"
    importance: float
    timestamp: datetime
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class AgentHandoff:
    """Represents a handoff from one agent to another."""
    from_agent: str
    to_agent: str
    reason: str
    context_shared: List[str]  # IDs of shared contexts
    timestamp: datetime
    success: bool = True


class MultiAgentSystem:
    """
    Coordinates multiple agents with intelligent context sharing.
    
    Features:
    - Agent specialization and role-based routing
    - Shared context pools for efficient information transfer
    - Intelligent agent selection based on task requirements
    - Context consolidation and conflict resolution
    - Conversation handoffs with context preservation
    - Collaborative problem solving workflows
    """
    
    def __init__(
        self,
        shared_memory_path: str = "./data/shared_memory.db",
        max_agents: int = 10,
        context_sharing_enabled: bool = True
    ):
        self.agents: Dict[str, AgentSystem] = {}
        self.agent_capabilities: Dict[str, List[AgentCapability]] = {}
        self.shared_contexts: Dict[str, SharedContext] = {}
        self.handoff_history: List[AgentHandoff] = []
        
        # Shared memory system for all agents
        if context_sharing_enabled:
            self.shared_memory = MemorySystem(db_path=shared_memory_path)
        else:
            self.shared_memory = None
        
        self.max_agents = max_agents
        self.context_sharing_enabled = context_sharing_enabled
        
        # Coordination settings
        self.active_agent: Optional[str] = None
        self.conversation_context: List[Message] = []
        self.task_queue: List[Dict[str, Any]] = []
        
        # Performance tracking
        self.coordination_metrics = {
            "total_handoffs": 0,
            "successful_handoffs": 0,
            "context_shares": 0,
            "collaborative_tasks": 0,
            "avg_task_completion_time": 0.0
        }
        
        logger.info("MultiAgentSystem initialized")
    
    def add_agent(
        self,
        agent_id: str,
        role: AgentRole = AgentRole.SPECIALIST,
        expertise: str = "general",
        model: str = "gpt-4",
        max_context: int = 8000,
        system_prompt: str = None,
        capabilities: List[AgentCapability] = None
    ) -> str:
        """Add a new agent to the system."""
        if len(self.agents) >= self.max_agents:
            raise ValueError(f"Maximum number of agents ({self.max_agents}) reached")
        
        if agent_id in self.agents:
            raise ValueError(f"Agent '{agent_id}' already exists")
        
        # Create system prompt based on role and expertise
        if not system_prompt:
            system_prompt = self._generate_role_prompt(role, expertise)
        
        # Create agent configuration
        config = AgentConfig(
            name=agent_id,
            model=model,
            max_tokens=max_context,
            system_prompt=system_prompt,
            memory_enabled=True,
            tools_enabled=True
        )
        
        # Create agent with shared memory
        agent = AgentSystem(
            config=config,
            memory_db_path=f"./data/agent_{agent_id}_memory.db"
        )
        
        self.agents[agent_id] = agent
        
        # Set up capabilities
        if not capabilities:
            capabilities = self._get_default_capabilities(role, expertise)
        
        self.agent_capabilities[agent_id] = capabilities
        
        # Set first agent as active
        if not self.active_agent:
            self.active_agent = agent_id
        
        logger.info(f"Added agent '{agent_id}' with role {role.value} and expertise '{expertise}'")
        return agent_id
    
    def remove_agent(self, agent_id: str) -> bool:
        """Remove an agent from the system."""
        if agent_id not in self.agents:
            return False
        
        # Clean up agent resources
        self.agents[agent_id].close()
        del self.agents[agent_id]
        del self.agent_capabilities[agent_id]
        
        # Update active agent if necessary
        if self.active_agent == agent_id:
            self.active_agent = next(iter(self.agents.keys())) if self.agents else None
        
        logger.info(f"Removed agent '{agent_id}'")
        return True
    
    async def chat(
        self,
        message: str,
        preferred_agent: str = None,
        auto_route: bool = True,
        collaborative: bool = False
    ) -> str:
        """
        Process a message through the multi-agent system.
        
        Args:
            message: User message
            preferred_agent: Specific agent to use (optional)
            auto_route: Whether to automatically route to best agent
            collaborative: Whether to use multiple agents collaboratively
            
        Returns:
            Response from the agent(s)
        """
        if not self.agents:
            return "No agents available in the system."
        
        start_time = datetime.now()
        
        try:
            if collaborative:
                return await self._handle_collaborative_task(message)
            
            # Determine which agent should handle the message
            target_agent = self._select_agent(message, preferred_agent, auto_route)
            
            if not target_agent:
                target_agent = self.active_agent or next(iter(self.agents.keys()))
            
            # Check if we need to hand off from current active agent
            if self.active_agent and self.active_agent != target_agent:
                await self._perform_handoff(self.active_agent, target_agent, message)
            
            # Process message with selected agent
            response = await self.agents[target_agent].chat(message)
            
            # Update active agent
            self.active_agent = target_agent
            
            # Share important context if enabled
            if self.context_sharing_enabled:
                await self._share_context_from_response(target_agent, message, response)
            
            # Update conversation context
            self.conversation_context.extend([
                Message(role="user", content=message, timestamp=datetime.now()),
                Message(role="assistant", content=response, timestamp=datetime.now())
            ])
            
            return response
            
        except Exception as e:
            logger.error(f"Error in multi-agent chat: {e}")
            return f"I apologize, but I encountered an error: {str(e)}"
    
    def chat_sync(self, message: str, **kwargs) -> str:
        """Synchronous version of chat method."""
        return asyncio.run(self.chat(message, **kwargs))
    
    async def _handle_collaborative_task(self, task: str) -> str:
        """Handle a task that requires multiple agents working together."""
        if len(self.agents) < 2:
            return await self.chat(task, collaborative=False)
        
        # Analyze task to determine required agents
        required_agents = self._analyze_task_requirements(task)
        
        if len(required_agents) < 2:
            # Single agent can handle this
            return await self.chat(task, preferred_agent=required_agents[0] if required_agents else None)
        
        # Coordinate multiple agents
        coordinator_agent = self._get_coordinator_agent()
        
        # Step 1: Coordinator breaks down the task
        breakdown_prompt = f"""
        As a coordinator, break down this complex task into subtasks that can be handled by specialized agents:
        
        Task: {task}
        
        Available agents: {', '.join(required_agents)}
        
        Provide a structured breakdown with:
        1. Subtasks for each agent
        2. Dependencies between subtasks
        3. Expected outputs from each agent
        """
        
        breakdown = await self.agents[coordinator_agent].chat(breakdown_prompt)
        
        # Step 2: Execute subtasks in parallel or sequence
        subtask_results = {}
        
        for agent_id in required_agents:
            if agent_id == coordinator_agent:
                continue
                
            # Create subtask for this agent
            subtask_prompt = f"""
            Based on this task breakdown, complete your specialized part:
            
            Original task: {task}
            Task breakdown: {breakdown}
            
            Your role: {self._get_agent_role_description(agent_id)}
            
            Focus on your area of expertise and provide detailed results.
            """
            
            try:
                result = await self.agents[agent_id].chat(subtask_prompt)
                subtask_results[agent_id] = result
                
                # Share results with other agents
                if self.context_sharing_enabled:
                    await self._share_context(
                        agent_id,
                        f"Subtask result: {result}",
                        "analysis",
                        importance=0.8
                    )
                    
            except Exception as e:
                logger.error(f"Error in collaborative subtask for {agent_id}: {e}")
                subtask_results[agent_id] = f"Error: {str(e)}"
        
        # Step 3: Coordinator synthesizes results
        synthesis_prompt = f"""
        Synthesize the results from all agents into a comprehensive response:
        
        Original task: {task}
        
        Agent results:
        {json.dumps(subtask_results, indent=2)}
        
        Provide a unified, coherent response that integrates all the specialized insights.
        """
        
        final_response = await self.agents[coordinator_agent].chat(synthesis_prompt)
        
        # Update metrics
        self.coordination_metrics["collaborative_tasks"] += 1
        
        return final_response
    
    def _select_agent(
        self,
        message: str,
        preferred_agent: str = None,
        auto_route: bool = True
    ) -> Optional[str]:
        """Select the best agent for handling a message."""
        if preferred_agent and preferred_agent in self.agents:
            return preferred_agent
        
        if not auto_route:
            return self.active_agent
        
        # Score agents based on their capabilities and the message content
        agent_scores = {}
        message_lower = message.lower()
        
        for agent_id, capabilities in self.agent_capabilities.items():
            score = 0.0
            
            for capability in capabilities:
                # Check keyword matches
                keyword_matches = sum(
                    1 for keyword in capability.keywords
                    if keyword.lower() in message_lower
                )
                
                if keyword_matches > 0:
                    score += keyword_matches * capability.priority
            
            agent_scores[agent_id] = score
        
        # Return agent with highest score, or current active agent if no clear winner
        if agent_scores:
            best_agent = max(agent_scores.items(), key=lambda x: x[1])
            if best_agent[1] > 0:
                return best_agent[0]
        
        return self.active_agent
    
    async def _perform_handoff(
        self,
        from_agent: str,
        to_agent: str,
        context_message: str
    ) -> None:
        """Perform a handoff between agents with context transfer."""
        try:
            # Get relevant context from source agent
            relevant_context = self.agents[from_agent].retrieve_relevant_context(
                context_message, limit=5
            )
            
            # Share context with target agent
            shared_context_ids = []
            
            for context in relevant_context:
                context_id = await self._share_context(
                    from_agent,
                    context.content,
                    "handoff_context",
                    importance=context.importance_score
                )
                shared_context_ids.append(context_id)
            
            # Record handoff
            handoff = AgentHandoff(
                from_agent=from_agent,
                to_agent=to_agent,
                reason=f"Auto-routing for: {context_message[:100]}...",
                context_shared=shared_context_ids,
                timestamp=datetime.now(),
                success=True
            )
            
            self.handoff_history.append(handoff)
            self.coordination_metrics["total_handoffs"] += 1
            self.coordination_metrics["successful_handoffs"] += 1
            
            logger.info(f"Performed handoff: {from_agent} -> {to_agent}")
            
        except Exception as e:
            logger.error(f"Handoff failed: {from_agent} -> {to_agent}: {e}")
            
            # Record failed handoff
            handoff = AgentHandoff(
                from_agent=from_agent,
                to_agent=to_agent,
                reason=f"Failed handoff for: {context_message[:100]}...",
                context_shared=[],
                timestamp=datetime.now(),
                success=False
            )
            
            self.handoff_history.append(handoff)
            self.coordination_metrics["total_handoffs"] += 1
    
    async def _share_context(
        self,
        source_agent: str,
        content: str,
        context_type: str,
        importance: float = 0.5,
        target_agents: List[str] = None
    ) -> str:
        """Share context between agents."""
        context_id = str(uuid.uuid4())
        
        shared_context = SharedContext(
            id=context_id,
            content=content,
            source_agent=source_agent,
            context_type=context_type,
            importance=importance,
            timestamp=datetime.now(),
            metadata={
                "target_agents": target_agents or list(self.agents.keys())
            }
        )
        
        self.shared_contexts[context_id] = shared_context
        
        # Store in shared memory if enabled
        if self.shared_memory:
            self.shared_memory.store_memory(
                content=f"[SHARED] {content}",
                memory_type="short_term",
                importance=importance,
                metadata={
                    "source_agent": source_agent,
                    "context_type": context_type,
                    "shared_context_id": context_id
                }
            )
        
        self.coordination_metrics["context_shares"] += 1
        
        logger.debug(f"Shared context {context_id} from {source_agent}")
        return context_id
    
    async def _share_context_from_response(
        self,
        agent_id: str,
        user_message: str,
        agent_response: str
    ) -> None:
        """Automatically share important context from agent responses."""
        # Simple heuristic to determine if response contains shareable insights
        important_keywords = [
            "analysis", "conclusion", "finding", "result", "insight",
            "recommendation", "solution", "answer", "data", "evidence"
        ]
        
        response_lower = agent_response.lower()
        importance_score = sum(
            1 for keyword in important_keywords
            if keyword in response_lower
        ) / len(important_keywords)
        
        if importance_score > 0.3:  # Threshold for sharing
            await self._share_context(
                agent_id,
                f"Q: {user_message}\nA: {agent_response}",
                "finding",
                importance=importance_score
            )
    
    def _analyze_task_requirements(self, task: str) -> List[str]:
        """Analyze a task to determine which agents are needed."""
        task_lower = task.lower()
        required_agents = []
        
        # Simple keyword-based analysis
        for agent_id, capabilities in self.agent_capabilities.items():
            agent_relevance = 0
            
            for capability in capabilities:
                matches = sum(
                    1 for keyword in capability.keywords
                    if keyword.lower() in task_lower
                )
                agent_relevance += matches * capability.priority
            
            if agent_relevance > 0:
                required_agents.append((agent_id, agent_relevance))
        
        # Sort by relevance and return top agents
        required_agents.sort(key=lambda x: x[1], reverse=True)
        return [agent_id for agent_id, _ in required_agents[:5]]  # Max 5 agents
    
    def _get_coordinator_agent(self) -> str:
        """Get or create a coordinator agent."""
        # Look for existing coordinator
        for agent_id, capabilities in self.agent_capabilities.items():
            for capability in capabilities:
                if "coordinator" in capability.name.lower():
                    return agent_id
        
        # Use the first available agent as coordinator
        return next(iter(self.agents.keys()))
    
    def _get_agent_role_description(self, agent_id: str) -> str:
        """Get a description of an agent's role and capabilities."""
        if agent_id not in self.agent_capabilities:
            return "General assistant"
        
        capabilities = self.agent_capabilities[agent_id]
        descriptions = [cap.description for cap in capabilities]
        return "; ".join(descriptions[:3])  # Top 3 capabilities
    
    def _generate_role_prompt(self, role: AgentRole, expertise: str) -> str:
        """Generate a system prompt based on role and expertise."""
        base_prompts = {
            AgentRole.COORDINATOR: f"You are a coordinator agent specialized in {expertise}. Your role is to break down complex tasks, coordinate with other agents, and synthesize results into coherent responses.",
            
            AgentRole.ANALYST: f"You are an analyst agent specialized in {expertise}. Your role is to analyze data, identify patterns, and provide detailed insights and recommendations.",
            
            AgentRole.RESEARCHER: f"You are a researcher agent specialized in {expertise}. Your role is to gather information, conduct research, and provide comprehensive findings on topics.",
            
            AgentRole.WRITER: f"You are a writer agent specialized in {expertise}. Your role is to create clear, engaging, and well-structured written content.",
            
            AgentRole.CODER: f"You are a coding agent specialized in {expertise}. Your role is to write, review, and debug code, and provide technical programming solutions.",
            
            AgentRole.REVIEWER: f"You are a reviewer agent specialized in {expertise}. Your role is to review, critique, and improve content, code, or analysis provided by others.",
            
            AgentRole.SPECIALIST: f"You are a specialist agent with expertise in {expertise}. Provide detailed, accurate, and specialized knowledge in your domain."
        }
        
        return base_prompts.get(role, base_prompts[AgentRole.SPECIALIST])
    
    def _get_default_capabilities(self, role: AgentRole, expertise: str) -> List[AgentCapability]:
        """Get default capabilities for a role and expertise."""
        capabilities = []
        
        if role == AgentRole.COORDINATOR:
            capabilities.extend([
                AgentCapability("coordination", "Coordinate multiple agents", ["coordinate", "manage", "organize"], 3),
                AgentCapability("synthesis", "Synthesize information", ["combine", "merge", "integrate"], 2)
            ])
        
        elif role == AgentRole.ANALYST:
            capabilities.extend([
                AgentCapability("analysis", "Analyze data and information", ["analyze", "examine", "study"], 3),
                AgentCapability("insights", "Generate insights", ["insight", "pattern", "trend"], 2)
            ])
        
        elif role == AgentRole.RESEARCHER:
            capabilities.extend([
                AgentCapability("research", "Conduct research", ["research", "investigate", "find"], 3),
                AgentCapability("information_gathering", "Gather information", ["search", "lookup", "gather"], 2)
            ])
        
        elif role == AgentRole.WRITER:
            capabilities.extend([
                AgentCapability("writing", "Create written content", ["write", "create", "compose"], 3),
                AgentCapability("editing", "Edit and improve text", ["edit", "improve", "revise"], 2)
            ])
        
        elif role == AgentRole.CODER:
            capabilities.extend([
                AgentCapability("programming", "Write and debug code", ["code", "program", "debug"], 3),
                AgentCapability("technical_solutions", "Provide technical solutions", ["implement", "develop", "build"], 2)
            ])
        
        elif role == AgentRole.REVIEWER:
            capabilities.extend([
                AgentCapability("review", "Review and critique", ["review", "critique", "evaluate"], 3),
                AgentCapability("quality_assurance", "Ensure quality", ["check", "verify", "validate"], 2)
            ])
        
        # Add expertise-specific capabilities
        expertise_keywords = expertise.lower().split()
        capabilities.append(
            AgentCapability(
                f"{expertise}_expertise",
                f"Specialized knowledge in {expertise}",
                expertise_keywords,
                3
            )
        )
        
        return capabilities
    
    def get_system_status(self) -> Dict[str, Any]:
        """Get comprehensive system status."""
        agent_statuses = {}
        
        for agent_id, agent in self.agents.items():
            agent_statuses[agent_id] = {
                "active": agent_id == self.active_agent,
                "capabilities": [cap.name for cap in self.agent_capabilities.get(agent_id, [])],
                "context_stats": agent.get_context_stats(),
                "conversation_summary": agent.get_conversation_summary()
            }
        
        return {
            "total_agents": len(self.agents),
            "active_agent": self.active_agent,
            "shared_contexts": len(self.shared_contexts),
            "handoff_history": len(self.handoff_history),
            "coordination_metrics": self.coordination_metrics,
            "agents": agent_statuses,
            "shared_memory_stats": self.shared_memory.get_memory_stats() if self.shared_memory else None
        }
    
    def get_agent_list(self) -> List[Dict[str, Any]]:
        """Get list of all agents with their capabilities."""
        agents = []
        
        for agent_id in self.agents:
            capabilities = self.agent_capabilities.get(agent_id, [])
            agents.append({
                "id": agent_id,
                "active": agent_id == self.active_agent,
                "capabilities": [
                    {
                        "name": cap.name,
                        "description": cap.description,
                        "keywords": cap.keywords,
                        "priority": cap.priority
                    }
                    for cap in capabilities
                ]
            })
        
        return agents
    
    def switch_active_agent(self, agent_id: str) -> bool:
        """Manually switch the active agent."""
        if agent_id not in self.agents:
            return False
        
        old_agent = self.active_agent
        self.active_agent = agent_id
        
        logger.info(f"Switched active agent: {old_agent} -> {agent_id}")
        return True
    
    def close(self) -> None:
        """Clean up all resources."""
        for agent in self.agents.values():
            agent.close()
        
        if self.shared_memory:
            self.shared_memory.close()
        
        logger.info("MultiAgentSystem closed")