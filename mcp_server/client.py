"""Client MCP de MaintiDoc (L3.3).

Lance le serveur « maintidoc-gmao » en sous-processus (transport stdio) et suit le cycle
de vie MCP : initialize -> notifications/initialized -> tools/list -> tools/call.

Le workflow LangGraph appelle ces méthodes de façon DÉTERMINISTE (ce n'est pas le LLM qui
choisit d'appeler create_ticket) : les jetons d'identité et d'approbation sont injectés ici,
jamais exposés au modèle.
"""
from __future__ import annotations

import asyncio
import json
import sys
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from config import settings


class MCPToolError(RuntimeError):
    """Erreur renvoyée par un outil MCP (accès refusé, équipement inconnu…)."""


class GMAOClient:
    def __init__(self, user_token: str):
        self.user_token = user_token
        self.params = StdioServerParameters(command=sys.executable, args=["-m", "mcp_server.server"],
                                            cwd=str(settings.root_dir))

    # ------------------------------------------------------------ bas niveau
    async def _call(self, tool: str, args: dict[str, Any]) -> dict:
        async with stdio_client(self.params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                result = await session.call_tool(tool, args)
        text = "".join(getattr(c, "text", "") for c in result.content)
        if result.isError:
            raise MCPToolError(text)
        if result.structuredContent:
            sc = result.structuredContent
            return sc.get("result", sc) if isinstance(sc, dict) else sc
        return json.loads(text)

    def call(self, tool: str, **args) -> dict:
        return asyncio.run(self._call(tool, args))

    async def _list_tools(self) -> list[dict]:
        async with stdio_client(self.params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                tools = await session.list_tools()
        return [{"name": t.name, "description": t.description, "input_schema": t.inputSchema} for t in tools.tools]

    def list_tools(self) -> list[dict]:
        return asyncio.run(self._list_tools())

    # ------------------------------------------------------------ outils métier
    def get_equipment_history(self, equipment_id: str, limit: int = 10) -> dict:
        return self.call("get_equipment_history", equipment_id=equipment_id, user_token=self.user_token, limit=limit)

    def get_open_tickets(self, equipment_id: str) -> dict:
        return self.call("get_open_tickets", equipment_id=equipment_id, user_token=self.user_token)

    def create_ticket(self, equipment_id: str, title: str, description: str, approval_token: str,
                      priority: str = "normale") -> dict:
        return self.call("create_ticket", equipment_id=equipment_id, title=title, description=description,
                         approval_token=approval_token, user_token=self.user_token, priority=priority)
