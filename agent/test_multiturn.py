import asyncio
import os

from agent.core import run_agent


async def main():
    token = os.environ["TOKEN"]

    history = []

    messages = [
        "Show me the menu for Chaat Hub 1 in Bengaluru. "
        "Recommend three vegetarian dishes with prices.",

        "Which of those three is the cheapest?",

        "What is the price of that dish?"
    ]

    for i, message in enumerate(messages, start=1):
        print(f"\n--- TURN {i} ---")
        print("USER:", message)

        answer = await run_agent(
            message,
            token,
            history=history
        )

        print("GENIE:", answer)

        history.append({
            "role": "user",
            "content": message
        })

        history.append({
            "role": "assistant",
            "content": answer
        })


if __name__ == "__main__":
    asyncio.run(main())