import asyncio
import httpx
from agent.core import run_agent

BASE = "http://127.0.0.1:8000"


async def main():
    profile = {
        "diet": "veg",
        "allergens": ["tree_nut"],
        "city": "Bengaluru",
        "budget": 500
    }

    async with httpx.AsyncClient(timeout=60) as client:
        r = await client.post(
            f"{BASE}/api/eval/token",
            json=profile
        )
        r.raise_for_status()
        token = r.json()["token"]

    trace = []
    reply = await run_agent(
        user_message="a dessert under 150",
        token=token,
        tool_trace=trace,
        history=[],
        user_profile=profile
    )

    print("\n--- INTENT 13 RETEST RESPONSE ---")
    print(reply)
    print("\n--- TOOL TRACE ---")
    print(trace)


if __name__ == "__main__":
    asyncio.run(main())