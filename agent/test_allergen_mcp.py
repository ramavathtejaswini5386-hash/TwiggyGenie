import asyncio
from pathlib import Path

from agent.mcp_client import connect_mcp


async def main():
    token = Path(".local_token").read_text(
        encoding="utf-8"
    ).strip()

    async with connect_mcp(token) as session:
        result = await session.call_tool(
            "add_to_cart",
            {
                "dish_id": "D0156",
                "quantity": 1
            }
        )

        print("MCP ERROR:", result.isError)

        for item in result.content:
            if hasattr(item, "text"):
                print("RESPONSE:", item.text)

        if result.isError:
            print("PASS: Backend blocked the allergen-containing dish.")
        else:
            print("FAIL: Check whether the dish was added.")


if __name__ == "__main__":
    asyncio.run(main())