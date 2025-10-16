"""
Agent System - Main multi-turn agent with large context handling capabilities.

This module provides the primary interface for creating agents that can handle
large contexts across multiple turns while maintaining conversation coherence.
"""

import asyncio
import json
import logging
from typing import List, Dict, Any, Optional, Callable, Union
from dataclasses import dataclass
from datetime import datetime, timedelta
import openai
import anthropic
from dotenv import load_dotenv
import os

from .context_manager import ContextManager, Message
from .memory_system import MemorySystem
from .tool_manager import ToolManager

# Load environment variables
load_dotenv()

logger = logging.getLogger(__name__)


@dataclass
class AgentConfig:
    """Configuration for an agent."""
    name: str
    model: str = "gpt-4"
    max_tokens: int = 8000
    temperature: float = 0.7
    system_prompt: str = "You are a helpful AI assistant."
    compression_ratio: float = 0.3
    memory_enabled: bool = True
    tools_enabled: bool = True


@dataclass
class ConversationTurn:
    """Represents a single turn in the conversation."""
    user_message: str
    assistant_response: str
    timestamp: datetime
    tokens_used: int
    context_compressed: bool = False
    tools_used: List[str] = None
    metadata: Dict[str, Any] = None


class AgentSystem:
    """
    Multi-turn agent system with large context handling.
    
    Features:
    - Automatic context management and compression
    - Hierarchical memory system integration
    - Tool calling with large output handling
    - Conversation episode tracking
    - Adaptive context window management
    - Cost optimization through intelligent token usage
    """
    
    def __init__(
        self,
        config: Optional[AgentConfig] = None,
        model: str = "gpt-4",
        max_context: int = 8000,
        compression_ratio: float = 0.3,
        memory_db_path: str = "./data/memory.db",
        enable_tools: bool = True
    ):
        # Use provided config or create default
        if config:
            self.config = config
        else:
            self.config = AgentConfig(
                name="default_agent",
                model=model,
                max_tokens=max_context,
                compression_ratio=compression_ratio
            )
        
        # Initialize core components
        self.context_manager = ContextManager(
            model_name=self.config.model,
            max_tokens=self.config.max_tokens,
            compression_ratio=self.config.compression_ratio
        )
        
        if self.config.memory_enabled:
            self.memory_system = MemorySystem(db_path=memory_db_path)
        else:
            self.memory_system = None
        
        if self.config.tools_enabled and enable_tools:
            self.tool_manager = ToolManager()
        else:
            self.tool_manager = None
        
        # Initialize LLM clients
        self._init_llm_clients()
        
        # Conversation tracking
        self.conversation_turns: List[ConversationTurn] = []
        self.session_start = datetime.now()
        self.total_tokens_used = 0
        
        # Performance metrics
        self.metrics = {
            "total_turns": 0,
            "compressions_performed": 0,
            "tools_called": 0,
            "memory_retrievals": 0,
            "avg_response_time": 0.0,
            "token_efficiency": 0.0
        }
        
        logger.info(f"Initialized AgentSystem: {self.config.name} with {self.config.model}")
    
    def _init_llm_clients(self) -> None:
        """Initialize LLM API clients."""
        self.openai_client = None
        self.anthropic_client = None
        
        # Initialize OpenAI client
        if os.getenv("OPENAI_API_KEY"):
            self.openai_client = openai.OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
        
        # Initialize Anthropic client
        if os.getenv("ANTHROPIC_API_KEY"):
            self.anthropic_client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
    
    async def chat(
        self,
        message: str,
        retrieve_context: bool = True,
        use_tools: bool = True,
        max_tool_calls: int = 5
    ) -> str:
        """
        Process a chat message with full context handling.
        
        Args:
            message: User message
            retrieve_context: Whether to retrieve relevant context from memory
            use_tools: Whether to allow tool usage
            max_tool_calls: Maximum number of tool calls per turn
            
        Returns:
            Assistant response
        """
        start_time = datetime.now()
        
        try:
            # Add user message to context
            self.context_manager.add_message("user", message)
            
            # Retrieve relevant context from memory if enabled
            relevant_memories = []
            if retrieve_context and self.memory_system:
                relevant_memories = self.memory_system.retrieve_memories(
                    query=message,
                    limit=5,
                    min_similarity=0.6
                )
                self.metrics["memory_retrievals"] += 1
            
            # Prepare context for LLM
            context_window = self.context_manager.get_context_window()
            
            # Build messages for LLM
            messages = self._build_llm_messages(context_window, relevant_memories)
            
            # Generate response with potential tool calls
            response, tools_used = await self._generate_response_with_tools(
                messages, use_tools, max_tool_calls
            )
            
            # Add assistant response to context
            self.context_manager.add_message("assistant", response)
            
            # Store important information in memory
            if self.memory_system:
                await self._store_turn_in_memory(message, response, tools_used)
            
            # Track conversation turn
            turn = ConversationTurn(
                user_message=message,
                assistant_response=response,
                timestamp=start_time,
                tokens_used=self.context_manager.count_tokens(message + response),
                tools_used=tools_used,
                context_compressed=context_window.compression_ratio < 1.0
            )
            self.conversation_turns.append(turn)
            
            # Update metrics
            self._update_metrics(turn, datetime.now() - start_time)
            
            return response
            
        except Exception as e:
            logger.error(f"Error in chat: {e}")
            return f"I apologize, but I encountered an error: {str(e)}"
    
    def chat_sync(self, message: str, **kwargs) -> str:
        """Synchronous version of chat method."""
        return asyncio.run(self.chat(message, **kwargs))
    
    async def _generate_response_with_tools(
        self,
        messages: List[Dict[str, str]],
        use_tools: bool,
        max_tool_calls: int
    ) -> tuple[str, List[str]]:
        """Generate response with potential tool calls."""
        tools_used = []
        
        if not use_tools or not self.tool_manager:
            # Simple LLM call without tools
            response = await self._call_llm(messages)
            return response, tools_used
        
        # Iterative tool calling
        current_messages = messages.copy()
        tool_call_count = 0
        
        while tool_call_count < max_tool_calls:
            # Get available tools
            available_tools = self.tool_manager.get_available_tools()
            
            # Call LLM with tools
            response = await self._call_llm_with_tools(current_messages, available_tools)
            
            # Check if LLM wants to use tools
            tool_calls = self._extract_tool_calls(response)
            
            if not tool_calls:
                # No more tool calls, return final response
                return response, tools_used
            
            # Execute tool calls
            for tool_call in tool_calls:
                try:
                    tool_result = await self.tool_manager.execute_tool(
                        tool_call["name"],
                        tool_call["arguments"]
                    )
                    
                    # Handle large tool outputs
                    processed_result = self._process_tool_output(tool_result)
                    
                    # Add tool result to conversation
                    current_messages.append({
                        "role": "tool",
                        "content": f"Tool '{tool_call['name']}' result: {processed_result}",
                        "tool_call_id": tool_call.get("id", "")
                    })
                    
                    tools_used.append(tool_call["name"])
                    self.metrics["tools_called"] += 1
                    
                except Exception as e:
                    logger.error(f"Tool execution error: {e}")
                    current_messages.append({
                        "role": "tool",
                        "content": f"Tool '{tool_call['name']}' failed: {str(e)}",
                        "tool_call_id": tool_call.get("id", "")
                    })
            
            tool_call_count += 1
        
        # Max tool calls reached, get final response
        final_response = await self._call_llm(current_messages)
        return final_response, tools_used
    
    async def _call_llm(self, messages: List[Dict[str, str]]) -> str:
        """Call the LLM with messages."""
        if self.config.model.startswith("gpt") and self.openai_client:
            return await self._call_openai(messages)
        elif self.config.model.startswith("claude") and self.anthropic_client:
            return await self._call_anthropic(messages)
        else:
            raise ValueError(f"Unsupported model or missing API key: {self.config.model}")
    
    async def _call_openai(self, messages: List[Dict[str, str]]) -> str:
        """Call OpenAI API."""
        try:
            response = await asyncio.to_thread(
                self.openai_client.chat.completions.create,
                model=self.config.model,
                messages=messages,
                temperature=self.config.temperature,
                max_tokens=min(4000, self.config.max_tokens // 2)
            )
            
            self.total_tokens_used += response.usage.total_tokens
            return response.choices[0].message.content
            
        except Exception as e:
            logger.error(f"OpenAI API error: {e}")
            raise
    
    async def _call_anthropic(self, messages: List[Dict[str, str]]) -> str:
        """Call Anthropic API."""
        try:
            # Convert messages format for Anthropic
            system_message = ""
            user_messages = []
            
            for msg in messages:
                if msg["role"] == "system":
                    system_message = msg["content"]
                else:
                    user_messages.append(msg)
            
            response = await asyncio.to_thread(
                self.anthropic_client.messages.create,
                model=self.config.model,
                system=system_message,
                messages=user_messages,
                temperature=self.config.temperature,
                max_tokens=min(4000, self.config.max_tokens // 2)
            )
            
            self.total_tokens_used += response.usage.input_tokens + response.usage.output_tokens
            return response.content[0].text
            
        except Exception as e:
            logger.error(f"Anthropic API error: {e}")
            raise
    
    async def _call_llm_with_tools(
        self,
        messages: List[Dict[str, str]],
        tools: List[Dict[str, Any]]
    ) -> str:
        """Call LLM with tool definitions."""
        if self.config.model.startswith("gpt") and self.openai_client:
            try:
                response = await asyncio.to_thread(
                    self.openai_client.chat.completions.create,
                    model=self.config.model,
                    messages=messages,
                    tools=tools,
                    temperature=self.config.temperature,
                    max_tokens=min(4000, self.config.max_tokens // 2)
                )
                
                self.total_tokens_used += response.usage.total_tokens
                
                # Handle tool calls or regular response
                choice = response.choices[0]
                if choice.message.tool_calls:
                    return json.dumps({
                        "tool_calls": [
                            {
                                "id": tc.id,
                                "name": tc.function.name,
                                "arguments": json.loads(tc.function.arguments)
                            }
                            for tc in choice.message.tool_calls
                        ]
                    })
                else:
                    return choice.message.content
                    
            except Exception as e:
                logger.error(f"OpenAI tools API error: {e}")
                # Fallback to regular call
                return await self._call_openai(messages)
        else:
            # Fallback for models without native tool support
            return await self._call_llm(messages)
    
    def _extract_tool_calls(self, response: str) -> List[Dict[str, Any]]:
        """Extract tool calls from LLM response."""
        try:
            # Try to parse as JSON with tool calls
            data = json.loads(response)
            if "tool_calls" in data:
                return data["tool_calls"]
        except json.JSONDecodeError:
            pass
        
        return []
    
    def _process_tool_output(self, output: Any, max_length: int = 2000) -> str:
        """Process and potentially truncate tool output."""
        output_str = str(output)
        
        if len(output_str) <= max_length:
            return output_str
        
        # Truncate with summary
        truncated = output_str[:max_length]
        return f"{truncated}... [Output truncated. Original length: {len(output_str)} chars]"
    
    def _build_llm_messages(
        self,
        context_window,
        relevant_memories: List = None
    ) -> List[Dict[str, str]]:
        """Build messages for LLM from context and memory."""
        messages = []
        
        # Add system message
        system_content = self.config.system_prompt
        
        # Add relevant memories to system context
        if relevant_memories:
            memory_context = "\n".join([
                f"Relevant memory: {mem.content}" 
                for mem in relevant_memories[:3]  # Limit to top 3
            ])
            system_content += f"\n\nRelevant context from memory:\n{memory_context}"
        
        messages.append({"role": "system", "content": system_content})
        
        # Add conversation messages
        for msg in context_window.messages:
            messages.append({
                "role": msg.role,
                "content": msg.content
            })
        
        return messages
    
    async def _store_turn_in_memory(
        self,
        user_message: str,
        assistant_response: str,
        tools_used: List[str]
    ) -> None:
        """Store conversation turn in memory system."""
        if not self.memory_system:
            return
        
        # Store user message in working memory
        self.memory_system.store_memory(
            content=user_message,
            memory_type="working",
            importance=0.7,
            metadata={"role": "user", "timestamp": datetime.now().isoformat()}
        )
        
        # Store assistant response in working memory
        importance = 0.8 if tools_used else 0.6  # Higher importance if tools were used
        self.memory_system.store_memory(
            content=assistant_response,
            memory_type="working",
            importance=importance,
            metadata={
                "role": "assistant",
                "tools_used": tools_used,
                "timestamp": datetime.now().isoformat()
            }
        )
        
        # Store tool usage information if applicable
        if tools_used:
            tool_summary = f"Used tools: {', '.join(tools_used)} in response to: {user_message[:100]}..."
            self.memory_system.store_memory(
                content=tool_summary,
                memory_type="short_term",
                importance=0.9,
                metadata={"type": "tool_usage", "tools": tools_used}
            )
    
    def _update_metrics(self, turn: ConversationTurn, response_time: timedelta) -> None:
        """Update performance metrics."""
        self.metrics["total_turns"] += 1
        
        if turn.context_compressed:
            self.metrics["compressions_performed"] += 1
        
        if turn.tools_used:
            self.metrics["tools_called"] += len(turn.tools_used)
        
        # Update average response time
        current_avg = self.metrics["avg_response_time"]
        new_avg = (current_avg * (self.metrics["total_turns"] - 1) + response_time.total_seconds()) / self.metrics["total_turns"]
        self.metrics["avg_response_time"] = new_avg
        
        # Calculate token efficiency (responses per token)
        if self.total_tokens_used > 0:
            self.metrics["token_efficiency"] = self.metrics["total_turns"] / self.total_tokens_used
    
    def get_conversation_summary(self) -> Dict[str, Any]:
        """Get a summary of the current conversation."""
        if not self.conversation_turns:
            return {"status": "No conversation yet"}
        
        return {
            "session_duration": str(datetime.now() - self.session_start),
            "total_turns": len(self.conversation_turns),
            "total_tokens": self.total_tokens_used,
            "context_compressions": sum(1 for turn in self.conversation_turns if turn.context_compressed),
            "tools_used": sum(len(turn.tools_used or []) for turn in self.conversation_turns),
            "avg_tokens_per_turn": self.total_tokens_used / len(self.conversation_turns) if self.conversation_turns else 0,
            "context_stats": self.context_manager.get_context_stats(),
            "memory_stats": self.memory_system.get_memory_stats() if self.memory_system else None,
            "performance_metrics": self.metrics
        }
    
    def save_conversation_episode(self, title: str = None) -> str:
        """Save the current conversation as an episode."""
        if not self.memory_system or not self.conversation_turns:
            return "No conversation to save or memory system disabled"
        
        # Generate title if not provided
        if not title:
            first_message = self.conversation_turns[0].user_message
            title = f"Conversation starting with: {first_message[:50]}..."
        
        # Create summary
        summary_parts = []
        for i, turn in enumerate(self.conversation_turns[:5]):  # First 5 turns
            summary_parts.append(f"Turn {i+1}: {turn.user_message[:100]}...")
        
        if len(self.conversation_turns) > 5:
            summary_parts.append(f"... and {len(self.conversation_turns) - 5} more turns")
        
        summary = "\n".join(summary_parts)
        
        # Extract key topics (simple keyword extraction)
        all_text = " ".join([
            turn.user_message + " " + turn.assistant_response 
            for turn in self.conversation_turns
        ])
        # This is a simple approach - could be enhanced with NLP
        key_topics = ["conversation", "assistant", "user"]  # Placeholder
        
        # Calculate importance based on conversation length and tool usage
        importance = min(1.0, len(self.conversation_turns) / 20 + 
                        sum(len(turn.tools_used or []) for turn in self.conversation_turns) / 10)
        
        episode_id = self.memory_system.store_episode(
            title=title,
            summary=summary,
            start_time=self.session_start,
            end_time=datetime.now(),
            message_count=len(self.conversation_turns) * 2,  # User + assistant messages
            key_topics=key_topics,
            participants=["user", "assistant"],
            importance_score=importance,
            metadata={
                "agent_name": self.config.name,
                "model_used": self.config.model,
                "total_tokens": self.total_tokens_used,
                "tools_used": list(set(
                    tool for turn in self.conversation_turns 
                    for tool in (turn.tools_used or [])
                ))
            }
        )
        
        return episode_id
    
    def reset_conversation(self) -> None:
        """Reset the conversation state."""
        self.conversation_turns.clear()
        self.context_manager = ContextManager(
            model_name=self.config.model,
            max_tokens=self.config.max_tokens,
            compression_ratio=self.config.compression_ratio
        )
        self.session_start = datetime.now()
        self.total_tokens_used = 0
        
        # Reset metrics
        self.metrics = {
            "total_turns": 0,
            "compressions_performed": 0,
            "tools_called": 0,
            "memory_retrievals": 0,
            "avg_response_time": 0.0,
            "token_efficiency": 0.0
        }
        
        logger.info("Conversation reset")
    
    def get_context_stats(self) -> Dict[str, Any]:
        """Get current context statistics."""
        return self.context_manager.get_context_stats()
    
    def force_context_compression(self) -> None:
        """Force context compression."""
        self.context_manager.compress_context(force=True)
        self.metrics["compressions_performed"] += 1
    
    def retrieve_relevant_context(self, query: str, limit: int = 5) -> List[Message]:
        """Retrieve relevant context from current conversation."""
        return self.context_manager.retrieve_relevant_context(query, limit)
    
    def close(self) -> None:
        """Clean up resources."""
        if self.memory_system:
            self.memory_system.close()
        
        logger.info(f"AgentSystem {self.config.name} closed")