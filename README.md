# agente-operaciones-mcp

An email-triage agent for a (fictional) bike-parts distributor. Claude does the reasoning, an **MCP server** owns the business data, every call is **metered for cost**, and an **eval** says whether a change made it better or worse.

The agent reads a customer email, looks up whatever it needs (order status, stock, company policy), and files one triage record: category, priority, summary, a reply draft and whether a person must handle it. **It never sends anything.** A person reviews the draft.

```mermaid
flowchart LR
    B[bandeja/*.json<br>incoming emails] --> A[agente.py<br>Claude tool runner]
    A <-- MCP over stdio --> S[servidor_mcp.py]
    S --> P[(orders and stock<br>SQLite)]
    S --> R[policies<br>BM25 retrieval]
    S --> T[(triage records<br>with reply drafts)]
    A --> C[(cost per call)]
    E[evals/evaluar.py] --> A
```

## Why it is built this way

- **MCP instead of hard-wired tools.** The same server plugs into this agent, Claude Code or Claude Desktop. The data layer does not care which model or client calls it.
- **Read-only plus one write.** The only write is the triage record. Refunds, credit notes and angry customers are escalated by design, not by hope.
- **The email cannot pick whose data it sees.** The tools that identify someone are bound in code to the email being processed (`agente.herramientas_del_correo`): the order lookup uses the real sender and the triage is filed against the real email id, at most once. The model only passes the reference and the triage content. Someone else's order answers exactly like a missing one, so a prompt injected in an email cannot fish for other customers' data. Tested end to end. The MCP server itself is a staff tool that trusts its client with those ids.
- **Facts come from tools.** The system prompt forbids stating anything about an order, stock or policy that a tool did not return.
- **Cost is a number, not a feeling.** `operaciones/coste.py` records tokens and USD for every model response, per email, so the expensive step is visible before the bill is.
- **Prompt caching on.** The system prompt and tool definitions repeat on every turn; caching them makes the repeated part bill at 5 %.
- **BM25, not a vector DB.** For a few dozen policy passages, keyword ranking is exact, free and explainable. `rag.buscar()` is the seam where a vector store would go.
- **Eval before opinions.** `evals/evaluar.py` scores category, escalation and tool use against labelled emails, and prints cost per email, so model or prompt changes are compared on numbers.

## Run it

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt   # Windows: .venv\Scripts\pip
pytest                         # 17 tests, no API key needed
ant auth login                 # or set ANTHROPIC_API_KEY
python agente.py               # triage the 6 emails in bandeja/
python informe.py              # see the drafts and cost per email
python evals/evaluar.py        # score the agent (uses a throwaway DB)
```

Model and effort are environment variables: `MODELO` (default `claude-opus-5-5`) and `ESFUERZO` (default `medium`). Prices live in `operaciones/coste.py`.

Use the MCP server from Claude Code:

```bash
claude mcp add operaciones -- python /path/to/servidor_mcp.py
```

## Layout

| Path | What |
|---|---|
| `servidor_mcp.py` | MCP server: `buscar_pedido`, `consultar_stock`, `buscar_politica`, `registrar_triaje` |
| `agente.py` | Agent loop with the Anthropic SDK tool runner over the MCP tools |
| `operaciones/` | Data (SQLite, seeded with invented data), BM25 retrieval, tools, cost metering |
| `docs/politicas/` | Company policies the agent retrieves from |
| `bandeja/` | Sample incoming emails |
| `evals/` | Expected labels and the scoring script |
| `tests/` | Unit tests for tools, retrieval, metering, MCP server and scorer, plus an end-to-end test: real tool runner and MCP subprocess against a scripted API; run in CI |

All company data, names and emails are invented.
