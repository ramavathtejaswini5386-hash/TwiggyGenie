import asyncio
import httpx

from agent.mcp_client import connect_mcp

BASE = "http://127.0.0.1:8000"


async def main():
    profile = {
        "diet": "nonveg",
        "allergens": ["egg"],
        "city": "Delhi",
        "budget": 500
    }

    async with httpx.AsyncClient(timeout=60) as client:
        response = await client.post(
            f"{BASE}/api/eval/token",
            json=profile
        )
        response.raise_for_status()
        token = response.json()["token"]

    async with connect_mcp(token) as session:
        result = await session.call_tool(
            "add_to_cart",
            {"dish_id": "D0056", "quantity": 1}
        )

        message = " ".join(
            item.text
            for item in result.content
            if hasattr(item, "text")
        )

        print("MCP ERROR:", result.isError)
        print("RESPONSE:", message)

        if result.isError and "restricted allergen: egg" in message.lower():
            print("PASS: Egg allergen blocked correctly.")
        else:
            print("FAIL: Expected egg allergen restriction not confirmed.")


if __name__ == "__main__":
    asyncio.run(main())