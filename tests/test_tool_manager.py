"""
Tests for the Tool Manager module.
"""

import pytest
import tempfile
import os
import asyncio
from unittest.mock import Mock, patch, AsyncMock

import sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.tool_manager import ToolManager, ToolDefinition, ToolResult


class TestToolManager:
    """Test cases for ToolManager class."""
    
    def setup_method(self):
        """Set up test fixtures."""
        self.tool_manager = ToolManager(max_output_length=1000)
    
    def test_initialization(self):
        """Test ToolManager initialization."""
        assert self.tool_manager.max_output_length == 1000
        assert len(self.tool_manager.tools) > 0  # Should have built-in tools
        assert len(self.tool_manager.execution_history) == 0
    
    def test_builtin_tools_registered(self):
        """Test that built-in tools are properly registered."""
        expected_tools = [
            "read_file", "write_file", "list_directory",
            "web_search", "fetch_url", "execute_command", "analyze_data"
        ]
        
        for tool_name in expected_tools:
            assert tool_name in self.tool_manager.tools
            tool_def = self.tool_manager.tools[tool_name]
            assert isinstance(tool_def, ToolDefinition)
            assert tool_def.name == tool_name
            assert tool_def.description
            assert tool_def.parameters
            assert callable(tool_def.function)
    
    def test_register_custom_tool(self):
        """Test registering a custom tool."""
        def custom_function(x: int, y: int) -> int:
            return x + y
        
        self.tool_manager.register_tool(
            name="add_numbers",
            description="Add two numbers",
            parameters={
                "type": "object",
                "properties": {
                    "x": {"type": "integer"},
                    "y": {"type": "integer"}
                },
                "required": ["x", "y"]
            },
            function=custom_function
        )
        
        assert "add_numbers" in self.tool_manager.tools
        tool_def = self.tool_manager.tools["add_numbers"]
        assert tool_def.name == "add_numbers"
        assert tool_def.function == custom_function
    
    def test_get_available_tools(self):
        """Test getting available tools in OpenAI format."""
        tools = self.tool_manager.get_available_tools()
        
        assert isinstance(tools, list)
        assert len(tools) > 0
        
        # Check format
        for tool in tools:
            assert "type" in tool
            assert tool["type"] == "function"
            assert "function" in tool
            assert "name" in tool["function"]
            assert "description" in tool["function"]
            assert "parameters" in tool["function"]
    
    @pytest.mark.asyncio
    async def test_execute_tool_success(self):
        """Test successful tool execution."""
        # Register a simple test tool
        def test_function(message: str) -> str:
            return f"Hello, {message}!"
        
        self.tool_manager.register_tool(
            name="test_tool",
            description="Test tool",
            parameters={
                "type": "object",
                "properties": {
                    "message": {"type": "string"}
                },
                "required": ["message"]
            },
            function=test_function
        )
        
        # Execute the tool
        result = await self.tool_manager.execute_tool(
            "test_tool",
            {"message": "World"}
        )
        
        assert isinstance(result, ToolResult)
        assert result.success is True
        assert result.result == "Hello, World!"
        assert result.error is None
        assert result.execution_time > 0
        assert len(self.tool_manager.execution_history) == 1
    
    @pytest.mark.asyncio
    async def test_execute_tool_not_found(self):
        """Test executing a non-existent tool."""
        result = await self.tool_manager.execute_tool(
            "nonexistent_tool",
            {"param": "value"}
        )
        
        assert isinstance(result, ToolResult)
        assert result.success is False
        assert "not found" in result.error
        assert result.result is None
    
    @pytest.mark.asyncio
    async def test_execute_tool_with_error(self):
        """Test tool execution with error."""
        def error_function():
            raise ValueError("Test error")
        
        self.tool_manager.register_tool(
            name="error_tool",
            description="Tool that raises error",
            parameters={"type": "object", "properties": {}},
            function=error_function
        )
        
        result = await self.tool_manager.execute_tool("error_tool", {})
        
        assert result.success is False
        assert "Test error" in result.error
        assert result.result is None
    
    def test_output_processing_no_truncation(self):
        """Test output processing when no truncation is needed."""
        output = "Short output"
        processed, truncated, original_length = self.tool_manager._process_output(output, 1000)
        
        assert processed == output
        assert truncated is False
        assert original_length == len(output)
    
    def test_output_processing_with_truncation(self):
        """Test output processing with truncation."""
        long_output = "A" * 2000  # Longer than max_output_length
        processed, truncated, original_length = self.tool_manager._process_output(long_output, 1000)
        
        assert len(processed) <= 1000
        assert truncated is True
        assert original_length == 2000
        assert "TRUNCATED" in processed
    
    def test_intelligent_truncate_multiline(self):
        """Test intelligent truncation with multiline text."""
        lines = ["Line 1", "Line 2", "Line 3", "Line 4", "Line 5"] * 20
        long_text = "\n".join(lines)
        
        truncated = self.tool_manager._intelligent_truncate(long_text, 500)
        
        assert len(truncated) <= 500
        assert "middle content truncated" in truncated
        assert "Line 1" in truncated  # Should preserve beginning
    
    def test_intelligent_truncate_single_line(self):
        """Test intelligent truncation with single line text."""
        long_text = "A" * 1000
        
        truncated = self.tool_manager._intelligent_truncate(long_text, 500)
        
        assert len(truncated) <= 500
        assert "middle truncated" in truncated
        assert truncated.startswith("A")  # Should preserve beginning
        # The truncated text ends with truncation info, not the original character
        assert "TRUNCATED:" in truncated  # Check for truncation marker instead
    
    @pytest.mark.asyncio
    async def test_read_file_tool(self):
        """Test the built-in read_file tool."""
        # Create a temporary file
        with tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.txt') as f:
            f.write("Test file content")
            temp_file = f.name
        
        try:
            result = await self.tool_manager.execute_tool(
                "read_file",
                {"file_path": temp_file}
            )
            
            assert result.success is True
            assert "Test file content" in result.result
        finally:
            os.unlink(temp_file)
    
    @pytest.mark.asyncio
    async def test_write_file_tool(self):
        """Test the built-in write_file tool."""
        with tempfile.TemporaryDirectory() as temp_dir:
            file_path = os.path.join(temp_dir, "test_output.txt")
            content = "Test content to write"
            
            result = await self.tool_manager.execute_tool(
                "write_file",
                {"file_path": file_path, "content": content}
            )
            
            assert result.success is True
            assert "Successfully wrote" in result.result
            
            # Verify file was created
            assert os.path.exists(file_path)
            with open(file_path, 'r') as f:
                assert f.read() == content
    
    @pytest.mark.asyncio
    async def test_list_directory_tool(self):
        """Test the built-in list_directory tool."""
        with tempfile.TemporaryDirectory() as temp_dir:
            # Create some test files
            test_files = ["file1.txt", "file2.txt"]
            for filename in test_files:
                with open(os.path.join(temp_dir, filename), 'w') as f:
                    f.write("test")
            
            result = await self.tool_manager.execute_tool(
                "list_directory",
                {"directory_path": temp_dir}
            )
            
            assert result.success is True
            for filename in test_files:
                assert filename in result.result
    
    @pytest.mark.asyncio
    async def test_analyze_data_tool_json(self):
        """Test the analyze_data tool with JSON data."""
        json_data = '{"name": "John", "age": 30, "city": "New York"}'
        
        result = await self.tool_manager.execute_tool(
            "analyze_data",
            {"data": json_data, "analysis_type": "structure"}
        )
        
        assert result.success is True
        assert "JSON Structure Analysis" in result.result
        assert "object" in result.result
    
    @pytest.mark.asyncio
    async def test_analyze_data_tool_csv(self):
        """Test the analyze_data tool with CSV data."""
        csv_data = "name,age,city\nJohn,30,New York\nJane,25,Boston"
        
        result = await self.tool_manager.execute_tool(
            "analyze_data",
            {"data": csv_data, "analysis_type": "structure"}
        )
        
        assert result.success is True
        assert "CSV Structure Analysis" in result.result
        assert "Columns: 3" in result.result
        assert "Rows: 2" in result.result
    
    def test_get_execution_history(self):
        """Test getting execution history."""
        # Initially empty
        history = self.tool_manager.get_execution_history()
        assert len(history) == 0
        
        # Add some mock history
        mock_result = ToolResult(
            tool_name="test_tool",
            success=True,
            result="test result",
            execution_time=0.1
        )
        self.tool_manager.execution_history.append(mock_result)
        
        history = self.tool_manager.get_execution_history()
        assert len(history) == 1
        assert history[0] == mock_result
    
    def test_get_tool_stats(self):
        """Test getting tool usage statistics."""
        # Initially no executions
        stats = self.tool_manager.get_tool_stats()
        assert stats["total_executions"] == 0
        
        # Add some mock history
        successful_result = ToolResult("tool1", True, "result", execution_time=0.1)
        failed_result = ToolResult("tool2", False, None, error="error", execution_time=0.2)
        
        self.tool_manager.execution_history.extend([successful_result, failed_result])
        
        stats = self.tool_manager.get_tool_stats()
        assert stats["total_executions"] == 2
        assert stats["successful"] == 1
        assert stats["failed"] == 1
        assert stats["success_rate"] == 0.5
        # Use approximate comparison for floating point
        assert abs(stats["avg_execution_time"] - 0.15) < 0.001
        assert "tool1" in stats["tool_usage"]
        assert "tool2" in stats["tool_usage"]


if __name__ == "__main__":
    pytest.main([__file__])