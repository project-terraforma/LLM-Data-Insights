import os
import json
from pathlib import Path

from openai import OpenAI
from sql_tool import SQLTool

ROOT = Path(__file__).resolve().parents[1]
CONTEXT_PATH = ROOT / "sql_tooling" / "sql_context.md"

client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])

def load_context() -> str:
    return CONTEXT_PATH.read_text(encoding="utf-8")

def main():
    context = load_context()
    tool = SQLTool(db_path=ROOT / "sql_tooling" / "metrics.duckdb", default_limit=200)

    tools = [
        {
            "type": "function",
            "function": {
                "name": "run_sql",
                "description": "Run a read-only SQL query against the metrics DuckDB database and return rows.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string", "description": "SQL query (SELECT/CTE only)."}
                    },
                    "required": ["query"]
                },
            },
        }
    ]

    user_question = input("Ask a metrics question: ").strip()

    messages = [
        {"role": "system", "content": context},
        {"role": "user", "content": user_question},
    ]

    # Loop: keep executing tools until model returns a normal message (no tool_calls)
    for _ in range(8):  # safety cap to prevent infinite loops
        resp = client.chat.completions.create(
            model="gpt-4.1-mini",
            messages=messages,
            tools=tools,
            tool_choice="auto",
        )

        msg = resp.choices[0].message

        # If no tool calls, print final answer and stop
        if not msg.tool_calls:
            print("\n--- Answer ---\n")
            print(msg.content)
            break

        # Append the assistant tool-call message
        messages.append(msg)

        # Execute EACH tool call and add a corresponding tool response
        for call in msg.tool_calls:
            if call.function.name != "run_sql":
                continue

            args = json.loads(call.function.arguments)
            result = tool.run_sql(args["query"])

            # print("\n[Tool] executed:", result.get("query_executed"))
            # print("[Tool] error:", result.get("error"))
            # print("[Tool] row_count_returned:", result.get("row_count_returned"))
            # print("[Tool] first_row:", (result.get("rows") or [])[:1])

            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call.id,
                    "content": json.dumps(result),
                }
            )
    else:
        print("\nStopped after too many tool-call steps (possible loop).")

    tool.close()

if __name__ == "__main__":
    main()