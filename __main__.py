"""Run from the project directory or the downloaded ZIP with the existing venv."""
import sys


def main():
    if sys.argv[1:] == ["--stdio"]:
        import asyncio
        from research_mcp import server
        asyncio.run(server.serve_stdio())
        return
    if sys.argv[1:] not in ([], ["--test"]):
        raise SystemExit("Options: --test for offline checks, --stdio to serve MCP tools")
    import unittest
    from tests import test_research
    print("LIMBIRD Research 1.1 | Local checks | Python", sys.version.split()[0], flush=True)
    suite = unittest.defaultTestLoader.loadTestsFromModule(test_research)
    if not unittest.TextTestRunner(verbosity=1).run(suite).wasSuccessful():
        raise SystemExit("Checks failed. Please share the first error above.")
    if "--test" not in sys.argv:
        from app import launch
        print("Open http://127.0.0.1:7860  |  Ctrl+C to stop", flush=True)
        launch()


if __name__ == "__main__":
    main()
