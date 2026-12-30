"""MCP tools shared by the web app and optional stdio clients."""
import base64
import csv
import json

import asyncio
from mcp_tools import ToolServer, FileInput, SearchInput, RankInput, CheckInput

from sources import SAMPLE, MAX_SIZE, read_source, search_crossref, rank

server = ToolServer()


def encode(obj):
    return json.dumps(obj, ensure_ascii=False)


@server.tool(FileInput)
def collect_file(name: str = "", content_b64: str = "") -> str:
    """Read an inline base64 CSV, TXT or PDF. No arguments loads the synthetic example."""
    if not name and not content_b64:
        return encode(read_source(SAMPLE.name, SAMPLE.read_bytes(), True))
    if len(content_b64) > 4 * ((MAX_SIZE + 2) // 3):
        return encode({"error": "Maximum file size is 2 MiB."})
    try:
        result = read_source(name, base64.b64decode(content_b64, validate=True))
    except UnicodeError:
        return encode({"error": "Save your file in UTF-8 and try again."})
    except (ValueError, csv.Error) as exc:
        return encode({"error": str(exc)[:170]})
    except Exception:
        return encode({"error": "Could not read this file. Check the format or export it as text."})
    return encode(result)


@server.tool(SearchInput)
async def find_papers(query: str) -> str:
    """Retrieve up to five Crossref bibliographic records. Sends only search terms."""
    try:
        return encode(await search_crossref(query[:350]))
    except Exception:
        return encode({"error": "Crossref returned no usable records or is unavailable. Try different terms or a local file."})


@server.tool(RankInput)
def rank_evidence(question: str, records: list[dict]) -> str:
    """Rank the supplied evidence by term overlap with the question."""
    return encode(rank(question, records))


@server.tool(CheckInput)
def check_evidence(selected: list[str], records: list[dict]) -> str:
    """Check IDs, nonempty text, locators and duplicate evidence against source records."""
    indexed = {r["id"]: r for r in records}
    accepted, rejected, seen = [], [], set()
    for key in selected:
        record = indexed.get(key)
        if not record or not record["locator"] or not record["text"] or record["text"] in seen:
            rejected.append(key)
        else:
            accepted.append(record)
            seen.add(record["text"])
    return encode({"accepted": accepted, "rejected": rejected})


if __name__ == "__main__":
    asyncio.run(server.serve_stdio())
