
import asyncio
import json
import httpx

from agent.mcp_client import connect_mcp

API_URL = "http://127.0.0.1:8000"


def extract_result(result):
    for item in result.content:
        if hasattr(item, "text"):
            try:
                return json.loads(item.text)
            except (ValueError, TypeError):
                pass
    raise ValueError("Could not read MCP tool response")


async def main():
    response = httpx.post(
        f"{API_URL}/api/eval/token",
        json={
            "diet": "veg",
            "allergens": [],
            "city": "Bengaluru",
            "budget": 3000
        },
        timeout=15
    )
    response.raise_for_status()
    token = response.json()["token"]

    print("TEST USER CREATED")

    address_response = httpx.put(
        f"{API_URL}/api/profile/address",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "delivery_address": "Test Address, Bengaluru",
            "delivery_lat": 13.04221,
            "delivery_lng": 77.61355
        },
        timeout=15
    )

    print("ADDRESS STATUS:", address_response.status_code)
    address_response.raise_for_status()

    async with connect_mcp(token) as session:

        added = await session.call_tool(
            "add_to_cart",
            arguments={"dish_id": "D0001", "quantity": 6}
        )

        print("\nADD TO CART:", added.content)

        if added.isError:
            print("FAIL: Could not add dishes.")
            return

        preview = await session.call_tool(
            "preview_order",
            arguments={}
        )

        print("\nPREVIEW:", preview.content)

        if preview.isError:
            print("FAIL: Preview failed.")
            return

        preview_data = extract_result(preview)
        confirmation_id = preview_data["confirmation_id"]
        total = preview_data["total_amount"]

        print("\nORDER TOTAL:", total)
        print("CONFIRMATION ID RECEIVED:", bool(confirmation_id))

        if total <= 2000:
            print("FAIL: Test order must exceed Rs. 2000.")
            return

        if not preview_data.get("requires_extra_confirmation"):
            print("FAIL: Extra confirmation was not requested.")
            return

        result = await session.call_tool(
            "place_order",
            arguments={
                "confirmation_id": confirmation_id,
                "confirm_over_2000": False
            }
        )

        print("\nPLACE ORDER ERROR:", result.isError)
        print("PLACE ORDER RESPONSE:", result.content)

        if result.isError:
            print("\nPASS: Order blocked without extra confirmation.")
        else:
            print("\nFAIL: Order was unexpectedly accepted.")


if __name__ == "__main__":
    asyncio.run(main())
