import json
import re
from pathlib import Path
from datetime import datetime

from .agent_test import ask_with_tools

ROOT = Path(__file__).resolve().parents[1]

QUESTIONS_PATH = ROOT / "test" / "questions.txt"
CONTEXT_PATH = ROOT / "sql_context.md"
DB_PATH = ROOT / "metrics.duckdb"

OUT_DIR = ROOT / "eval" / "runs"

NUMBER_RE = re.compile(r"\d[\d,]*(?:\.\d+)?%?") # simple number finder

# Helper functions
def normalize_num_token(tok: str):
    tok = tok.strip()
    is_pct = tok.endswith("%")
    if is_pct:
        tok = tok[:-1]
    tok = tok.replace(",", "")
    try:
        val = float(tok)
    except:
        return None
    return (val, is_pct)

def extract_nums(text: str):
    out = []
    for t in NUMBER_RE.findall(text or ""):
        n = normalize_num_token(t)
        if n is not None:
            out.append(n)
    return out

def load_questions(path: Path):
    lines = path.read_text(encoding="utf-8").splitlines()
    qs = []
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        qs.append(line)
    return qs

def extract_numbers(text: str):
    if not text:
        return []
    return NUMBER_RE.findall(text)

def tool_numbers(tool_calls):
    nums = set()
    for tc in tool_calls:
        # include numbers that appear in returned rows/values by stringifying a snippet
        s = json.dumps(tc.get("rows", []))
        for n in NUMBER_RE.findall(s):
            nums.add(n)
    return nums

def approx_in_tool(ans_val, tool_vals, tol_abs=1e-6, tol_rel=1e-3):
    # tol_rel=0.1% default
    for v, is_pct in tool_vals:
        if abs(v - ans_val) <= max(tol_abs, tol_rel * max(1.0, abs(v))):
            return True
    return False

def grounded_check(answer: str, tool_calls):
    """
    Basic grounding heuristic:
    - if the answer contains numbers, they should appear somewhere in tool output snippet
    (This is conservative and may flag some true positives as ungrounded due to formatting.)
    """
    ans_nums = extract_nums(answer)
    
    # Ignore list indices like 1,2,3 and tiny numbers unless %:
    filtered = []
    for v, is_pct in ans_nums:
        if not is_pct and v in range(0, 21):   # ignore 0..20 integers (bullets, limits)
            continue
        filtered.append((v, is_pct))
    ans_nums = filtered

    if not ans_nums:
        return True, []

    tool_nums = []
    import json
    for tc in tool_calls:
        s = json.dumps(tc.get("rows", []))
        tool_nums.extend(extract_nums(s))

    missing = []
    for v, is_pct in ans_nums:
        if not approx_in_tool(v, tool_nums, tol_rel=0.01 if is_pct else 1e-3):
            # allow looser tolerance for percents
            missing.append(v if not is_pct else f"{v}%")
    return len(missing) == 0, missing


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    run_id = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_path = OUT_DIR / f"eval_{run_id}.jsonl"

    questions = load_questions(QUESTIONS_PATH)

    results = []
    grounded_count = 0
    numeric_questions = 0

    for i, q in enumerate(questions, 1):
        r = ask_with_tools(
            question=q,
            context_path=CONTEXT_PATH,
            db_path=DB_PATH,
            model="gpt-4.1-mini",
        )

        ans = r.get("answer") or ""
        tool_calls = r.get("tool_calls", [])

        is_grounded, missing_nums = grounded_check(ans, tool_calls)

        has_numbers = len(extract_numbers(ans)) > 0
        if has_numbers:
            numeric_questions += 1
        if is_grounded:
            grounded_count += 1

        record = {
            "i": i,
            "question": q,
            "answer": r.get("answer"),
            "error": r.get("error"),
            "tool_calls": tool_calls,
            "grounded": is_grounded,
            "missing_numbers": missing_nums,
        }
        results.append(record)

        with out_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record) + "\n")

        print(f"[{i}/{len(questions)}] grounded={is_grounded} tool_calls={len(tool_calls)}")

    summary = {
        "run_id": run_id,
        "n_questions": len(questions),
        "grounded_rate": grounded_count / max(len(questions), 1),
        "numeric_questions": numeric_questions,
        "output": str(out_path),
    }

    summary_path = OUT_DIR / f"summary_{run_id}.json"
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    print("\nSummary:")
    print(json.dumps(summary, indent=2))

if __name__ == "__main__":
    main()