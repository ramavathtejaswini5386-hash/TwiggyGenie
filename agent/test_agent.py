
import asyncio
from pathlib import Path

from agent.core import run_agent


async def main():
    token = Path(".local_token").read_text(
        encoding="utf-8"
    ).strip()

    message = (
        "Show me the menu for Chaat Hub 1 in Bengaluru. "
        "Recommend three vegetarian dishes with their prices."
    )
    print("USER:", message)
    print("\nGENIE:")

    answer = await run_agent(message, token)

    print(answer)


if __name__ == "__main__":
    asyncio.run(main())
