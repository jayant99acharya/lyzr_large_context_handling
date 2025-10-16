"""
Demo Application - Web interface for the Large Context Handling System.

This Flask application provides a web interface to demonstrate the capabilities
of the multi-turn agent system with large context handling.
"""

import asyncio
import json
import logging
import os
from datetime import datetime
from typing import Dict, Any, List

from flask import Flask, render_template, request, jsonify, session
from flask_cors import CORS
from flask_socketio import SocketIO, emit
import uuid

# Add parent directory to path to import our modules
import sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.agent_system import AgentSystem, AgentConfig
from src.multi_agent_system import MultiAgentSystem, AgentRole
from src.context_manager import ContextManager
from src.memory_system import MemorySystem

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Initialize Flask app
app = Flask(__name__)
app.config['SECRET_KEY'] = 'large_context_demo_secret_key'
CORS(app)
socketio = SocketIO(app, cors_allowed_origins="*")

# Global system instances
agent_systems: Dict[str, AgentSystem] = {}
multi_agent_systems: Dict[str, MultiAgentSystem] = {}
demo_sessions: Dict[str, Dict[str, Any]] = {}


def get_session_id() -> str:
    """Get or create session ID."""
    if 'session_id' not in session:
        session['session_id'] = str(uuid.uuid4())
    return session['session_id']


def get_or_create_agent_system(session_id: str) -> AgentSystem:
    """Get or create an agent system for the session."""
    if session_id not in agent_systems:
        config = AgentConfig(
            name=f"demo_agent_{session_id[:8]}",
            model="gpt-4",
            max_tokens=8000,
            system_prompt="You are a helpful AI assistant demonstrating large context handling capabilities. You can maintain context across long conversations and use various tools to help users.",
            compression_ratio=0.3
        )
        
        agent_systems[session_id] = AgentSystem(
            config=config,
            memory_db_path=f"./data/demo_memory_{session_id}.db"
        )
        
        # Initialize demo session data
        demo_sessions[session_id] = {
            'created_at': datetime.now(),
            'message_count': 0,
            'context_compressions': 0,
            'tools_used': [],
            'conversation_history': []
        }
    
    return agent_systems[session_id]


def get_or_create_multi_agent_system(session_id: str) -> MultiAgentSystem:
    """Get or create a multi-agent system for the session."""
    if session_id not in multi_agent_systems:
        multi_agent_systems[session_id] = MultiAgentSystem(
            shared_memory_path=f"./data/multi_agent_memory_{session_id}.db"
        )
        
        # Add some default agents
        system = multi_agent_systems[session_id]
        
        system.add_agent(
            "coordinator",
            role=AgentRole.COORDINATOR,
            expertise="task coordination and planning"
        )
        
        system.add_agent(
            "analyst",
            role=AgentRole.ANALYST,
            expertise="data analysis and insights"
        )
        
        system.add_agent(
            "researcher",
            role=AgentRole.RESEARCHER,
            expertise="information gathering and research"
        )
        
        system.add_agent(
            "writer",
            role=AgentRole.WRITER,
            expertise="content creation and documentation"
        )
    
    return multi_agent_systems[session_id]


@app.route('/')
def index():
    """Main demo page."""
    return render_template('index.html')


@app.route('/single-agent')
def single_agent():
    """Single agent demo page."""
    return render_template('single_agent.html')


@app.route('/multi-agent')
def multi_agent():
    """Multi-agent demo page."""
    return render_template('multi_agent.html')


@app.route('/api/chat', methods=['POST'])
def api_chat():
    """Single agent chat endpoint."""
    try:
        data = request.get_json()
        message = data.get('message', '')
        
        if not message:
            return jsonify({'error': 'Message is required'}), 400
        
        session_id = get_session_id()
        agent_system = get_or_create_agent_system(session_id)
        
        # Process message
        response = agent_system.chat_sync(message)
        
        # Update session data
        demo_sessions[session_id]['message_count'] += 1
        demo_sessions[session_id]['conversation_history'].append({
            'user': message,
            'assistant': response,
            'timestamp': datetime.now().isoformat()
        })
        
        # Get system stats
        context_stats = agent_system.get_context_stats()
        conversation_summary = agent_system.get_conversation_summary()
        
        return jsonify({
            'response': response,
            'context_stats': context_stats,
            'conversation_summary': conversation_summary,
            'session_stats': demo_sessions[session_id]
        })
        
    except Exception as e:
        logger.error(f"Error in chat: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/multi-chat', methods=['POST'])
def api_multi_chat():
    """Multi-agent chat endpoint."""
    try:
        data = request.get_json()
        message = data.get('message', '')
        collaborative = data.get('collaborative', False)
        preferred_agent = data.get('preferred_agent')
        
        if not message:
            return jsonify({'error': 'Message is required'}), 400
        
        session_id = get_session_id()
        multi_system = get_or_create_multi_agent_system(session_id)
        
        # Process message
        response = multi_system.chat_sync(
            message,
            preferred_agent=preferred_agent,
            collaborative=collaborative
        )
        
        # Get system status
        system_status = multi_system.get_system_status()
        agent_list = multi_system.get_agent_list()
        
        return jsonify({
            'response': response,
            'system_status': system_status,
            'agent_list': agent_list,
            'active_agent': multi_system.active_agent
        })
        
    except Exception as e:
        logger.error(f"Error in multi-chat: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/context-stats')
def api_context_stats():
    """Get context statistics."""
    try:
        session_id = get_session_id()
        
        if session_id in agent_systems:
            agent_system = agent_systems[session_id]
            return jsonify({
                'context_stats': agent_system.get_context_stats(),
                'conversation_summary': agent_system.get_conversation_summary()
            })
        else:
            return jsonify({'error': 'No active session'}), 404
            
    except Exception as e:
        logger.error(f"Error getting context stats: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/compress-context', methods=['POST'])
def api_compress_context():
    """Force context compression."""
    try:
        session_id = get_session_id()
        
        if session_id in agent_systems:
            agent_system = agent_systems[session_id]
            agent_system.force_context_compression()
            
            demo_sessions[session_id]['context_compressions'] += 1
            
            return jsonify({
                'message': 'Context compressed successfully',
                'context_stats': agent_system.get_context_stats()
            })
        else:
            return jsonify({'error': 'No active session'}), 404
            
    except Exception as e:
        logger.error(f"Error compressing context: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/reset-session', methods=['POST'])
def api_reset_session():
    """Reset the current session."""
    try:
        session_id = get_session_id()
        
        # Reset single agent system
        if session_id in agent_systems:
            agent_systems[session_id].close()
            del agent_systems[session_id]
        
        # Reset multi-agent system
        if session_id in multi_agent_systems:
            multi_agent_systems[session_id].close()
            del multi_agent_systems[session_id]
        
        # Reset session data
        if session_id in demo_sessions:
            del demo_sessions[session_id]
        
        # Create new session ID
        session['session_id'] = str(uuid.uuid4())
        
        return jsonify({'message': 'Session reset successfully'})
        
    except Exception as e:
        logger.error(f"Error resetting session: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/memory-stats')
def api_memory_stats():
    """Get memory system statistics."""
    try:
        session_id = get_session_id()
        
        stats = {}
        
        if session_id in agent_systems:
            agent_system = agent_systems[session_id]
            if agent_system.memory_system:
                stats['single_agent_memory'] = agent_system.memory_system.get_memory_stats()
        
        if session_id in multi_agent_systems:
            multi_system = multi_agent_systems[session_id]
            if multi_system.shared_memory:
                stats['multi_agent_memory'] = multi_system.shared_memory.get_memory_stats()
        
        return jsonify(stats)
        
    except Exception as e:
        logger.error(f"Error getting memory stats: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/switch-agent', methods=['POST'])
def api_switch_agent():
    """Switch active agent in multi-agent system."""
    try:
        data = request.get_json()
        agent_id = data.get('agent_id')
        
        if not agent_id:
            return jsonify({'error': 'Agent ID is required'}), 400
        
        session_id = get_session_id()
        
        if session_id in multi_agent_systems:
            multi_system = multi_agent_systems[session_id]
            success = multi_system.switch_active_agent(agent_id)
            
            if success:
                return jsonify({
                    'message': f'Switched to agent: {agent_id}',
                    'active_agent': multi_system.active_agent
                })
            else:
                return jsonify({'error': f'Agent {agent_id} not found'}), 404
        else:
            return jsonify({'error': 'No multi-agent system active'}), 404
            
    except Exception as e:
        logger.error(f"Error switching agent: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/demo-scenarios')
def api_demo_scenarios():
    """Get predefined demo scenarios."""
    scenarios = [
        {
            'name': 'Large Document Analysis',
            'description': 'Analyze a large document that exceeds context limits',
            'messages': [
                'Please analyze this large research paper on AI safety. [Imagine a 50-page document is provided here]',
                'What are the key findings from the methodology section?',
                'How do these findings relate to the conclusions?',
                'Can you provide a summary that connects all the main points?'
            ]
        },
        {
            'name': 'Multi-Turn Problem Solving',
            'description': 'Solve a complex problem across multiple conversation turns',
            'messages': [
                'I need to design a distributed system for handling millions of users',
                'What database architecture would you recommend?',
                'How would you handle data consistency across regions?',
                'What about caching strategies?',
                'Can you create a comprehensive architecture document?'
            ]
        },
        {
            'name': 'Tool Integration Demo',
            'description': 'Demonstrate tool usage with large outputs',
            'messages': [
                'Can you read and analyze the contents of a large log file?',
                'Search for error patterns in the data',
                'Generate a report with your findings',
                'What recommendations do you have for fixing the issues?'
            ]
        },
        {
            'name': 'Collaborative Multi-Agent Task',
            'description': 'Use multiple agents to solve a complex task',
            'messages': [
                'I need to create a comprehensive market analysis report for a new product launch',
                'Research the competitive landscape',
                'Analyze market trends and opportunities',
                'Write a professional report with recommendations'
            ]
        }
    ]
    
    return jsonify(scenarios)


# WebSocket events for real-time updates
@socketio.on('connect')
def handle_connect():
    """Handle client connection."""
    session_id = get_session_id()
    emit('connected', {'session_id': session_id})
    logger.info(f"Client connected: {session_id}")


@socketio.on('disconnect')
def handle_disconnect():
    """Handle client disconnection."""
    session_id = session.get('session_id', 'unknown')
    logger.info(f"Client disconnected: {session_id}")


@socketio.on('get_stats')
def handle_get_stats():
    """Send real-time statistics to client."""
    try:
        session_id = get_session_id()
        
        stats = {}
        
        if session_id in agent_systems:
            agent_system = agent_systems[session_id]
            stats['single_agent'] = {
                'context_stats': agent_system.get_context_stats(),
                'conversation_summary': agent_system.get_conversation_summary()
            }
        
        if session_id in multi_agent_systems:
            multi_system = multi_agent_systems[session_id]
            stats['multi_agent'] = {
                'system_status': multi_system.get_system_status(),
                'agent_list': multi_system.get_agent_list()
            }
        
        emit('stats_update', stats)
        
    except Exception as e:
        logger.error(f"Error getting stats: {e}")
        emit('error', {'message': str(e)})


# Add health check endpoint for hosting platforms
@app.route('/health')
def health_check():
    """Health check endpoint for load balancers."""
    return jsonify({
        'status': 'healthy',
        'timestamp': datetime.now().isoformat(),
        'version': '1.0.0'
    })


if __name__ == '__main__':
    # Create data directory
    os.makedirs('./data', exist_ok=True)
    
    # Get port from environment variable (for Heroku/Railway/etc)
    port = int(os.environ.get('PORT', 5000))
    debug = os.environ.get('FLASK_DEBUG', 'false').lower() == 'true'
    
    # Run the app
    socketio.run(
        app,
        host='0.0.0.0',
        port=port,
        debug=debug,
        allow_unsafe_werkzeug=True
    )