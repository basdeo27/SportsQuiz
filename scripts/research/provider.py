"""Anthropic transport and web-search provenance shared across research formats."""
from dataclasses import dataclass
import json
import os
import sys
from urllib.request import Request, urlopen

from .config import ANTHROPIC_MODEL


@dataclass
class SearchResponse:
    text: str
    urls: set
    diagnostics: dict

    def __iter__(self):
        yield self.text
        yield self.urls


def search(prompt):
    # Bound the initial context and the number of search-result contexts billed per call.
    if len(prompt.encode()) > 4096:
        raise ValueError("Research prompt too long")
    payload = dict(model=ANTHROPIC_MODEL, max_tokens=3000,
                   tools=[dict(type="web_search_20250305", name="web_search", max_uses=1)],
                   messages=[dict(role="user", content=prompt)])
    request = Request("https://api.anthropic.com/v1/messages", json.dumps(payload).encode(),
                      headers={"x-api-key": os.environ["ANTHROPIC_API_KEY"],
                               "anthropic-version": "2023-06-01", "Content-Type": "application/json"})
    print(json.dumps({"budget": "reserve", "model": ANTHROPIC_MODEL}), flush=True)
    if sys.stdin.readline() != "approved\n":
        raise RuntimeError("Missing daily budget approval")
    with urlopen(request, timeout=150) as response:
        result = json.load(response)
    print(json.dumps({"budget": "usage", "usage": result["usage"]}), flush=True)
    blocks = result["content"]
    urls = {item["url"] for block in blocks if block["type"] == "web_search_tool_result"
            and isinstance(block["content"], list) for item in block["content"]
            if item.get("type") == "web_search_result"}
    usage = result["usage"]
    diagnostics = {k: usage[k] for k in ("input_tokens", "output_tokens", "cache_creation_input_tokens",
                                      "cache_read_input_tokens") if isinstance(usage.get(k), int)}
    diagnostics["model"] = ANTHROPIC_MODEL
    diagnostics["searches"] = (usage.get("server_tool_use") or {}).get("web_search_requests")
    diagnostics["stop_reason"] = result.get("stop_reason")
    diagnostics["search_errors"] = [b["content"].get("error_code") for b in blocks
                                    if b["type"] == "web_search_tool_result" and isinstance(b["content"], dict)]
    return SearchResponse("".join(b["text"] for b in blocks if b["type"] == "text"), urls, diagnostics)
