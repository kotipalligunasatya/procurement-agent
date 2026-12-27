\# Procurement Exception-Resolution Agent



Finds why a purchase requisition is stuck, suggests a fix and waits for human approval.



Oracle Fusion is \*\*simulated\*\* by a mock FastAPI service with sample data.



\## How it works



fetch requisition → run checks → suggest actions → LLM explanation → human approval → report



Python rules detect the problems. The LLM only words the explanation.

The graph calls the diagnosis through an MCP server. Paused approvals are saved in PostgreSQL. API calls to the mock Oracle are retried on temporary failures.



\## Checks

\- Inactive supplier

\- Insufficient department budget

\- Approver on leave (pending requisitions only)

\- Missing charge account



\## Tech stack

Python, LangGraph, LangChain, Ollama (llama3.2:3b), MCP, FastAPI, PostgreSQL, pytest



\## Run locally



```

python -m venv .venv

.\\.venv\\Scripts\\Activate.ps1

pip install -r requirements.txt

ollama pull llama3.2:3b

```



Terminal 1: `uvicorn app.mock\_oracle.server:app`



Terminal 2: `uvicorn app.api.main:app --port 8001`



Open http://127.0.0.1:8001/docs and try `PR-1001` to `PR-1005`.

Create a PostgreSQL database named `procurement`, then add `DATABASE_URL` to a `.env` file.
Without it, paused approvals are kept in memory.



\## Tests



```

python -m pytest

```

## Supplier replacement
For an inactive supplier, the agent lists active suppliers that sell the item,
use the same currency and serve the site. The user picks one. The mock Oracle
re-validates the choice, sends the requisition back for approval and writes an
audit entry. The graph then re-runs the checks.

## Approver forwarding
If an approver has left or is on leave for more than 3 days, the agent suggests
the delegate or a manager whose approval limit covers the amount. After human
confirmation the request is reassigned and stays pending.

## Multiple problems
The graph re-runs the checks after each change and asks for approval again
until no problems remain, or until you reject or no automatic fix exists.


\## Current limitations

\- Approval is recorded in the report; no data is changed

\- Paused approvals are lost when the server restarts

\- No user authentication

\- Only supplier replacement and approver forwarding change data, and only in the mock.

\- Keep "No user authentication". The audit log records a generic "web user".

