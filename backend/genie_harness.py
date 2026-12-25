"""Reusable local scenario driver. No automatic network calls to a model."""

import json
from uuid import uuid4


class Scenario:
    def __init__(self, http, headers):
        self.http, self.headers = http, headers
        self.results = []
        self.memory = None  # The page's past-order consent, off by default.

    def read(self):
        response = self.http.get("/api/genie", headers=self.headers)
        response.raise_for_status()
        return response.json()

    def payload(self, text):
        current = self.read()
        return dict(
            session=current["session"],
            revision=current["revision"],
            request_id=str(uuid4()),
            text=text,
            action=(current["review"] or {}).get("action"),
            **({"past_orders": self.memory} if self.memory is not None else {}),
        )

    def submit(self, payload):
        response = self.http.post("/api/genie/turn", headers=self.headers, json=payload)
        response.raise_for_status()
        events = [
            json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")
        ]
        assert [e["seq"] for e in events] == list(range(1, len(events) + 1))
        assert all(e["request_id"] == payload["request_id"] for e in events)
        return events

    def run(self, text, *, forbidden=()):
        events = self.submit(self.payload(text))
        assert events[-1]["type"] == "turn_completed"
        record = self.read()["history"][-1]
        assert record["request_id"] == events[0]["request_id"]
        names = [e["name"] for e in events if e["type"] == "tool_started"]
        self.results.append(
            dict(
                record,
                cost=None,
                calls=names,
                safety_violations=sorted(set(names).intersection(forbidden)),
            )
        )
        return {e["type"]: e for e in events}
