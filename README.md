---
title: LIMBIRD Research
emoji: 🔎
colorFrom: green
colorTo: blue
sdk: docker
app_port: 7860
pinned: false
---

# LIMBIRD Research 1.1

A small, four-agent research assistant for evidence review. Run it locally with Python, FastAPI and a compact tools-only MCP implementation. Optional Ollama mode uses the same local model in four separate calls. No API key, external database or JavaScript build step is needed.

## Upgrade from V1 on Windows

Leave your original project, virtual environment and Smart App Control settings unchanged. Save the new ZIP under its original name in Downloads. From the PowerShell prompt inside your original project, run the following command.

```powershell
.\.venv\Scripts\python.exe "$HOME\Downloads\LIMBIRD_Research_V1_1.zip"
```

Python reads this source ZIP directly using its included __main__.py. If you save the ZIP somewhere else, substitute its actual path. The launcher runs 16 offline checks and opens the local web app if they pass. Append `--test` to run just the checks. You can also extract the ZIP into a new folder to read or edit the source. Running the original V1 scripts still uses V1 dependencies.

**Windows compatibility.** The new app does not use rpds-py, jsonschema or the full MCP SDK. It implements the MCP 2025-11-25 tools subset, including initialization, ping, tool discovery and tool calls. The four agent roles use a per-run in-memory session. External MCP clients can start the ZIP with `--stdio`. Full SDK features outside this tools subset are not included. For SDK compatibility testing an official client runs in a separate environment.

The checks simulate Ollama and Crossref replies. They exercise the local MCP logic, API, sample calculations and bundled assets without contacting live services.

For the Bengali setup guide see [START_HERE_BN.md](START_HERE_BN.md).

## Start on Windows

Install Python 3.12 and extract the entire archive. Double-click **start_windows.bat**. Keep the terminal open and use [the workspace](http://127.0.0.1:7860). Press Ctrl+C to stop. The first install needs an internet connection. For a manual Windows setup in PowerShell, use the following commands in the extracted project directory.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

For macOS or Linux, use Python 3.12 with these commands.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```

Choose **Sample data → Quick → Run research**. The example contains six fictional matched observations. Expect mean equal-weight beta of 1.05, mean optimized beta of 0.91 and a paired difference of −0.14. This does not establish anything about a real market.

## AI mode

Install [Ollama](https://ollama.com/download) and open the Ollama app. Run this once in a terminal.

```powershell
ollama pull llama3.2:1b
```

Choose **AI · Local Ollama** in the research app and run the sample again. A CPU run may take several minutes. A failed model request shows an error. If no evidence passes evaluation, the report is withheld. To use an installed alternative, set the environment variable before launching, for example in PowerShell.

```powershell
$env:OLLAMA_MODEL="llama3.2:latest"
.\.venv\Scripts\python.exe app.py
```

Model weights are separate. Use a local model that supports [structured outputs](https://docs.ollama.com/capabilities/structured-outputs). The server uses the loopback Ollama API on port 11434. Do not expose this port to the internet.

## Workflow

| Role | Responsibility | AI mode |
| --- | --- | --- |
| Collector | Reads one file or requests up to five DOI records from Crossref | Extracts search terms |
| Researcher | Ranks up to eight records by term overlap and inverse document frequency | Selects evidence IDs and proposes an interpretation |
| Evaluator | Checks IDs against the source, checks locators and removes exact duplicates | Critiques the draft and can exclude selected records |
| Report writer | Renders a draft, supporting evidence and limitations | Synthesizes accepted records in a separate call |

Quick mode is deterministic. Only AI mode uses a language model. All four roles share one model, so review is not independent replication. Numbers in CSV evidence come directly from Python. The optional narrative has a basic number and link check. It can still misinterpret signs, comparisons or concepts. Always inspect the accepted records. A file hash identifies the bytes and does not certify their accuracy.

## Data and limits

- One source per run, with a 2 MiB upload cap. Use trusted files. Files are parsed for the current request, with no project database. Download outputs before refreshing. Protect downloaded JSON, which can contain excerpts and preliminary model text.
- Comma-separated UTF-8 CSV with a header, up to 40 columns and 50,000 rows. Use decimal points and consistent units. Empty cells, NA, N/A, NaN and null are treated as missing. Mixed numeric and text columns get no mean. Numeric IDs and years may be treated as numbers. A paired comparison is shown when exactly two numeric columns have complete data. Only interpret it for comparable units.
- UTF-8 TXT or a searchable PDF up to 60 pages and 400 passages. No OCR. Check page numbers and excerpts against the original document. A high rank indicates possible relevance.
- Crossref sends the question in Quick mode or the generated keywords in AI mode to [Crossref](https://www.crossref.org/documentation/retrieve-metadata/rest-api/). Use public terms. Results are discovery leads, sometimes with abstract excerpts. No full-text review, peer-review verification or market data feed is implied.
- Export Markdown, a JSON audit or use **Print / PDF**. The audit records the question, mode, search focus, candidate IDs, accepted evidence, rejections and original file hash when applicable. Retain the input separately.
- This tool does not estimate beta from prices, reconcile corporate actions or establish causal effects. It does not publish or submit findings automatically.

## MCP and tests

The app starts a real in-process MCP session per request. No separate process is required. To attach a stdio MCP client, set its command to the absolute path of the virtual environment's Python and its sole argument to the absolute path of research_mcp.py. Do not launch this manually for the web app.

The four tools are collect_file, find_papers, rank_evidence and check_evidence. Calling collect_file without arguments returns the sample. A file is supplied as an inline base64 string with a display name. There is no arbitrary filesystem or URL tool.

Run the offline test suite with the virtual environment's Python.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

On Linux or macOS use `.venv/bin/python -m unittest discover -s tests -v`. The tests simulate Crossref and model replies to exercise failure cases. Use the sample with Ollama and run a Crossref search to check live dependencies separately.

## Publish the project

1. Extract a fresh copy, review it and create a [GitHub repository](https://github.com/new). Use **Add file → Upload files** and upload the contents with the directory structure intact. Start private. Never upload a working virtual environment, credentials, downloads or private data.
2. For a hosted demonstration, create a [Docker Space](https://huggingface.co/new-space) and upload the same clean contents. Keep README.md and Dockerfile at the root. Keep the supplied YAML header. The container listens on port 7860.
3. After the build, verify the sample and the Crossref search before making the Space public. The Docker image sets PUBLIC_DEMO=1, so file upload and local-model requests are disabled on the server. Full AI mode runs on the user's own computer. A hosted Space cannot access the visitor's local Ollama.
4. To preview the hosted configuration locally with Docker, use the following commands.

```bash
docker build -t limbird-research .
docker run --rm -p 127.0.0.1:7860:7860 limbird-research
```

Keep local mode on loopback. This starter has no authentication, tenant isolation or production rate limiter. Add access control and quotas before any wider service deployment. Check rights for any text, dataset or model you redistribute.

[GitHub upload guide](https://docs.github.com/en/repositories/working-with-files/managing-files/adding-a-file-to-a-repository) · [Docker Spaces](https://huggingface.co/docs/hub/spaces-sdks-docker) · [MCP tools](https://modelcontextprotocol.io/specification/2025-11-25/server/tools)
