"""One function, call_model(system, messages, tools), that talks to either provider.
   Gemini (free tier):   export GEMINI_API_KEY=...   export AGENT_MODEL=<model name from AI Studio>
   Anthropic-compatible: export ANTHROPIC_API_KEY=...  (optional ANTHROPIC_BASE_URL)  export AGENT_MODEL=...
If GEMINI_API_KEY is set, Gemini is used. The agent keeps its messages in the Anthropic format; this file translates
them to the OpenAI-style chat format that Gemini accepts, and translates the answer back. It uses only the standard library."""
import os, json, time, urllib.request, urllib.error, zlib
from types import SimpleNamespace as NS

CALLS = 0          # how many model calls this process has made (evaluate.py prints it: count your quota)
GEMINI_URL = os.environ.get("GEMINI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai/") + "chat/completions"

def _field(b, k, default=None):
    return b.get(k, default) if isinstance(b, dict) else getattr(b, k, default)

def to_openai(system, messages, tools):
    """Anthropic-style messages and tools -> OpenAI-style chat messages and tools."""
    out = [{"role": "system", "content": system}]
    for m in messages:
        c = m["content"]
        if isinstance(c, str):
            out.append({"role": m["role"], "content": c}); continue
        if m["role"] == "assistant":
            text = "".join(_field(b, "text", "") for b in c if _field(b, "type") == "text")
            calls = []
            for b in c:
                if _field(b, "type") == "tool_use":
                    tc = {"id": _field(b, "id"), "type": "function",
                          "function": {"name": _field(b, "name"), "arguments": json.dumps(_field(b, "input", {}))}}
                    if _field(b, "extra_content"): tc["extra_content"] = _field(b, "extra_content")    # Gemini may need this echoed back
                    calls.append(tc)
            msg = {"role": "assistant", "content": text or None}
            if calls: msg["tool_calls"] = calls
            out.append(msg)
        else:
            for b in c:
                if _field(b, "type") == "tool_result":
                    out.append({"role": "tool", "tool_call_id": _field(b, "tool_use_id"), "content": str(_field(b, "content", ""))})
                elif _field(b, "type") == "text":
                    out.append({"role": "user", "content": _field(b, "text", "")})
    tl = [{"type": "function", "function": {"name": t["name"], "description": t["description"], "parameters": t["input_schema"]}}
          for t in (tools or [])]
    return out, tl

def from_openai(resp):
    """OpenAI-style response -> blocks with .type/.text/.id/.name/.input, and usage with input_tokens/output_tokens."""
    msg = resp["choices"][0]["message"]; blocks = []
    if msg.get("content"): blocks.append(NS(type="text", text=msg["content"]))
    for i, tc in enumerate(msg.get("tool_calls") or []):
        args = tc["function"].get("arguments") or "{}"
        blocks.append(NS(type="tool_use", id=tc.get("id") or "call_%d_%d" % (zlib.crc32(args.encode()) % 10**6, i),
                         name=tc["function"]["name"], input=json.loads(args) if isinstance(args, str) else args,
                         extra_content=tc.get("extra_content")))
    u = resp.get("usage") or {}
    return NS(content=blocks, usage=NS(input_tokens=u.get("prompt_tokens", 0), output_tokens=u.get("completion_tokens", 0)))

def _post(url, key, body, tries=4):
    """POST with a short retry for rate limits (HTTP 429) and server errors: the free tier will say 429 sometimes."""
    for k in range(tries):
        req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json", "Authorization": "Bearer " + key})
        try:
            return json.load(urllib.request.urlopen(req, timeout=120))
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503) and k < tries - 1:
                time.sleep(min(30, 2 ** (k + 2) + (int(e.headers.get("Retry-After", 0) or 0)))); continue
            raise RuntimeError(f"model call failed: HTTP {e.code} {e.read()[:200]!r}")

def call_model(system, messages, tools=None):
    """One model call. tools=None means the agent's own tools (imported lazily); tools=[] means no tools."""
    if tools is None:
        import agent; tools = agent.TOOLS
    global CALLS; CALLS += 1
    model = os.environ.get("AGENT_MODEL", "gemini-3.8-flash")
    if os.environ.get("GEMINI_API_KEY"):
        msgs, tl = to_openai(system, messages, tools)
        body = {"model": model, "messages": msgs, "max_tokens": 2000}
        if tl: body["tools"] = tl; body["tool_choice"] = "auto"
        return from_openai(_post(GEMINI_URL, os.environ["GEMINI_API_KEY"], body))
    import anthropic
    kw = {"tools": tools} if tools else {}
    return anthropic.Anthropic().messages.create(model=model, max_tokens=2000, system=system, messages=messages, **kw)
