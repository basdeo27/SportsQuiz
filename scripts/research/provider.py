"""Anthropic transport and web-search provenance shared across research formats."""
import json
import os
from urllib.request import Request, urlopen


def search(prompt):
    payload = dict(model="claude-sonnet-4-6", max_tokens=3000,
                   tools=[dict(type="web_search_20250305", name="web_search", max_uses=4)],
                   messages=[dict(role="user", content=prompt)])
    request = Request("https://api.anthropic.com/v1/messages", json.dumps(payload).encode(),
                      headers={"x-api-key": os.environ["ANTHROPIC_API_KEY"],
                               "anthropic-version": "2023-06-01", "Content-Type": "application/json"})
    with urlopen(request, timeout=150) as response:
        blocks = json.load(response)["content"]
    urls = {item["url"] for block in blocks if block["type"] == "web_search_tool_result"
            and isinstance(block["content"], list) for item in block["content"]
            if item.get("type") == "web_search_result"}
    return "".join(b["text"] for b in blocks if b["type"] == "text"), urls
