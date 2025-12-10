"""
MCP domain models for tool definitions and responses
"""

from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field


class MCPToolSchema(BaseModel):
    """Schema definition for an MCP tool"""
    key: str = Field(description="Unique tool identifier")
    name: str = Field(description="Tool name")
    description: str = Field(description="Tool description")
    input_schema: Dict[str, Any] = Field(description="JSON schema for tool input parameters")
    enabled: bool = Field(default=True, description="Whether the tool is enabled")


class MCPToolCall(BaseModel):
    """Represents a call to an MCP tool"""
    tool_name: str = Field(description="Name of the tool to call")
    parameters: Dict[str, Any] = Field(description="Parameters for the tool call")


class MCPToolResult(BaseModel):
    """Result from an MCP tool execution"""
    success: bool = Field(description="Whether the tool call was successful")
    result: Optional[Any] = Field(default=None, description="Tool execution result")
    error: Optional[str] = Field(default=None, description="Error message if execution failed")


class MCPServerInfo(BaseModel):
    """Information about the MCP server"""
    name: str = Field(description="Server name")
    version: str = Field(description="Server version")
    tools: List[MCPToolSchema] = Field(description="Available tools")
    capabilities: Dict[str, Any] = Field(description="Server capabilities")


class MCPConnectionStatus(BaseModel):
    """Status of MCP client connection"""
    connected: bool = Field(description="Whether client is connected to server")
    server_info: Optional[MCPServerInfo] = Field(default=None, description="Server information if connected")
    last_error: Optional[str] = Field(default=None, description="Last connection error")
    tools_count: int = Field(default=0, description="Number of available tools")
