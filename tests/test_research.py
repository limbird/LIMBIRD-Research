import asyncio
import json
import unittest
from unittest.mock import patch
import httpx
import sys
from mcp_tools import Connection
from mcp_tools import session_for

import agents
import app
import sources
from research_mcp import server


class AppClient:
    """Make local ASGI calls using HTTPX, without the deprecated TestClient adapter."""
    def __init__(self):
        self.headers = {}

    def post(self, url, **kwargs):
        async def request():
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app.app),
                                         base_url="http://test", headers=self.headers) as client:
                return await client.post(url, **kwargs)
        return asyncio.run(request())


class Checks(unittest.TestCase):
    def setUp(self):
        self.client = AppClient()
        self.client.headers["x-limbird"] = "research"

    def submit(self, name="", data=b"", ai=False, question="How does Optimized_beta compare with Equal_weight_beta?"):
        res = self.client.post("/run", data={"question": question, "mode": "file" if name else "demo",
                               "engine": "ai" if ai else "quick"}, files={"file": (name, data)} if name else None)
        return [json.loads(line) for line in res.text.splitlines()]

    def test_demo_pipeline(self):
        stream = self.submit()
        self.assertEqual([x["step"] for x in stream[:-1]], [1, 2, 3, 4])
        r = stream[-1]["result"]
        self.assertIn("-0.14", r["summary"])
        self.assertIn("mean 1.05", r["markdown"])
        self.assertIn("mean 0.91", r["markdown"])
        self.assertIn("Fictional", r["markdown"])
        self.assertEqual(len(r["source"]["sha256"]), 64)

    def test_bad_file(self):
        for name, raw in [("empty.csv", b""), ("wrong.csv", b"a,a\n1,2"),
                          ("fake.pdf", b"not pdf"), ("bad.txt", b"\xff"), ("uneven.csv", b"x,y\n1,2,3")]:
            self.assertIn("error", self.submit(name, raw)[-1])

    def test_mixed(self):
        x = self.submit("mixed.csv", b"period,x,y\na,2,4\na,2,4\nb,NA,oops")[-1]["result"]
        self.assertIn("1 exact duplicate", x["markdown"])
        self.assertIn("1 missing cells", x["markdown"])
        self.assertIn("Mixed values", x["markdown"])
        self.assertNotIn("paired rows", x["markdown"])

    def test_bengali(self):
        result = self.submit("bn.txt", "গবেষণার উদাহরণ।".encode(), question="গবেষণার তথ্য")[-1]["result"]
        self.assertIn("উদাহরণ", result["markdown"])
        self.assertEqual(result["research"]["matched"], 1)

    def test_reject_big_file(self):
        self.assertIn("detail", self.submit("x.txt", b"a" * (sources.MAX_SIZE + 20000))[-1])

    def test_focus(self):
        self.assertEqual(agents.focus_terms("Compare A_beta with B_beta", "A_beta, JSON, B_beta, A_beta"),
                         "A_beta B_beta")
        self.assertEqual(agents.focus_terms("বাজারের ঝুঁকি", "JSON"), "বাজারের ঝুঁকি")

    def test_mcp(self):
        async def run():
            async with session_for(server) as client:
                self.assertEqual(len(await client.list_tools()), 4)
                record = {"id": "E1", "locator": "p1", "text": "one"}
                check = await agents.tool(client, "check_evidence", selected=["E1","E1","E9"],records=[record])
                self.assertEqual(check, {"accepted":[record],"rejected":["E1","E9"]})
        asyncio.run(run())

    def test_mcp_handshake(self):
        async def run():
            conn = Connection(server)
            base = {"jsonrpc":"2.0","id":1,"method":"tools/list"}
            self.assertIn("error", await conn.dispatch(base))
            hello = await conn.dispatch(dict(base,method="initialize",
                                             params={"protocolVersion":"2025-11-25","capabilities":{}}))
            self.assertIn("tools",hello["result"]["capabilities"])
            self.assertIsNone(await conn.dispatch({"jsonrpc":"2.0","method":"notifications/initialized"}))
            self.assertEqual(len((await conn.dispatch(dict(base,id=2)))["result"]["tools"]), 4)
            for name,args in [("unknown",{}), ("collect_file", {"path":"private"})]:
                bad = await conn.dispatch(dict(base,id=3,method="tools/call",params={"name":name,"arguments":args}))
                self.assertEqual(bad["error"]["code"], -32602)
        asyncio.run(run())

    def test_local_dependencies(self):
        self.submit()
        self.assertNotIn("rpds", sys.modules)

    def test_static_assets(self):
        async def run():
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app.app),
                                         base_url="http://test") as client:
                for path in ["/", "/app.js", "/style.css"]:
                    res = await client.get(path)
                    self.assertEqual(res.status_code, 200)
                    self.assertGreater(len(res.content), 200)
                self.assertEqual((await client.get("/agents.py")).status_code, 404)
        asyncio.run(run())

    def test_isolation(self):
        async def run(n):
            results = [evt async for evt in agents.investigate("test", False, "file", "n.txt", str(n).encode())]
            return results[-1]["result"]["review"]["accepted"][0]["text"]
        async def main():
            return await asyncio.gather(run(4), run(5))
        self.assertEqual(asyncio.run(main()), ["4", "5"])

    def test_invalid_input(self):
        self.assertIn("detail", self.submit(question=" ")[-1])
        self.assertEqual(AppClient().post("/run").status_code, 400)

    def test_public_demo(self):
        with patch.object(app, "PUBLIC", True):
            self.assertIn("detail", self.submit("file.txt", b"secret")[-1])
            self.assertIn("detail", self.submit(ai=True)[-1])
            self.assertIn("result", self.submit()[-1])

    def test_ai_review(self):
        with patch.object(agents, "ask", side_effect=[
            {"keywords":"beta"}, {"ids":["E3","E4"],"interpretation":"draft"},
            {"keep":["E3"],"limitation":"missing context"}, {"summary":"The mean is 9000."}]) as llm:
            r = self.submit(ai=True)[-1]["result"]
            self.assertEqual(llm.call_count,4)
            self.assertNotIn("9000", r["markdown"])
            self.assertEqual(r["review"]["rejected"],["E4"])
            self.assertNotIn("0.91", r["markdown"])

    def test_empty_review(self):
        with patch.object(agents, "ask", side_effect=[
            {"keywords":"beta"}, {"ids":["E3"],"interpretation":"draft"},
            {"keep":[],"limitation":"out of scope"}]):
            self.assertIn("No evidence", self.submit(ai=True)[-1]["error"])

    def test_crossref(self):
        class Response:
            def raise_for_status(self):
                pass
            def json(self):
                paper = {"title":["Test study"],"DOI":"10.1234/test"}
                return {"message":{"items":[paper, paper, {}]}}
        async def fake(*args,**kwargs):
            return Response()
        with patch.object(sources.httpx.AsyncClient, "get", fake):
            source = asyncio.run(sources.search_crossref("test"))
        self.assertEqual(len(source["records"]), 1)
        self.assertIn("Metadata only", source["records"][0]["text"])


if __name__ == "__main__":
    unittest.main()
