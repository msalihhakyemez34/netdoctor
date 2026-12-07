"""The agent loop: the model plans a step, calls a tool, reads the output, repeats.

Works with any OpenAI-compatible chat API (OpenAI, Google Gemini, Groq, a local
Ollama server, ...). Configure it with the environment variables LLM_BASE_URL,
LLM_API_KEY and LLM_MODEL.
"""
from __future__ import annotations

import json
import os
import time

from .tools import ALL_TOOLS, ToolError


def check_api_key(key: str) -> str:
    """Catch the common copy-paste mistakes before any request is sent."""
    key = (key or "").strip()
    if not key:
        raise SystemExit("LLM_API_KEY is empty. Set it first (see README.md).")
    if any(not ch.isprintable() for ch in key) or len(key) < 20:
        raise SystemExit(
            f"LLM_API_KEY looks wrong: it is {len(key)} characters long"
            + (" and contains invisible characters" if any(not ch.isprintable() for ch in key) else "")
            + ".\nA Gemini key is about 39 characters. In the hidden 'API key' prompt, paste with a RIGHT-CLICK,"
            "\nnot Ctrl+V, then check that many * characters appear before pressing Enter.")
    return key


def make_client():
    from openai import OpenAI  # imported here so the simulator works without the package
    return OpenAI(base_url=os.environ.get("LLM_BASE_URL") or None,
                  api_key=check_api_key(os.environ.get("LLM_API_KEY", "")))


def _call(client, retries=4, **kw):
    for attempt in range(retries):
        try:
            return client.chat.completions.create(**kw)
        except Exception as e:  # rate limits / network hiccups
            status = getattr(e, "status_code", None)
            detail = getattr(e, "body", None) or str(e)
            # 4xx errors other than 429 (rate limit) will not fix themselves: stop and show why
            daily = status == 429 and "per day" in str(detail).lower()  # waiting will not help
            if attempt == retries - 1 or daily or (status and 400 <= status < 500 and status != 429):
                raise RuntimeError(f"API error {status}: {str(detail)[:600]}") from e
            wait = 10 * (attempt + 1)
            print(f"   API error ({status}: {str(detail)[:120]}), retrying in {wait}s...")
            time.sleep(wait)


def run_agent(client, model, system_prompt, complaint, backend,
              max_steps=12, temperature=0.0, on_event=None):
    """Returns {"diagnosis": dict|None, "steps": int, "tool_calls": [...], "error": str|None}."""
    messages = [{"role": "system", "content": system_prompt},
                {"role": "user", "content": complaint}]
    calls, steps = [], 0
    emit = on_event or (lambda *a: None)

    while steps < max_steps:
        steps += 1
        resp = _call(client, model=model, messages=messages, tools=ALL_TOOLS,
                     tool_choice="auto", temperature=temperature)
        msg = resp.choices[0].message
        tool_calls = msg.tool_calls or []

        if not tool_calls:
            emit("text", msg.content)
            messages.append({"role": "assistant", "content": msg.content or ""})
            messages.append({"role": "user", "content":
                             "Please continue by calling a diagnostic tool, or call submit_diagnosis."})
            continue

        # Send the assistant message back exactly as received. Newer Gemini models attach a
        # hidden "thought signature" to tool calls (extra_content) and reject the next request
        # with error 400 if it is missing, so the message must not be rebuilt by hand.
        if hasattr(msg, "model_dump"):
            messages.append(msg.model_dump(exclude_none=True))
        else:
            messages.append({"role": "assistant", "content": msg.content or "",
                             "tool_calls": [{"id": tc.id, "type": "function",
                                             "function": {"name": tc.function.name,
                                                          "arguments": tc.function.arguments}}
                                            for tc in tool_calls]})
        for tc in tool_calls:
            name = tc.function.name
            try:
                args = json.loads(tc.function.arguments or "{}")
            except json.JSONDecodeError:
                args = {}
            if name == "submit_diagnosis":
                emit("diagnosis", args)
                return {"diagnosis": args, "steps": steps, "tool_calls": calls, "error": None}
            try:
                output = backend.run(name, args)
            except ToolError as e:
                output = f"ERROR: {e}"
            calls.append({"name": name, "args": args, "output": output})
            emit("tool", name, args, output)
            messages.append({"role": "tool", "tool_call_id": tc.id, "content": output})

    return {"diagnosis": None, "steps": steps, "tool_calls": calls,
            "error": f"No diagnosis after {max_steps} steps"}
