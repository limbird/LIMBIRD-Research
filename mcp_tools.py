"""Small tools-only MCP implementation. Supports stdio and per-run memory transport."""
import asyncio
import inspect
import json
import sys
from contextlib import asynccontextmanager

from pydantic import BaseModel, ConfigDict, Field, ValidationError

PROTOCOL = "2025-11-25"
SUITE = {"name": "limbird-research", "version": "1.1.0"}


class Arguments(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class FileInput(Arguments):
    name: str = Field(default="", max_length=512)
    content_b64: str = Field(default="", max_length=2796204)


class SearchInput(Arguments):
    query: str = Field(min_length=1, max_length=350)


class Record(BaseModel):
    id: str
    text: str
    locator: str


class RankInput(Arguments):
    question: str = Field(max_length=720)
    records: list[Record] = Field(max_length=400)


class CheckInput(Arguments):
    selected: list[str] = Field(max_length=400)
    records: list[Record] = Field(max_length=400)


class ToolServer:
    def __init__(self):
        self.tools = {}

    def tool(self, model):
        def register(function):
            self.tools[function.__name__] = (model, function)
            return function
        return register

    async def serve_stdio(self):
        peer = Connection(self)
        while True:
            line = await asyncio.to_thread(sys.stdin.buffer.readline)
            if not line:
                return
            try:
                request = json.loads(line.decode("utf-8"))
            except (ValueError, RecursionError):
                reply = failure(None, -32700, "Parse error")
            else:
                reply = await peer.dispatch(request)
            if reply is not None:
                sys.stdout.buffer.write((json.dumps(reply, ensure_ascii=False) + "\n").encode("utf-8"))
                sys.stdout.buffer.flush()


def failure(key, code, message):
    return {"jsonrpc": "2.0", "id": key, "error": {"code": code, "message": message}}


class Connection:
    """One independent handshake and request stream per client."""
    def __init__(self, server):
        self.server = server
        self.state = "new"

    async def dispatch(self, request):
        if (not isinstance(request, dict) or request.get("jsonrpc") != "2.0"
                or not isinstance(request.get("method"), str)):
            return failure(None, -32600, "Invalid request")
        method = request["method"]
        params = request.get("params", {})
        if "id" not in request:
            if method == "notifications/initialized" and self.state == "starting":
                self.state = "ready"
            return None
        key = request["id"]
        if type(key) not in (str, int):
            return failure(None, -32600, "Invalid request id")
        if not isinstance(params, dict):
            return failure(key, -32602, "Invalid parameters")
        if method == "ping":
            result = {}
        elif method == "initialize" and self.state == "new":
            if not isinstance(params.get("protocolVersion"), str):
                return failure(key, -32602, "Missing protocolVersion")
            self.state = "starting"
            result = {"protocolVersion": PROTOCOL, "serverInfo": SUITE,
                      "capabilities": {"tools": {"listChanged": False}}}
        elif self.state != "ready":
            return failure(key, -32002, "Initialize the MCP session first")
        elif method == "tools/list":
            result = {"tools": [{"name": name, "description": fn.__doc__ or name,
                                 "inputSchema": model.model_json_schema()}
                                for name, (model, fn) in self.server.tools.items()]}
        elif method == "tools/call":
            name = params.get("name")
            if not isinstance(name, str) or name not in self.server.tools:
                return failure(key, -32602, "Unknown tool")
            model, fn = self.server.tools[name]
            try:
                args = model.model_validate(params.get("arguments", {})).model_dump()
            except ValidationError:
                return failure(key, -32602, "Invalid tool arguments")
            try:
                if inspect.iscoroutinefunction(fn):
                    text = await fn(**args)
                else:
                    text = await asyncio.to_thread(fn, **args)
                failed = "error" in json.loads(text)
            except Exception:
                text, failed = '{"error":"Tool execution failed."}', True
            result = {"content": [{"type": "text", "text": text}], "isError": failed}
        else:
            return failure(key, -32601, "Method not found")
        return {"jsonrpc": "2.0", "id": key, "result": result}


class LocalClient:
    def __init__(self, peer):
        self.peer = peer
        self.sequence = 0

    async def request(self, method, **params):
        self.sequence += 1
        reply = await self.peer.dispatch({"jsonrpc": "2.0", "id": self.sequence,
                                          "method": method, "params": params})
        if "error" in reply:
            raise ValueError(reply["error"]["message"])
        return reply["result"]

    async def list_tools(self):
        return (await self.request("tools/list"))["tools"]

    async def call_tool(self, name, arguments):
        return await self.request("tools/call", name=name, arguments=arguments)


@asynccontextmanager
async def session_for(server):
    peer = Connection(server)
    client = LocalClient(peer)
    handshake = await client.request("initialize", protocolVersion=PROTOCOL,
                                     clientInfo=SUITE, capabilities={})
    if handshake["protocolVersion"] != PROTOCOL or "tools" not in handshake["capabilities"]:
        raise RuntimeError("MCP handshake failed")
    await peer.dispatch({"jsonrpc": "2.0", "method": "notifications/initialized"})
    yield client
