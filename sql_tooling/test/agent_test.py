import os, json
from pathlib import Path
from openai import OpenAI
from ..sql_tool import SQLTool

ROOT = Path(__file__).resolve().parents[1]

client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])

def load_context(context_path: Path) -> str:
    return context_path.read_text(encoding="utf-8")

def ask_with_tools(
    question: str,
    context_path: Path,
    db_path: Path,
    model: str = "gpt-4.1-mini",
    max_steps: int = 8,
    default_limit: int = 200,
):
    context = load_context(context_path)
    tool = SQLTool(db_path=db_path, default_limit=default_limit)

    tools = [
        {
            "type": "function",
            "function": {
                "name": "run_sql",
                "description": "Run a read-only SQL query against the metrics DuckDB database and return rows.",
                "parameters": {
                    "type": "object",
                    "properties": {"query": {"type": "string"}},
                    "required": ["query"],
                },
            },
        }
    ]

    messages = [
        {"role": "system", "content": context},
        {"role": "user", "content": question},
    ]

    tool_calls_log = []

    for _ in range(max_steps):
        resp = client.chat.completions.create(
            model=model,
            messages=messages,
            tools=tools,
            tool_choice="auto",
        )
        msg = resp.choices[0].message

        if not msg.tool_calls:
            tool.close()
            return {
                "question": question,
                "answer": msg.content,
                "tool_calls": tool_calls_log,
            }

        messages.append(msg)

        for call in msg.tool_calls:
            if call.function.name != "run_sql":
                continue
            args = json.loads(call.function.arguments)
            result = tool.run_sql(args["query"])

            tool_calls_log.append({
                "query": result["query_executed"],
                "error": result.get("error"),
                "columns": result["columns"],
                "rows": result["rows"][:50],  # store a snippet
                "row_count_returned": result["row_count_returned"],
            })

            messages.append({
                "role": "tool",
                "tool_call_id": call.id,
                "content": json.dumps(result),
            })

    tool.close()
    return {
        "question": question,
        "answer": None,
        "tool_calls": tool_calls_log,
        "error": f"Stopped after {max_steps} tool steps (possible loop).",
    }
