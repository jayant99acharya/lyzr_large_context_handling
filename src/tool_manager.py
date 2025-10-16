"""
Tool Manager - Handles tool integration with intelligent output processing.

This module manages tool execution, handles large outputs, and provides
smart truncation and summarization for tool results that exceed context limits.
"""

import asyncio
import json
import logging
import subprocess
import requests
from typing import Dict, List, Any, Optional, Callable, Union
from dataclasses import dataclass
from datetime import datetime
import tempfile
import os
from pathlib import Path

logger = logging.getLogger(__name__)


@dataclass
class ToolDefinition:
    """Definition of a tool that can be called by the agent."""
    name: str
    description: str
    parameters: Dict[str, Any]
    function: Callable
    max_output_length: int = 5000
    async_execution: bool = False
    timeout: int = 30


@dataclass
class ToolResult:
    """Result of a tool execution."""
    tool_name: str
    success: bool
    result: Any
    error: Optional[str] = None
    execution_time: float = 0.0
    output_truncated: bool = False
    original_length: int = 0


class ToolManager:
    """
    Manages tool execution with intelligent output handling.
    
    Features:
    - Built-in tools for common operations
    - Custom tool registration
    - Large output handling and truncation
    - Async tool execution
    - Error handling and timeouts
    - Output summarization for large results
    """
    
    def __init__(self, max_output_length: int = 5000):
        self.tools: Dict[str, ToolDefinition] = {}
        self.max_output_length = max_output_length
        self.execution_history: List[ToolResult] = []
        
        # Register built-in tools
        self._register_builtin_tools()
        
        logger.info("ToolManager initialized with built-in tools")
    
    def _register_builtin_tools(self) -> None:
        """Register built-in tools."""
        
        # File operations
        self.register_tool(
            name="read_file",
            description="Read contents of a file",
            parameters={
                "type": "object",
                "properties": {
                    "file_path": {
                        "type": "string",
                        "description": "Path to the file to read"
                    }
                },
                "required": ["file_path"]
            },
            function=self._read_file,
            max_output_length=10000
        )
        
        self.register_tool(
            name="write_file",
            description="Write content to a file",
            parameters={
                "type": "object",
                "properties": {
                    "file_path": {
                        "type": "string",
                        "description": "Path to the file to write"
                    },
                    "content": {
                        "type": "string",
                        "description": "Content to write to the file"
                    }
                },
                "required": ["file_path", "content"]
            },
            function=self._write_file
        )
        
        self.register_tool(
            name="list_directory",
            description="List contents of a directory",
            parameters={
                "type": "object",
                "properties": {
                    "directory_path": {
                        "type": "string",
                        "description": "Path to the directory to list"
                    },
                    "recursive": {
                        "type": "boolean",
                        "description": "Whether to list recursively",
                        "default": False
                    }
                },
                "required": ["directory_path"]
            },
            function=self._list_directory
        )
        
        # Web operations
        self.register_tool(
            name="web_search",
            description="Search the web for information",
            parameters={
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Search query"
                    },
                    "num_results": {
                        "type": "integer",
                        "description": "Number of results to return",
                        "default": 5
                    }
                },
                "required": ["query"]
            },
            function=self._web_search,
            max_output_length=8000
        )
        
        self.register_tool(
            name="fetch_url",
            description="Fetch content from a URL",
            parameters={
                "type": "object",
                "properties": {
                    "url": {
                        "type": "string",
                        "description": "URL to fetch"
                    }
                },
                "required": ["url"]
            },
            function=self._fetch_url,
            max_output_length=15000
        )
        
        # System operations
        self.register_tool(
            name="execute_command",
            description="Execute a system command",
            parameters={
                "type": "object",
                "properties": {
                    "command": {
                        "type": "string",
                        "description": "Command to execute"
                    },
                    "working_directory": {
                        "type": "string",
                        "description": "Working directory for command execution",
                        "default": "."
                    }
                },
                "required": ["command"]
            },
            function=self._execute_command,
            max_output_length=8000,
            timeout=60
        )
        
        # Data processing
        self.register_tool(
            name="analyze_data",
            description="Analyze structured data (JSON, CSV)",
            parameters={
                "type": "object",
                "properties": {
                    "data": {
                        "type": "string",
                        "description": "Data to analyze (JSON string or CSV)"
                    },
                    "analysis_type": {
                        "type": "string",
                        "description": "Type of analysis to perform",
                        "enum": ["summary", "statistics", "structure"]
                    }
                },
                "required": ["data", "analysis_type"]
            },
            function=self._analyze_data,
            max_output_length=6000
        )
    
    def register_tool(
        self,
        name: str,
        description: str,
        parameters: Dict[str, Any],
        function: Callable,
        max_output_length: int = None,
        async_execution: bool = False,
        timeout: int = 30
    ) -> None:
        """Register a new tool."""
        tool_def = ToolDefinition(
            name=name,
            description=description,
            parameters=parameters,
            function=function,
            max_output_length=max_output_length or self.max_output_length,
            async_execution=async_execution,
            timeout=timeout
        )
        
        self.tools[name] = tool_def
        logger.info(f"Registered tool: {name}")
    
    def get_available_tools(self) -> List[Dict[str, Any]]:
        """Get list of available tools in OpenAI function format."""
        tools = []
        
        for tool_name, tool_def in self.tools.items():
            tools.append({
                "type": "function",
                "function": {
                    "name": tool_name,
                    "description": tool_def.description,
                    "parameters": tool_def.parameters
                }
            })
        
        return tools
    
    async def execute_tool(
        self,
        tool_name: str,
        arguments: Dict[str, Any]
    ) -> ToolResult:
        """Execute a tool with the given arguments."""
        if tool_name not in self.tools:
            return ToolResult(
                tool_name=tool_name,
                success=False,
                result=None,
                error=f"Tool '{tool_name}' not found"
            )
        
        tool_def = self.tools[tool_name]
        start_time = datetime.now()
        
        try:
            # Execute tool function
            if tool_def.async_execution:
                result = await asyncio.wait_for(
                    tool_def.function(**arguments),
                    timeout=tool_def.timeout
                )
            else:
                result = await asyncio.wait_for(
                    asyncio.to_thread(tool_def.function, **arguments),
                    timeout=tool_def.timeout
                )
            
            execution_time = (datetime.now() - start_time).total_seconds()
            
            # Process output
            processed_result, truncated, original_length = self._process_output(
                result, tool_def.max_output_length
            )
            
            tool_result = ToolResult(
                tool_name=tool_name,
                success=True,
                result=processed_result,
                execution_time=execution_time,
                output_truncated=truncated,
                original_length=original_length
            )
            
            self.execution_history.append(tool_result)
            logger.info(f"Tool '{tool_name}' executed successfully in {execution_time:.2f}s")
            
            return tool_result
            
        except asyncio.TimeoutError:
            error_msg = f"Tool '{tool_name}' timed out after {tool_def.timeout}s"
            logger.error(error_msg)
            
            tool_result = ToolResult(
                tool_name=tool_name,
                success=False,
                result=None,
                error=error_msg,
                execution_time=tool_def.timeout
            )
            
            self.execution_history.append(tool_result)
            return tool_result
            
        except Exception as e:
            execution_time = (datetime.now() - start_time).total_seconds()
            error_msg = f"Tool '{tool_name}' failed: {str(e)}"
            logger.error(error_msg)
            
            tool_result = ToolResult(
                tool_name=tool_name,
                success=False,
                result=None,
                error=error_msg,
                execution_time=execution_time
            )
            
            self.execution_history.append(tool_result)
            return tool_result
    
    def _process_output(
        self,
        output: Any,
        max_length: int
    ) -> tuple[str, bool, int]:
        """Process tool output, applying truncation if necessary."""
        output_str = str(output)
        original_length = len(output_str)
        
        if original_length <= max_length:
            return output_str, False, original_length
        
        # Truncate with intelligent summarization
        truncated = self._intelligent_truncate(output_str, max_length)
        
        return truncated, True, original_length
    
    def _intelligent_truncate(self, text: str, max_length: int) -> str:
        """Intelligently truncate text while preserving important information."""
        if len(text) <= max_length:
            return text
        
        # Reserve space for truncation message
        available_length = max_length - 200
        
        # Try to find natural break points
        lines = text.split('\n')
        
        if len(lines) > 1:
            # Multi-line output - try to preserve structure
            result_lines = []
            current_length = 0
            
            # Always include first few lines
            for i, line in enumerate(lines[:5]):
                if current_length + len(line) + 1 <= available_length // 2:
                    result_lines.append(line)
                    current_length += len(line) + 1
                else:
                    break
            
            # Add separator
            result_lines.append("... [middle content truncated] ...")
            
            # Include last few lines if space allows
            remaining_length = available_length - current_length - 50
            last_lines = []
            
            for line in reversed(lines[-5:]):
                if len(line) + 1 <= remaining_length:
                    last_lines.insert(0, line)
                    remaining_length -= len(line) + 1
                else:
                    break
            
            result_lines.extend(last_lines)
            truncated_text = '\n'.join(result_lines)
        else:
            # Single line - truncate with beginning and end
            half_length = available_length // 2
            truncated_text = (
                text[:half_length] + 
                " ... [middle truncated] ... " + 
                text[-half_length:]
            )
        
        # Add truncation summary
        truncation_info = f"\n\n[TRUNCATED: Original length {len(text)} chars, showing {len(truncated_text)} chars]"
        
        return truncated_text + truncation_info
    
    # Built-in tool implementations
    
    def _read_file(self, file_path: str) -> str:
        """Read file contents."""
        try:
            path = Path(file_path)
            if not path.exists():
                return f"Error: File '{file_path}' does not exist"
            
            if path.is_dir():
                return f"Error: '{file_path}' is a directory, not a file"
            
            with open(path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            return content
            
        except Exception as e:
            return f"Error reading file: {str(e)}"
    
    def _write_file(self, file_path: str, content: str) -> str:
        """Write content to file."""
        try:
            path = Path(file_path)
            path.parent.mkdir(parents=True, exist_ok=True)
            
            with open(path, 'w', encoding='utf-8') as f:
                f.write(content)
            
            return f"Successfully wrote {len(content)} characters to '{file_path}'"
            
        except Exception as e:
            return f"Error writing file: {str(e)}"
    
    def _list_directory(self, directory_path: str, recursive: bool = False) -> str:
        """List directory contents."""
        try:
            path = Path(directory_path)
            if not path.exists():
                return f"Error: Directory '{directory_path}' does not exist"
            
            if not path.is_dir():
                return f"Error: '{directory_path}' is not a directory"
            
            items = []
            
            if recursive:
                for item in path.rglob('*'):
                    relative_path = item.relative_to(path)
                    item_type = "DIR" if item.is_dir() else "FILE"
                    size = item.stat().st_size if item.is_file() else 0
                    items.append(f"{item_type}: {relative_path} ({size} bytes)")
            else:
                for item in path.iterdir():
                    item_type = "DIR" if item.is_dir() else "FILE"
                    size = item.stat().st_size if item.is_file() else 0
                    items.append(f"{item_type}: {item.name} ({size} bytes)")
            
            return f"Contents of '{directory_path}':\n" + "\n".join(sorted(items))
            
        except Exception as e:
            return f"Error listing directory: {str(e)}"
    
    def _web_search(self, query: str, num_results: int = 5) -> str:
        """Perform web search (placeholder implementation)."""
        # This is a placeholder - in a real implementation, you would
        # integrate with a search API like Google Custom Search, Bing, etc.
        return f"Web search results for '{query}' (placeholder - {num_results} results requested)"
    
    def _fetch_url(self, url: str) -> str:
        """Fetch content from URL."""
        try:
            response = requests.get(url, timeout=30, headers={
                'User-Agent': 'Mozilla/5.0 (compatible; AI Agent)'
            })
            response.raise_for_status()
            
            content_type = response.headers.get('content-type', '').lower()
            
            if 'text' in content_type or 'html' in content_type:
                return response.text
            else:
                return f"Binary content from {url} (Content-Type: {content_type}, Size: {len(response.content)} bytes)"
                
        except Exception as e:
            return f"Error fetching URL: {str(e)}"
    
    def _execute_command(self, command: str, working_directory: str = ".") -> str:
        """Execute system command."""
        try:
            result = subprocess.run(
                command,
                shell=True,
                cwd=working_directory,
                capture_output=True,
                text=True,
                timeout=60
            )
            
            output = f"Command: {command}\n"
            output += f"Return code: {result.returncode}\n"
            
            if result.stdout:
                output += f"STDOUT:\n{result.stdout}\n"
            
            if result.stderr:
                output += f"STDERR:\n{result.stderr}\n"
            
            return output
            
        except subprocess.TimeoutExpired:
            return f"Command '{command}' timed out after 60 seconds"
        except Exception as e:
            return f"Error executing command: {str(e)}"
    
    def _analyze_data(self, data: str, analysis_type: str) -> str:
        """Analyze structured data."""
        try:
            # Try to parse as JSON first
            try:
                parsed_data = json.loads(data)
                data_type = "JSON"
            except json.JSONDecodeError:
                # Try to parse as CSV
                lines = data.strip().split('\n')
                if len(lines) > 1 and ',' in lines[0]:
                    parsed_data = [line.split(',') for line in lines]
                    data_type = "CSV"
                else:
                    return "Error: Data is not valid JSON or CSV format"
            
            if analysis_type == "structure":
                if data_type == "JSON":
                    return self._analyze_json_structure(parsed_data)
                else:
                    return self._analyze_csv_structure(parsed_data)
            
            elif analysis_type == "summary":
                if data_type == "JSON":
                    return self._summarize_json_data(parsed_data)
                else:
                    return self._summarize_csv_data(parsed_data)
            
            elif analysis_type == "statistics":
                if data_type == "JSON":
                    return self._calculate_json_statistics(parsed_data)
                else:
                    return self._calculate_csv_statistics(parsed_data)
            
            else:
                return f"Unknown analysis type: {analysis_type}"
                
        except Exception as e:
            return f"Error analyzing data: {str(e)}"
    
    def _analyze_json_structure(self, data: Any) -> str:
        """Analyze JSON data structure."""
        def analyze_value(value, path="root"):
            if isinstance(value, dict):
                result = f"{path}: object with {len(value)} keys\n"
                for key, val in list(value.items())[:5]:  # Limit to first 5 keys
                    result += analyze_value(val, f"{path}.{key}")
                if len(value) > 5:
                    result += f"{path}: ... and {len(value) - 5} more keys\n"
                return result
            elif isinstance(value, list):
                result = f"{path}: array with {len(value)} items\n"
                if value:
                    result += analyze_value(value[0], f"{path}[0]")
                return result
            else:
                return f"{path}: {type(value).__name__} = {str(value)[:50]}{'...' if len(str(value)) > 50 else ''}\n"
        
        return "JSON Structure Analysis:\n" + analyze_value(data)
    
    def _analyze_csv_structure(self, data: List[List[str]]) -> str:
        """Analyze CSV data structure."""
        if not data:
            return "Empty CSV data"
        
        headers = data[0] if data else []
        rows = data[1:] if len(data) > 1 else []
        
        result = f"CSV Structure Analysis:\n"
        result += f"Columns: {len(headers)}\n"
        result += f"Rows: {len(rows)}\n"
        result += f"Headers: {', '.join(headers[:10])}{'...' if len(headers) > 10 else ''}\n"
        
        if rows:
            result += f"Sample row: {', '.join(rows[0][:5])}{'...' if len(rows[0]) > 5 else ''}\n"
        
        return result
    
    def _summarize_json_data(self, data: Any) -> str:
        """Summarize JSON data."""
        def count_types(obj):
            if isinstance(obj, dict):
                counts = {"objects": 1, "keys": len(obj)}
                for value in obj.values():
                    sub_counts = count_types(value)
                    for k, v in sub_counts.items():
                        counts[k] = counts.get(k, 0) + v
                return counts
            elif isinstance(obj, list):
                counts = {"arrays": 1, "items": len(obj)}
                for item in obj:
                    sub_counts = count_types(item)
                    for k, v in sub_counts.items():
                        counts[k] = counts.get(k, 0) + v
                return counts
            else:
                type_name = type(obj).__name__
                return {type_name: 1}
        
        counts = count_types(data)
        
        summary = "JSON Data Summary:\n"
        for data_type, count in sorted(counts.items()):
            summary += f"{data_type}: {count}\n"
        
        return summary
    
    def _summarize_csv_data(self, data: List[List[str]]) -> str:
        """Summarize CSV data."""
        if not data:
            return "Empty CSV data"
        
        headers = data[0]
        rows = data[1:]
        
        summary = f"CSV Data Summary:\n"
        summary += f"Total columns: {len(headers)}\n"
        summary += f"Total rows: {len(rows)}\n"
        
        # Analyze each column
        for i, header in enumerate(headers[:5]):  # Limit to first 5 columns
            column_values = [row[i] for row in rows if i < len(row)]
            non_empty = [v for v in column_values if v.strip()]
            
            summary += f"\nColumn '{header}':\n"
            summary += f"  Non-empty values: {len(non_empty)}/{len(column_values)}\n"
            
            if non_empty:
                summary += f"  Sample values: {', '.join(non_empty[:3])}\n"
        
        if len(headers) > 5:
            summary += f"\n... and {len(headers) - 5} more columns"
        
        return summary
    
    def _calculate_json_statistics(self, data: Any) -> str:
        """Calculate statistics for JSON data."""
        # This is a simplified implementation
        return "JSON statistics calculation not implemented in this demo"
    
    def _calculate_csv_statistics(self, data: List[List[str]]) -> str:
        """Calculate statistics for CSV data."""
        # This is a simplified implementation
        return "CSV statistics calculation not implemented in this demo"
    
    def get_execution_history(self, limit: int = 10) -> List[ToolResult]:
        """Get recent tool execution history."""
        return self.execution_history[-limit:]
    
    def get_tool_stats(self) -> Dict[str, Any]:
        """Get statistics about tool usage."""
        if not self.execution_history:
            return {"total_executions": 0}
        
        successful = sum(1 for result in self.execution_history if result.success)
        failed = len(self.execution_history) - successful
        
        avg_execution_time = sum(
            result.execution_time for result in self.execution_history
        ) / len(self.execution_history)
        
        tool_usage = {}
        for result in self.execution_history:
            tool_usage[result.tool_name] = tool_usage.get(result.tool_name, 0) + 1
        
        truncated_outputs = sum(
            1 for result in self.execution_history if result.output_truncated
        )
        
        return {
            "total_executions": len(self.execution_history),
            "successful": successful,
            "failed": failed,
            "success_rate": successful / len(self.execution_history),
            "avg_execution_time": avg_execution_time,
            "tool_usage": tool_usage,
            "truncated_outputs": truncated_outputs,
            "available_tools": list(self.tools.keys())
        }