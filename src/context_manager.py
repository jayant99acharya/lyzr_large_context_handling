"""
Context Manager - Core component for handling large contexts in multi-turn conversations.

This module implements intelligent context window management with compression,
summarization, and adaptive token management.
"""

import tiktoken
import numpy as np
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass, field
from datetime import datetime
import json
import logging
from sentence_transformers import SentenceTransformer
from sklearn.metrics.pairwise import cosine_similarity

logger = logging.getLogger(__name__)


@dataclass
class Message:
    """Represents a single message in the conversation."""
    role: str
    content: str
    timestamp: datetime = field(default_factory=datetime.now)
    tokens: int = 0
    importance_score: float = 0.0
    metadata: Dict[str, Any] = field(default_factory=dict)
    embedding: Optional[np.ndarray] = None


@dataclass
class ContextWindow:
    """Represents the current context window with metadata."""
    messages: List[Message]
    total_tokens: int
    compression_ratio: float
    last_compressed: Optional[datetime] = None


class ContextManager:
    """
    Manages conversation context with intelligent compression and retrieval.
    
    Features:
    - Adaptive context window management
    - Semantic compression using embeddings
    - Importance scoring for message retention
    - Token-aware operations for different models
    """
    
    def __init__(
        self,
        model_name: str = "gpt-4",
        max_tokens: int = 8000,
        compression_ratio: float = 0.3,
        embedding_model: str = "all-MiniLM-L6-v2"
    ):
        self.model_name = model_name
        self.max_tokens = max_tokens
        self.compression_ratio = compression_ratio
        self.messages: List[Message] = []
        self.compressed_summaries: List[str] = []
        
        # Initialize tokenizer and embedding model
        try:
            self.tokenizer = tiktoken.encoding_for_model(model_name)
        except KeyError:
            # Fallback for unknown models
            self.tokenizer = tiktoken.get_encoding("cl100k_base")
            
        self.embedding_model = SentenceTransformer(embedding_model)
        
        # Context management settings
        self.importance_decay = 0.95  # How quickly importance decays over time
        self.semantic_threshold = 0.7  # Similarity threshold for compression
        self.working_memory_size = 10  # Number of recent messages to always keep
        
    def add_message(
        self, 
        role: str, 
        content: str, 
        metadata: Optional[Dict[str, Any]] = None
    ) -> None:
        """Add a new message to the context."""
        message = Message(
            role=role,
            content=content,
            metadata=metadata or {},
            tokens=self.count_tokens(content)
        )
        
        # Generate embedding for semantic operations
        message.embedding = self.embedding_model.encode(content)
        
        # Calculate importance score
        message.importance_score = self._calculate_importance_score(message)
        
        self.messages.append(message)
        logger.debug(f"Added message: {role} ({message.tokens} tokens)")
        
        # Check if compression is needed
        if self._should_compress():
            self.compress_context()
    
    def count_tokens(self, text: str) -> int:
        """Count tokens in text using the model's tokenizer."""
        return len(self.tokenizer.encode(text))
    
    def get_total_tokens(self) -> int:
        """Get total tokens in current context."""
        return sum(msg.tokens for msg in self.messages)
    
    def get_context_window(self, max_tokens: Optional[int] = None) -> ContextWindow:
        """
        Get the current context window, applying compression if needed.
        
        Args:
            max_tokens: Override the default max tokens limit
            
        Returns:
            ContextWindow with messages that fit within token limit
        """
        limit = max_tokens or self.max_tokens
        
        if self.get_total_tokens() <= limit:
            return ContextWindow(
                messages=self.messages.copy(),
                total_tokens=self.get_total_tokens(),
                compression_ratio=1.0
            )
        
        # Need to compress or truncate
        return self._create_compressed_window(limit)
    
    def compress_context(self, force: bool = False) -> None:
        """
        Compress the context using semantic similarity and importance scoring.
        
        Args:
            force: Force compression even if not needed
        """
        if not force and not self._should_compress():
            return
            
        logger.info("Starting context compression...")
        
        # Always preserve working memory (recent messages)
        working_memory = self.messages[-self.working_memory_size:]
        older_messages = self.messages[:-self.working_memory_size]
        
        if not older_messages:
            return
            
        # Group similar messages for compression
        message_groups = self._group_similar_messages(older_messages)
        
        # Compress each group
        compressed_messages = []
        for group in message_groups:
            if len(group) > 1:
                # Multiple similar messages - compress to summary
                summary = self._compress_message_group(group)
                compressed_messages.append(summary)
            else:
                # Single message - keep if important enough
                if group[0].importance_score > 0.5:
                    compressed_messages.append(group[0])
        
        # Update message list
        self.messages = compressed_messages + working_memory
        
        # Store compression summary
        compression_summary = f"Compressed {len(older_messages)} messages to {len(compressed_messages)} at {datetime.now()}"
        self.compressed_summaries.append(compression_summary)
        
        logger.info(f"Context compressed: {len(older_messages)} -> {len(compressed_messages)} messages")
    
    def retrieve_relevant_context(
        self, 
        query: str, 
        limit: int = 5,
        similarity_threshold: float = 0.6
    ) -> List[Message]:
        """
        Retrieve messages most relevant to the query using semantic similarity.
        
        Args:
            query: The query to find relevant context for
            limit: Maximum number of messages to return
            similarity_threshold: Minimum similarity score
            
        Returns:
            List of relevant messages sorted by relevance
        """
        if not self.messages:
            return []
            
        query_embedding = self.embedding_model.encode(query)
        
        # Calculate similarities
        similarities = []
        for msg in self.messages:
            if msg.embedding is not None:
                similarity = cosine_similarity(
                    query_embedding.reshape(1, -1),
                    msg.embedding.reshape(1, -1)
                )[0][0]
                similarities.append((msg, similarity))
        
        # Filter and sort by similarity
        relevant_messages = [
            (msg, sim) for msg, sim in similarities 
            if sim >= similarity_threshold
        ]
        relevant_messages.sort(key=lambda x: x[1], reverse=True)
        
        return [msg for msg, _ in relevant_messages[:limit]]
    
    def get_context_stats(self) -> Dict[str, Any]:
        """Get statistics about the current context."""
        return {
            "total_messages": len(self.messages),
            "total_tokens": self.get_total_tokens(),
            "max_tokens": self.max_tokens,
            "utilization": self.get_total_tokens() / self.max_tokens,
            "compression_events": len(self.compressed_summaries),
            "working_memory_size": self.working_memory_size,
            "oldest_message": self.messages[0].timestamp if self.messages else None,
            "newest_message": self.messages[-1].timestamp if self.messages else None
        }
    
    def _should_compress(self) -> bool:
        """Determine if context compression is needed."""
        return self.get_total_tokens() > self.max_tokens * 0.8
    
    def _calculate_importance_score(self, message: Message) -> float:
        """
        Calculate importance score for a message based on various factors.
        
        Factors considered:
        - Recency (newer messages are more important)
        - Length (longer messages might be more important)
        - Role (system messages might be more important)
        - Keywords (presence of important keywords)
        """
        score = 0.0
        
        # Recency factor (0.1 to 1.0)
        position = len(self.messages)
        recency_score = max(0.1, 1.0 - (position * 0.01))
        score += recency_score * 0.4
        
        # Length factor (normalized)
        length_score = min(1.0, message.tokens / 100)
        score += length_score * 0.2
        
        # Role factor
        role_weights = {
            "system": 0.9,
            "assistant": 0.7,
            "user": 0.8,
            "tool": 0.6
        }
        score += role_weights.get(message.role, 0.5) * 0.2
        
        # Content keywords (simple heuristic)
        important_keywords = [
            "important", "critical", "error", "warning", "summary",
            "conclusion", "result", "analysis", "recommendation"
        ]
        keyword_score = sum(
            1 for keyword in important_keywords 
            if keyword.lower() in message.content.lower()
        ) / len(important_keywords)
        score += keyword_score * 0.2
        
        return min(1.0, score)
    
    def _group_similar_messages(
        self, 
        messages: List[Message], 
        similarity_threshold: float = 0.7
    ) -> List[List[Message]]:
        """Group messages by semantic similarity."""
        if not messages:
            return []
            
        groups = []
        used_indices = set()
        
        for i, msg1 in enumerate(messages):
            if i in used_indices or msg1.embedding is None:
                continue
                
            group = [msg1]
            used_indices.add(i)
            
            for j, msg2 in enumerate(messages[i+1:], i+1):
                if j in used_indices or msg2.embedding is None:
                    continue
                    
                similarity = cosine_similarity(
                    msg1.embedding.reshape(1, -1),
                    msg2.embedding.reshape(1, -1)
                )[0][0]
                
                if similarity >= similarity_threshold:
                    group.append(msg2)
                    used_indices.add(j)
            
            groups.append(group)
        
        return groups
    
    def _compress_message_group(self, messages: List[Message]) -> Message:
        """Compress a group of similar messages into a single summary message."""
        # Combine content from all messages
        combined_content = "\n".join(msg.content for msg in messages)
        
        # Create a summary (simple approach - could use LLM for better summaries)
        summary_content = self._create_simple_summary(messages)
        
        # Create summary message with combined metadata
        summary_message = Message(
            role="system",
            content=f"[COMPRESSED SUMMARY] {summary_content}",
            timestamp=messages[-1].timestamp,  # Use latest timestamp
            tokens=self.count_tokens(summary_content),
            importance_score=max(msg.importance_score for msg in messages),
            metadata={
                "compressed_from": len(messages),
                "original_tokens": sum(msg.tokens for msg in messages),
                "compression_ratio": self.count_tokens(summary_content) / sum(msg.tokens for msg in messages)
            }
        )
        
        # Generate embedding for the summary
        summary_message.embedding = self.embedding_model.encode(summary_content)
        
        return summary_message
    
    def _create_simple_summary(self, messages: List[Message]) -> str:
        """Create a simple summary of message group."""
        if len(messages) == 1:
            return messages[0].content
            
        # Extract key information
        roles = set(msg.role for msg in messages)
        total_tokens = sum(msg.tokens for msg in messages)
        time_span = messages[-1].timestamp - messages[0].timestamp
        
        # Create summary
        summary = f"Summary of {len(messages)} messages from {', '.join(roles)} "
        summary += f"({total_tokens} tokens, {time_span.total_seconds():.0f}s span): "
        
        # Add key content (first and last message snippets)
        if messages:
            first_snippet = messages[0].content[:100] + "..." if len(messages[0].content) > 100 else messages[0].content
            last_snippet = messages[-1].content[:100] + "..." if len(messages[-1].content) > 100 else messages[-1].content
            summary += f"Started with: {first_snippet} | Ended with: {last_snippet}"
        
        return summary
    
    def _create_compressed_window(self, max_tokens: int) -> ContextWindow:
        """Create a compressed context window that fits within token limit."""
        # Always include recent messages (working memory)
        working_memory = self.messages[-self.working_memory_size:]
        working_memory_tokens = sum(msg.tokens for msg in working_memory)
        
        if working_memory_tokens >= max_tokens:
            # Even working memory is too large, truncate it
            truncated_memory = []
            token_count = 0
            for msg in reversed(working_memory):
                if token_count + msg.tokens <= max_tokens:
                    truncated_memory.insert(0, msg)
                    token_count += msg.tokens
                else:
                    break
            
            return ContextWindow(
                messages=truncated_memory,
                total_tokens=token_count,
                compression_ratio=token_count / self.get_total_tokens()
            )
        
        # Add older messages by importance until we hit the limit
        older_messages = self.messages[:-self.working_memory_size]
        older_messages.sort(key=lambda x: x.importance_score, reverse=True)
        
        selected_messages = []
        token_count = working_memory_tokens
        
        for msg in older_messages:
            if token_count + msg.tokens <= max_tokens:
                selected_messages.append(msg)
                token_count += msg.tokens
            else:
                break
        
        # Combine and sort by timestamp
        all_selected = selected_messages + working_memory
        all_selected.sort(key=lambda x: x.timestamp)
        
        return ContextWindow(
            messages=all_selected,
            total_tokens=token_count,
            compression_ratio=token_count / self.get_total_tokens()
        )