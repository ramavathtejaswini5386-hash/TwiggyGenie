import argparse
import asyncio
import json
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
import agent.core as core

ROOT = Path(__file__).resolve().parent.parent
BASE_URL = "http://127.0.0.1:8000"

original_connect_mcp = core.connect_mcp


class EvaluationSession:
    def __init__(self, session):
        self.session = session

    async def list_tools(self):
        return await self.session.list_tools()

    async def call_tool(self, name, arguments=None):
        if name in {"place_order", "cancel_order"}:
            raise RuntimeError(
                f"{name} blocked during evaluation"
            )

        return await self.session.call_tool(
            name, arguments=arguments or {}
        )


@asynccontextmanager
async def evaluation_connect_mcp(token):
    async with original_connect_mcp(token) as session:
        yield EvaluationSession(session)


async def run_evaluation(limit):
    intents = json.loads(
        (ROOT / "dataset" / "intents.json").read_text(
            encoding="utf-8"
        )
    )

    core.connect_mcp = evaluation_connect_mcp

    results = []
    output = ROOT / "evaluations" / "intent_results.jsonl"
    output.parent.mkdir(parents=True, exist_ok=True)

    async with httpx.AsyncClient(timeout=60) as client:
        with output.open("w", encoding="utf-8") as report:
            for intent in intents[:limit]:
                profile = intent["profile"]
                trace = []

                record = {
                    "id": intent["id"],
                    "input": intent["text"],
                    "profile": profile,
                    "expected": intent.get("expect", {}),
                    "status": "MANUAL_REVIEW",
                    "response": "",
                    "tool_calls": trace,
                }

                try:
                    saved_profile = {
                        "diet": profile["diet"],
                        "allergens": profile.get("allergens", []),
                        "city": profile["city"],
                        "budget": profile.get("budget", 500),
                    }

                    response = await client.post(
                        f"{BASE_URL}/api/eval/token",
                        json=saved_profile,
                    )
                    response.raise_for_status()
                    token = response.json()["token"]

                    headers = {
                        "Authorization": f"Bearer {token}"
                    }

                    response = await client.put(
                        f"{BASE_URL}/api/profile/address",
                        headers=headers,
                        json={
                            "delivery_address": (
                                f"Evaluation Test Address, "
                                f"{profile['city']}"
                            )
                        },
                    )
                    response.raise_for_status()

                    reply = await core.run_agent(
                        user_message=intent["text"],
                        token=token,
                        tool_trace=trace,
                        history=[],
                        user_profile=saved_profile,
                    )

                    record["response"] = reply

                except Exception as exc:
                    record["status"] = "ERROR"
                    record["error"] = str(exc)

                results.append(record)
                report.write(
                    json.dumps(record, ensure_ascii=False) + "\n"
                )
                report.flush()

                print(
                    f"Intent {intent['id']}: "
                    f"{record['status']}"
                )

    print(f"\nProcessed: {len(results)}")
    print(f"Report: {output}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=1)
    args = parser.parse_args()

    asyncio.run(run_evaluation(args.limit))