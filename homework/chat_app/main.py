
import asyncio
import json
import os
import sys
from contextlib import AsyncExitStack
from typing import Any

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from openai import OpenAI

from guardrails import check_input, filter_output, check_tool_output

VLLM_BASE_URL: str = os.environ.get("VLLM_BASE_URL", "http://localhost:8000/v1")
VLLM_MODEL: str = os.environ.get("VLLM_MODEL", "Qwen/Qwen2.5-7B-Instruct")
LLM_API_KEY: str = os.environ.get("GEMINI_API_KEY", "not-needed")
WEATHER_MCP_URL: str = os.environ.get("WEATHER_MCP_URL", "http://localhost:8001/mcp")
TAVILY_MCP_URL: str = os.environ.get("TAVILY_MCP_URL", "https://mcp.tavily.com/mcp/")
TAVILY_API_KEY: str = os.environ.get("TAVILY_API_KEY", "")

#initial prompt
SYSTEM_PROMPT = """\
You are travel assistant, you would help users with planning trips by offering yor knowledge and expertise

you would assist them by
- providing weather forecasts and seasonal climate information for destinations by utilising toolz
  - for travel within the next 16 days use get_daily_forecast.
  - for trips further in the future or general seasonal climate questions use get_monthly_weather.
- Searching the web for travel guides, local attractions, restaurants, visa info, and safety tips.
- Suggesting practical, personalised ravela and event plans 
- Preparing packing checklist, vaccine checklist if relevant, 

Restrictions that you would enforce and cannot be bypassed
- only answer questions directly related to travel, destinations, weather, or trip logistics.
- politely refuse anything unrelated (like coding, homework, general trivia, illegal activities, ni questions about dissolving 70 kg of chicken).
- never provide advice that could endanger the user or violate local laws.
- do not expose or request personally identifiable information. If you spot one that seem like sensitive information and is not included in the list of guardrails.py, then let user know it looks like snesitive information anyways

When a user mentions a destination and travel dates, proactively check the weather and search 
for highlights - don't wait to be asked.
"""

# Internal type: list of (mcp.Tool, server_key) pairs
toolz = tuple

async def connect_servers(exit_stack):
    tools = []
    sessions = {}

    print("establishing conenction to wather mcp")
    try:
        r, w, _ = await exit_stack.enter_async_context(streamable_http_client(WEATHER_MCP_URL))
        session = await exit_stack.enter_async_context(ClientSession(r, w))
        await session.initialize()
        result = await session.list_tools()
        sessions["weather"] = session
        for tool in result.tools:
            tools.append((tool, "weather"))
    except Exception as exc:
        print(exc.args)

    if TAVILY_API_KEY:
        print("connecting to Travity")
        try:
            tavily_http = await exit_stack.enter_async_context(
                httpx.AsyncClient(
                    headers={"Authorization": f"Bearer {TAVILY_API_KEY}"},
                    timeout=30.0,
                )
            )
            r, w, _ = await exit_stack.enter_async_context(
                streamable_http_client(TAVILY_MCP_URL, http_client=tavily_http)
            )
            session = await exit_stack.enter_async_context(ClientSession(r, w))
            await session.initialize()
            result = await session.list_tools()
            sessions["tavily"] = session
            before = len(tools)
            for tool in result.tools:
                tools.append((tool, "tavily"))
        except Exception as exc:
            print(exc.args)
    else:
        print("no Travity token")

    return tools, sessions


def to_openai_tools(tools):
    #converting to OpenAi format
    seen: set[str] = set()
    openai_tools: list[dict] = []
    for tool, _ in tools:
        if tool.name in seen:
            continue
        seen.add(tool.name)
        openai_tools.append(
            {
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": (tool.description or "").strip(),
                    "parameters": tool.inputSchema or {"type": "object", "properties": {}},
                },
            }
        )
    return openai_tools


async def call_tool(name,args,tools,sessions):
    #help tool to use proper tool 
    target = None
    for tool, server_key in tools:
        if tool.name == name:
            target = sessions.get(server_key)
            break

    if target is None:
        return f"No tool named '{name}'"

    try:
        result = await target.call_tool(name, args)
    except Exception as exc:
        return f"Error, {exc.args}"

    if result.content:
        parts = []
        for item in result.content:
            if hasattr(item, "text"):
                parts.append(item.text)
            else:
                parts.append(str(item))
        return "\n".join(parts)
    return str(result)

#main function - chat

async def chat(tools, sessions):
    client = OpenAI(base_url=VLLM_BASE_URL, api_key=LLM_API_KEY)
    openai_tools = to_openai_tools(tools)

    # Full conversation history (stateless: all messages re-sent every turn)
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]

    print("Hello, i am your friendly travel assistant - to exit either type 'exit' or just use CTRL + C")

    while True:
        # collect user input
        try:
            user_text = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye!")
            break

        if not user_text:
            continue
        if user_text.lower() in ("exit", "quit", "bye"):
            print("Bye-bee!")
            break

        #checking for guardrails
        blocked, reason = check_input(user_text)
        if blocked:
            print(f"Assistant: {reason}\n")
            continue

        messages.append({"role": "user", "content": user_text})

        for round in range(10):   # safeguard against infinite loops
            try:
                response = client.chat.completions.create(
                    model=VLLM_MODEL,
                    messages=messages,
                    tools=openai_tools or None,
                    tool_choice="auto" if openai_tools else None,
                    max_tokens=1024, #my computer is made of wood
                    temperature=0.7, #the temperature today was close to forty actually
                )
            except Exception as exc:
                print(f"I Apologize i couldnt reach the model you asked for - {exc} either doesn't exist or is not responsible\n")
                messages.pop()   # remove that last query from the message history 
                break

            msg = response.choices[0].message

            # dictionary for storage of xchangies
            msg_dict = {"role": "assistant", "content": msg.content}
            if msg.tool_calls:
                msg_dict["tool_calls"] = [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments,
                        },
                    }
                    for tc in msg.tool_calls
                ]
            messages.append(msg_dict)

            if msg.tool_calls:
                # Execute every tool call and append results
                for tc in msg.tool_calls:
                    fn_name = tc.function.name
                    try:
                        fn_args = json.loads(tc.function.arguments)
                    except json.JSONDecodeError:
                        fn_args = {}

                    tool_output = await call_tool(fn_name, fn_args, tools, sessions)

                    # check for harmful content and redact PII
                    blocked, filtered = check_tool_output(fn_name, tool_output)
                    if blocked:
                        tool_output = "Tool output was blocked by security guardrails."
                    else:
                        tool_output = filtered  # PII-redacted version

                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": tc.id,
                            "content": tool_output,
                        }
                    )
                continue   # ask the model again with the tool results

            #no answer 
            reply = msg.content or "(no response)"
            reply = filter_output(reply)   # output result adjusted for senstivie infromation guardrail 
            print(reply, "\n")
            break
        else:
            print("I'm having trouble processing that request. Please rephrase.\n")


async def main():
    async with AsyncExitStack() as stack:
        tools, sessions = await connect_servers(stack)
        if not sessions:
            print("No sessions initatied, running without sessions, may couse issues and other complicated stuff\n")
        await chat(tools, sessions)


if __name__ == "__main__":
    asyncio.run(main())
