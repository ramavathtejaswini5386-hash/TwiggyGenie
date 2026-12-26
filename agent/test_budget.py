import asyncio
import httpx

from agent.core import run_agent

API_URL = "http://127.0.0.1:8000"


async def main():
    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{API_URL}/api/eval/token",
            json={
                "diet": "veg",
                "allergens": ["peanut"],
                "city": "Bengaluru",
                "budget": 600
            }
        )

        response.raise_for_status()
        token = response.json()["token"]

    print("FRESH USER CREATED")
    print("BUDGET: Rs. 600")
    print()

    message = (
        "Search for the exact restaurant named Chaat Hub 1 "
        "in Bengaluru. Use restaurant search and get its menu. "
        "Select two vegetarian dishes whose combined price "
        "is within my saved Rs. 600 budget. "
        "Add both to my cart only if the total is Rs. 600 or less."
    )

    print("USER:", message)
    print("\nGENIE:")

    answer = await run_agent(message, token)
    print(answer)

    async with httpx.AsyncClient() as client:
        cart_response = await client.get(
            f"{API_URL}/api/cart",
            headers={"Authorization": f"Bearer {token}"}
        )

        print("\nBACKEND CART STATUS:", cart_response.status_code)
        print("ACTUAL CART:", cart_response.json())


if __name__ == "__main__":
    asyncio.run(main())