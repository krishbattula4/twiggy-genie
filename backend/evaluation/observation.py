"""Observe executed MCP calls and Genie SSE tool events, without keeping payloads."""

import json
from threading import Lock


class ToolObservation:
    def __init__(self):
        self.lock = Lock()
        self.calls = []
        self.durations = []

    def reset(self):
        with self.lock:
            self.calls.clear()
            self.durations.clear()

    def response(self, response):
        path = response.request.url.path
        if path not in {"/mcp", "/api/genie/turn"}:
            return
        response.read()
        names, durations = [], []
        if path == "/mcp":
            request = json.loads(response.request.content)
            if request.get("method") == "tools/call":
                names.append(request["params"]["name"])
                # Direct MCP duration is not included in Genie tool timing sums.
        else:
            for line in response.text.splitlines():
                if not line.startswith("data: "):
                    continue
                event = json.loads(line[6:])
                if event.get("type") == "tool_started":
                    names.append(event["name"])
                if event.get("type") in {"tool_finished", "tool_failed"}:
                    durations.append(event["ms"])
        with self.lock:
            self.calls.extend(names)
            self.durations.extend(durations)

    def apply(self, result):
        with self.lock:
            result.tool_calls = list(self.calls)
            result.tool_call_count = len(self.calls)
            result.tool_latency_ms_sum = sum(self.durations)
            result.tool_latency_ms_max = max(self.durations, default=0)
