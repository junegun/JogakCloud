"""Exercise the installed stdio server from another directory, with no device access."""
import asyncio
import json
import subprocess
import sys
import tempfile

from mcp import Client, StdioServerParameters


async def check(phone_tools, directory):
    command = [sys.executable, "-I", "-m", "jogak", "mcp", "--print-config"]
    if phone_tools:
        command.append("--device")
    config = json.loads(subprocess.check_output(command, cwd=directory, timeout=20))
    entry = config["mcpServers"]["jogakcloud"]
    assert entry["command"] == sys.executable
    # A deliberately empty PATH makes any accidental USB or CLI dependency visible.
    spec = StdioServerParameters(**entry, cwd=directory, env={"PATH": directory})
    async with Client(spec, read_timeout_seconds=15) as session:
        tools = (await session.list_tools()).tools
        expected = {"jogak_doctor", "jogak_guide"}
        if phone_tools:
            expected |= {"jogak_device", "jogak_status"}
        assert {tool.name for tool in tools} == expected
        assert all(t.annotations.read_only_hint and t.output_schema for t in tools)
        report = (await session.call_tool("jogak_doctor")).structured_content
        assert report["scope"] == "host" and report["status"] == "adb_missing"
        resources = (await session.list_resources()).resources
        assert {str(r.uri) for r in resources} == {"jogak://setup/en", "jogak://setup/ko"}
        for lang in ("en", "ko"):
            guides = await session.read_resource("jogak://setup/" + lang)
            items = json.loads(guides.contents[0].text)
            for item, goal in zip(items, ("usb", "phone"), strict=True):
                result = await session.call_tool("jogak_guide", {"goal": goal, "language": lang})
                assert result.structured_content == item
                assert item["data_survives_stop"] == (goal == "phone")
        invalid = await session.call_tool("jogak_guide", {"goal": "shell"})
        assert invalid.is_error
        if phone_tools:
            usb = (await session.call_tool("jogak_device")).structured_content
            assert usb["scope"] == "device" and usb["status"] == "adb_missing"
            status = (await session.call_tool("jogak_status")).structured_content
            assert status["status"] == "unavailable" and status["services"] == {}
        print(f"Verified MCP stdio, {len(tools)} read-only tools and {len(resources)} setup resources")


async def main():
    with tempfile.TemporaryDirectory() as folder:
        for device in (False, True):
            await check(device, folder)


if __name__ == "__main__":
    asyncio.run(main())
