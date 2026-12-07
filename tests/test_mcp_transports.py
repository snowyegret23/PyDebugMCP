import asyncio
import os
from pathlib import Path
import socket
import subprocess
import sys
import unittest

from mcp import Client, StdioServerParameters
from mcp.client.stdio import stdio_client


class MCPTransportTests(unittest.IsolatedAsyncioTestCase):
    def server_env(self):
        return {
            **os.environ,
            "PYDEBUG_MCP_NAME": "PyDebugMCP transport test",
            "PYDEBUG_MCP_LOG_LEVEL": "WARNING",
            "PYDEBUG_BRIDGE_URL": "http://127.0.0.1:49152",
            "PYDEBUG_BRIDGE_TOKEN": "test-only-token",
        }

    async def check_tools(self, client):
        async with client:
            listing = await client.list_tools()
            self.assertEqual(
                {tool.name for tool in listing.tools},
                {
                    "get_bridge_status",
                    "list_debug_sessions",
                    "get_debug_snapshot",
                    "refresh_debug_snapshot",
                    "get_debug_console",
                    "evaluate_debug_expression",
                    "get_bridge_connection_info",
                },
            )
            result = await client.call_tool("get_bridge_connection_info")
            self.assertFalse(result.is_error)
            self.assertEqual(result.structured_content["bridgeUrl"], "http://127.0.0.1:49152")
            self.assertEqual(result.structured_content["source"], "environment")
            self.assertNotIn("test-only-token", str(result))

    async def test_stdio(self):
        exe = os.environ.get("PYDEBUG_TEST_EXE")
        if exe:
            command, args = str(Path(exe).resolve()), []
        else:
            command, args = sys.executable, ["-m", "PyDebugMCP"]
        params = StdioServerParameters(
            command=command,
            args=[*args, "--transport", "stdio"],
            env=self.server_env(),
        )
        await self.check_tools(Client(stdio_client(params), read_timeout_seconds=20))

    async def test_streamable_http_legacy_client_with_custom_path(self):
        if os.environ.get("PYDEBUG_TEST_EXE"):
            self.skipTest("The frozen executable is tested over stdio only")
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
        env = {
            **self.server_env(),
            "PYDEBUG_MCP_HOST": "127.0.0.1",
            "PYDEBUG_MCP_PORT": str(port),
            "PYDEBUG_MCP_PATH": "/env-path",
        }
        process = subprocess.Popen(
            [sys.executable, "-m", "PyDebugMCP", "--path", "test-mcp"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            env=env,
        )
        try:
            for _ in range(200):
                if process.poll() is not None:
                    self.fail(f"MCP HTTP server exited with code {process.returncode}")
                try:
                    _, writer = await asyncio.open_connection("127.0.0.1", port)
                except OSError:
                    await asyncio.sleep(0.05)
                else:
                    writer.close()
                    await writer.wait_closed()
                    break
            else:
                self.fail("MCP HTTP server did not listen on its configured port")
            await self.check_tools(
                Client(f"http://127.0.0.1:{port}/test-mcp", mode="legacy", read_timeout_seconds=20)
            )
        finally:
            if process.poll() is None:
                process.terminate()
            await asyncio.to_thread(process.wait, 10)
