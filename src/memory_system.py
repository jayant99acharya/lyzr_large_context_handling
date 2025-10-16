"""
Memory System - Hierarchical memory architecture for long-term context retention.

This module implements a multi-layered memory system that mimics human cognition:
- Working Memory: Current conversation context
- Short-term Memory: Recent session summaries
- Long-term Memory: Persistent knowledge base
- Episodic Memory: Specific conversation episodes
"""

import json
import sqlite3
import numpy as np
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass, field, asdict
from datetime import datetime, timedelta
from pathlib import Path
import logging
from sentence_transformers import SentenceTransformer
import chromadb
from chromadb.config import Settings

logger = logging.getLogger(__name__)


@dataclass
class MemoryItem:
    """Represents a single memory item with metadata."""
    id: str
    content: str
    memory_type: str  # working, short_term, long_term, episodic
    timestamp: datetime
    importance: float
    access_count: int = 0
    last_accessed: Optional[datetime] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    embedding: Optional[List[float]] = None


@dataclass
class Episode:
    """Represents a conversation episode."""
    id: str
    title: str
    summary: str
    start_time: datetime
    end_time: datetime
    message_count: int
    key_topics: List[str]
    participants: List[str]
    importance_score: float
    metadata: Dict[str, Any] = field(default_factory=dict)


class MemorySystem:
    """
    Hierarchical memory system for managing different types of conversational memory.
    
    Features:
    - Working memory for current context
    - Short-term memory for recent sessions
    - Long-term memory for persistent knowledge
    - Episodic memory for conversation episodes
    - Semantic search across all memory types
    - Automatic memory consolidation and cleanup
    """
    
    def __init__(
        self,
        db_path: str = "./data/memory.db",
        vector_db_path: str = "./data/vectors",
        embedding_model: str = "all-MiniLM-L6-v2",
        max_working_memory: int = 50,
        max_short_term_memory: int = 500
    ):
        self.db_path = Path(db_path)
        self.vector_db_path = Path(vector_db_path)
        self.max_working_memory = max_working_memory
        self.max_short_term_memory = max_short_term_memory
        
        # Create directories if they don't exist
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.vector_db_path.mkdir(parents=True, exist_ok=True)
        
        # Initialize embedding model
        self.embedding_model = SentenceTransformer(embedding_model)
        
        # Initialize databases
        self._init_sqlite_db()
        self._init_vector_db()
        
        # Memory consolidation settings
        self.consolidation_threshold = 0.8  # Similarity threshold for consolidation
        self.decay_factor = 0.95  # How quickly importance decays
        self.cleanup_interval = timedelta(hours=24)  # How often to run cleanup
        
    def _init_sqlite_db(self) -> None:
        """Initialize SQLite database for structured memory storage."""
        self.conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self.conn.execute("PRAGMA foreign_keys = ON")
        
        # Create tables
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS memory_items (
                id TEXT PRIMARY KEY,
                content TEXT NOT NULL,
                memory_type TEXT NOT NULL,
                timestamp REAL NOT NULL,
                importance REAL NOT NULL,
                access_count INTEGER DEFAULT 0,
                last_accessed REAL,
                metadata TEXT
            );
            
            CREATE TABLE IF NOT EXISTS episodes (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                summary TEXT NOT NULL,
                start_time REAL NOT NULL,
                end_time REAL NOT NULL,
                message_count INTEGER NOT NULL,
                key_topics TEXT,
                participants TEXT,
                importance_score REAL NOT NULL,
                metadata TEXT
            );
            
            CREATE INDEX IF NOT EXISTS idx_memory_type ON memory_items(memory_type);
            CREATE INDEX IF NOT EXISTS idx_timestamp ON memory_items(timestamp);
            CREATE INDEX IF NOT EXISTS idx_importance ON memory_items(importance);
            CREATE INDEX IF NOT EXISTS idx_episode_time ON episodes(start_time, end_time);
        """)
        self.conn.commit()
        
    def _init_vector_db(self) -> None:
        """Initialize ChromaDB for vector storage and similarity search."""
        self.chroma_client = chromadb.PersistentClient(
            path=str(self.vector_db_path),
            settings=Settings(anonymized_telemetry=False)
        )
        
        # Create collections for different memory types
        self.collections = {}
        for memory_type in ["working", "short_term", "long_term", "episodic"]:
            try:
                self.collections[memory_type] = self.chroma_client.get_collection(
                    name=f"memory_{memory_type}"
                )
            except ValueError:
                self.collections[memory_type] = self.chroma_client.create_collection(
                    name=f"memory_{memory_type}",
                    metadata={"hnsw:space": "cosine"}
                )
    
    def store_memory(
        self,
        content: str,
        memory_type: str,
        importance: float = 0.5,
        metadata: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Store a new memory item.
        
        Args:
            content: The content to store
            memory_type: Type of memory (working, short_term, long_term, episodic)
            importance: Importance score (0.0 to 1.0)
            metadata: Additional metadata
            
        Returns:
            Memory item ID
        """
        memory_id = f"{memory_type}_{datetime.now().timestamp()}_{hash(content) % 10000}"
        
        # Create memory item
        memory_item = MemoryItem(
            id=memory_id,
            content=content,
            memory_type=memory_type,
            timestamp=datetime.now(),
            importance=importance,
            metadata=metadata or {}
        )
        
        # Generate embedding
        embedding = self.embedding_model.encode(content).tolist()
        memory_item.embedding = embedding
        
        # Store in SQLite
        self.conn.execute("""
            INSERT INTO memory_items 
            (id, content, memory_type, timestamp, importance, metadata)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            memory_item.id,
            memory_item.content,
            memory_item.memory_type,
            memory_item.timestamp.timestamp(),
            memory_item.importance,
            json.dumps(memory_item.metadata)
        ))
        
        # Store in vector database
        self.collections[memory_type].add(
            ids=[memory_id],
            embeddings=[embedding],
            documents=[content],
            metadatas=[{
                "timestamp": memory_item.timestamp.timestamp(),
                "importance": importance,
                "memory_type": memory_type
            }]
        )
        
        self.conn.commit()
        
        # Check if cleanup is needed
        self._maybe_cleanup_memory(memory_type)
        
        logger.debug(f"Stored memory item: {memory_id} ({memory_type})")
        return memory_id
    
    def retrieve_memories(
        self,
        query: str,
        memory_types: Optional[List[str]] = None,
        limit: int = 10,
        min_similarity: float = 0.6,
        time_range: Optional[Tuple[datetime, datetime]] = None
    ) -> List[MemoryItem]:
        """
        Retrieve memories based on semantic similarity and filters.
        
        Args:
            query: Search query
            memory_types: Types of memory to search (default: all)
            limit: Maximum number of results
            min_similarity: Minimum similarity threshold
            time_range: Optional time range filter
            
        Returns:
            List of relevant memory items
        """
        if memory_types is None:
            memory_types = ["working", "short_term", "long_term", "episodic"]
        
        query_embedding = self.embedding_model.encode(query).tolist()
        
        all_results = []
        
        for memory_type in memory_types:
            if memory_type not in self.collections:
                continue
                
            # Search in vector database
            results = self.collections[memory_type].query(
                query_embeddings=[query_embedding],
                n_results=limit * 2,  # Get more results to filter
                include=["documents", "metadatas", "distances"]
            )
            
            # Process results
            for i, (doc, metadata, distance) in enumerate(zip(
                results["documents"][0],
                results["metadatas"][0], 
                results["distances"][0]
            )):
                similarity = 1 - distance  # Convert distance to similarity
                
                if similarity < min_similarity:
                    continue
                
                # Apply time filter if specified
                if time_range:
                    item_time = datetime.fromtimestamp(metadata["timestamp"])
                    if not (time_range[0] <= item_time <= time_range[1]):
                        continue
                
                # Get full memory item from SQLite
                memory_item = self._get_memory_item_by_id(results["ids"][0][i])
                if memory_item:
                    # Update access statistics
                    self._update_access_stats(memory_item.id)
                    all_results.append((memory_item, similarity))
        
        # Sort by similarity and importance
        all_results.sort(key=lambda x: x[1] * x[0].importance, reverse=True)
        
        return [item for item, _ in all_results[:limit]]
    
    def store_episode(
        self,
        title: str,
        summary: str,
        start_time: datetime,
        end_time: datetime,
        message_count: int,
        key_topics: List[str],
        participants: List[str],
        importance_score: float = 0.5,
        metadata: Optional[Dict[str, Any]] = None
    ) -> str:
        """Store a conversation episode."""
        episode_id = f"episode_{start_time.timestamp()}_{hash(title) % 10000}"
        
        episode = Episode(
            id=episode_id,
            title=title,
            summary=summary,
            start_time=start_time,
            end_time=end_time,
            message_count=message_count,
            key_topics=key_topics,
            participants=participants,
            importance_score=importance_score,
            metadata=metadata or {}
        )
        
        # Store in SQLite
        self.conn.execute("""
            INSERT INTO episodes 
            (id, title, summary, start_time, end_time, message_count, 
             key_topics, participants, importance_score, metadata)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            episode.id,
            episode.title,
            episode.summary,
            episode.start_time.timestamp(),
            episode.end_time.timestamp(),
            episode.message_count,
            json.dumps(episode.key_topics),
            json.dumps(episode.participants),
            episode.importance_score,
            json.dumps(episode.metadata)
        ))
        
        # Also store episode summary as episodic memory
        self.store_memory(
            content=f"Episode: {title}\nSummary: {summary}\nTopics: {', '.join(key_topics)}",
            memory_type="episodic",
            importance=importance_score,
            metadata={
                "episode_id": episode_id,
                "participants": participants,
                "message_count": message_count
            }
        )
        
        self.conn.commit()
        logger.info(f"Stored episode: {episode_id}")
        return episode_id
    
    def get_episodes(
        self,
        limit: int = 10,
        time_range: Optional[Tuple[datetime, datetime]] = None,
        min_importance: float = 0.0
    ) -> List[Episode]:
        """Retrieve conversation episodes."""
        query = """
            SELECT * FROM episodes 
            WHERE importance_score >= ?
        """
        params = [min_importance]
        
        if time_range:
            query += " AND start_time >= ? AND end_time <= ?"
            params.extend([time_range[0].timestamp(), time_range[1].timestamp()])
        
        query += " ORDER BY importance_score DESC, start_time DESC LIMIT ?"
        params.append(limit)
        
        cursor = self.conn.execute(query, params)
        episodes = []
        
        for row in cursor.fetchall():
            episode = Episode(
                id=row[0],
                title=row[1],
                summary=row[2],
                start_time=datetime.fromtimestamp(row[3]),
                end_time=datetime.fromtimestamp(row[4]),
                message_count=row[5],
                key_topics=json.loads(row[6]),
                participants=json.loads(row[7]),
                importance_score=row[8],
                metadata=json.loads(row[9]) if row[9] else {}
            )
            episodes.append(episode)
        
        return episodes
    
    def consolidate_memories(self, memory_type: str = "short_term") -> int:
        """
        Consolidate similar memories to reduce redundancy.
        
        Args:
            memory_type: Type of memory to consolidate
            
        Returns:
            Number of memories consolidated
        """
        # Get all memories of the specified type
        cursor = self.conn.execute("""
            SELECT id, content, importance FROM memory_items 
            WHERE memory_type = ? 
            ORDER BY importance DESC
        """, (memory_type,))
        
        memories = cursor.fetchall()
        if len(memories) < 2:
            return 0
        
        consolidated_count = 0
        processed_ids = set()
        
        for i, (id1, content1, importance1) in enumerate(memories):
            if id1 in processed_ids:
                continue
                
            similar_memories = [id1]
            
            # Find similar memories
            for j, (id2, content2, importance2) in enumerate(memories[i+1:], i+1):
                if id2 in processed_ids:
                    continue
                
                # Calculate similarity
                emb1 = self.embedding_model.encode(content1)
                emb2 = self.embedding_model.encode(content2)
                similarity = np.dot(emb1, emb2) / (np.linalg.norm(emb1) * np.linalg.norm(emb2))
                
                if similarity >= self.consolidation_threshold:
                    similar_memories.append(id2)
                    processed_ids.add(id2)
            
            # Consolidate if we found similar memories
            if len(similar_memories) > 1:
                self._consolidate_memory_group(similar_memories, memory_type)
                consolidated_count += len(similar_memories) - 1
                processed_ids.update(similar_memories)
        
        logger.info(f"Consolidated {consolidated_count} memories in {memory_type}")
        return consolidated_count
    
    def cleanup_old_memories(self, max_age_days: int = 30) -> int:
        """Remove old, low-importance memories."""
        cutoff_time = datetime.now() - timedelta(days=max_age_days)
        
        # Delete old, low-importance memories
        cursor = self.conn.execute("""
            DELETE FROM memory_items 
            WHERE timestamp < ? AND importance < 0.3 AND memory_type != 'long_term'
            RETURNING id, memory_type
        """, (cutoff_time.timestamp(),))
        
        deleted_items = cursor.fetchall()
        
        # Remove from vector database
        for item_id, memory_type in deleted_items:
            try:
                self.collections[memory_type].delete(ids=[item_id])
            except Exception as e:
                logger.warning(f"Failed to delete {item_id} from vector DB: {e}")
        
        self.conn.commit()
        
        deleted_count = len(deleted_items)
        logger.info(f"Cleaned up {deleted_count} old memories")
        return deleted_count
    
    def get_memory_stats(self) -> Dict[str, Any]:
        """Get statistics about the memory system."""
        stats = {}
        
        # Count memories by type
        cursor = self.conn.execute("""
            SELECT memory_type, COUNT(*), AVG(importance), AVG(access_count)
            FROM memory_items 
            GROUP BY memory_type
        """)
        
        memory_stats = {}
        for row in cursor.fetchall():
            memory_stats[row[0]] = {
                "count": row[1],
                "avg_importance": row[2],
                "avg_access_count": row[3]
            }
        
        stats["memory_by_type"] = memory_stats
        
        # Episode statistics
        cursor = self.conn.execute("""
            SELECT COUNT(*), AVG(importance_score), AVG(message_count)
            FROM episodes
        """)
        episode_row = cursor.fetchone()
        stats["episodes"] = {
            "count": episode_row[0],
            "avg_importance": episode_row[1],
            "avg_message_count": episode_row[2]
        }
        
        # Total memory usage
        cursor = self.conn.execute("SELECT COUNT(*) FROM memory_items")
        stats["total_memories"] = cursor.fetchone()[0]
        
        return stats
    
    def _get_memory_item_by_id(self, memory_id: str) -> Optional[MemoryItem]:
        """Retrieve a memory item by ID."""
        cursor = self.conn.execute("""
            SELECT * FROM memory_items WHERE id = ?
        """, (memory_id,))
        
        row = cursor.fetchone()
        if not row:
            return None
        
        return MemoryItem(
            id=row[0],
            content=row[1],
            memory_type=row[2],
            timestamp=datetime.fromtimestamp(row[3]),
            importance=row[4],
            access_count=row[5],
            last_accessed=datetime.fromtimestamp(row[6]) if row[6] else None,
            metadata=json.loads(row[7]) if row[7] else {}
        )
    
    def _update_access_stats(self, memory_id: str) -> None:
        """Update access statistics for a memory item."""
        self.conn.execute("""
            UPDATE memory_items 
            SET access_count = access_count + 1, last_accessed = ?
            WHERE id = ?
        """, (datetime.now().timestamp(), memory_id))
        self.conn.commit()
    
    def _maybe_cleanup_memory(self, memory_type: str) -> None:
        """Check if memory cleanup is needed and perform it."""
        if memory_type == "working" and self._get_memory_count("working") > self.max_working_memory:
            self._cleanup_working_memory()
        elif memory_type == "short_term" and self._get_memory_count("short_term") > self.max_short_term_memory:
            self._cleanup_short_term_memory()
    
    def _get_memory_count(self, memory_type: str) -> int:
        """Get count of memories of a specific type."""
        cursor = self.conn.execute("""
            SELECT COUNT(*) FROM memory_items WHERE memory_type = ?
        """, (memory_type,))
        return cursor.fetchone()[0]
    
    def _cleanup_working_memory(self) -> None:
        """Clean up working memory by moving old items to short-term."""
        # Move oldest working memories to short-term
        cursor = self.conn.execute("""
            SELECT id, content, importance, metadata FROM memory_items 
            WHERE memory_type = 'working' 
            ORDER BY timestamp ASC 
            LIMIT ?
        """, (self.max_working_memory // 2,))
        
        items_to_move = cursor.fetchall()
        
        for item_id, content, importance, metadata in items_to_move:
            # Create summary for short-term memory
            summary = content[:200] + "..." if len(content) > 200 else content
            
            # Store in short-term memory
            self.store_memory(
                content=f"[FROM WORKING] {summary}",
                memory_type="short_term",
                importance=importance * 0.8,  # Slightly reduce importance
                metadata=json.loads(metadata) if metadata else {}
            )
            
            # Remove from working memory
            self._delete_memory_item(item_id)
        
        logger.info(f"Moved {len(items_to_move)} items from working to short-term memory")
    
    def _cleanup_short_term_memory(self) -> None:
        """Clean up short-term memory by removing low-importance items."""
        # Remove lowest importance items
        cursor = self.conn.execute("""
            SELECT id FROM memory_items 
            WHERE memory_type = 'short_term' 
            ORDER BY importance ASC, access_count ASC
            LIMIT ?
        """, (self.max_short_term_memory // 4,))
        
        items_to_delete = [row[0] for row in cursor.fetchall()]
        
        for item_id in items_to_delete:
            self._delete_memory_item(item_id)
        
        logger.info(f"Deleted {len(items_to_delete)} low-importance short-term memories")
    
    def _delete_memory_item(self, memory_id: str) -> None:
        """Delete a memory item from both SQLite and vector database."""
        # Get memory type first
        cursor = self.conn.execute("""
            SELECT memory_type FROM memory_items WHERE id = ?
        """, (memory_id,))
        row = cursor.fetchone()
        
        if row:
            memory_type = row[0]
            
            # Delete from SQLite
            self.conn.execute("DELETE FROM memory_items WHERE id = ?", (memory_id,))
            
            # Delete from vector database
            try:
                self.collections[memory_type].delete(ids=[memory_id])
            except Exception as e:
                logger.warning(f"Failed to delete {memory_id} from vector DB: {e}")
            
            self.conn.commit()
    
    def _consolidate_memory_group(self, memory_ids: List[str], memory_type: str) -> None:
        """Consolidate a group of similar memories into one."""
        # Get all memories in the group
        placeholders = ",".join("?" * len(memory_ids))
        cursor = self.conn.execute(f"""
            SELECT content, importance, metadata FROM memory_items 
            WHERE id IN ({placeholders})
        """, memory_ids)
        
        memories = cursor.fetchall()
        
        # Create consolidated content
        contents = [mem[0] for mem in memories]
        max_importance = max(mem[1] for mem in memories)
        
        consolidated_content = f"[CONSOLIDATED] Summary of {len(memories)} related memories: "
        consolidated_content += " | ".join(contents[:3])  # Take first 3 for summary
        if len(contents) > 3:
            consolidated_content += f" | ... and {len(contents) - 3} more similar items"
        
        # Store consolidated memory
        self.store_memory(
            content=consolidated_content,
            memory_type=memory_type,
            importance=max_importance,
            metadata={"consolidated_from": len(memory_ids)}
        )
        
        # Delete original memories
        for memory_id in memory_ids:
            self._delete_memory_item(memory_id)
    
    def close(self) -> None:
        """Close database connections."""
        if hasattr(self, 'conn'):
            self.conn.close()