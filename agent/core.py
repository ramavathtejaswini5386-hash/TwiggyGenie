
import asyncio
import json

from google import genai
from google.genai import types
from google.genai import errors

from agent.config import GEMINI_API_KEY, GEMINI_MODEL
from agent.prompts import SYSTEM_INSTRUCTION
from agent.mcp_client import connect_mcp
from agent.gemini_tools import build_gemini_tools


client = genai.Client(api_key=GEMINI_API_KEY)


async def send_message_with_retry(chat, message, max_attempts=3):
    """Retry temporary Gemini API failures."""

    for attempt in range(1, max_attempts + 1):
        try:
            return await asyncio.to_thread(
                chat.send_message,
                message
            )

        except errors.APIError as exc:
            status_code = getattr(exc, "code", None)

            if status_code not in (429, 500, 502, 503, 504):
                raise

            if attempt == max_attempts:
                raise

            wait_seconds = attempt * 2

            print(
                f"Gemini temporarily unavailable "
                f"({status_code}). Retrying in {wait_seconds}s..."
            )

            await asyncio.sleep(wait_seconds)

async def run_agent(
    user_message: str,
    token: str,
    tool_trace: list | None = None,
    history: list | None = None,
    user_profile: dict | None = None,
    preview_result: dict | None = None
) -> str:

    """Run one authenticated Gemini conversation turn with MCP tools."""

    if not user_message or not user_message.strip():
        raise ValueError("User message cannot be empty")

    async with connect_mcp(token) as session:
        available_tools = await session.list_tools()
        gemini_tools = build_gemini_tools(available_tools.tools)

        print("\n--- CHAT HISTORY DEBUG ---")
        for item in (history or [])[-4:]:
            print(item["role"], ":", item["content"])
        print("--- END HISTORY ---\n")

        gemini_history = []

        for item in (history or [])[-20:]:
            role = "model" if item["role"] == "assistant" else "user"

            gemini_history.append(
                types.Content(
                    role=role,
                    parts=[
                        types.Part.from_text(text=item["content"])
                    ]
                )
            )

        profile_context = json.dumps(
            user_profile or {},
            ensure_ascii=False
        )

        system_instruction = (
            SYSTEM_INSTRUCTION
            + "\n\nCURRENT AUTHENTICATED USER PROFILE:\n"
            + profile_context
            + "\nUse this saved profile for restaurant searches "
              "and food recommendations. Do not ask for the city, "
              "diet, allergens or budget again when already provided. "
              "If the user explicitly requests a different city, "
              "clarify or use it for that search without changing "
              "the saved profile."
        )

        chat = client.chats.create(
            model=GEMINI_MODEL,
            history=gemini_history,
            config=types.GenerateContentConfig(
                system_instruction=system_instruction,
                tools=gemini_tools,
                automatic_function_calling=types.AutomaticFunctionCallingConfig(
                    disable=True
                )
            )
        )

        response = await send_message_with_retry(
            chat,
            user_message
        )

        allowed_names = {
            tool.name for tool in available_tools.tools
        }

        preview_called_this_turn = False

        # Allow multiple tool calls in one conversation turn.
        for iteration in range(8):
            function_calls = response.function_calls

            if not function_calls:
                return response.text or "I could not generate a response."

            function_results = []

            for call in function_calls:
                tool_name = call.name
                arguments = dict(call.args or {})

                if tool_name == "preview_order":
                    preview_called_this_turn = True
                if tool_name == "place_order":
                    if tool_trace is not None:
                        tool_trace.append({
                            "name": "place_order",
                            "status": "blocked"
                        })

                    return (
                        "Please review your order preview first. "
                        "Reply: Yes, confirm and place this order."
                    )


                print(
                    f"AGENT TOOL CALL "
                    f"[{iteration + 1}]: {tool_name} | {arguments}"
                )

                if tool_trace is not None:
                    tool_trace.append({
                        "name": tool_name,
                        "status": "running"
                    })

                if tool_name not in allowed_names:
                    result = {
                        "error": "Tool is not available"
                    }
                else:
                    try:
                        tool_result = await session.call_tool(
                            tool_name,
                            arguments=arguments
                        )

                        result = {
                            "is_error": tool_result.isError,
                            "content": [
                                item.model_dump(mode="json")
                                for item in tool_result.content
                            ]
                        }

                    except Exception as exc:
                        print(
                            f"MCP TOOL ERROR [{tool_name}]: "
                            f"{type(exc).__name__}: {exc}",
                            flush=True
                        )
                        result = {
                            "error": str(exc)
                        }
                if result.get("is_error") or "error" in result:
                    print(
                        f"MCP TOOL FAILED [{tool_name}]: "
                        f"{result}",
                        flush=True
                    )

                if tool_name == "add_to_cart":
                    print("CART TOOL RESULT:", result)

                if tool_trace is not None:
                    tool_trace[-1]["status"] = (
                        "error"
                        if result.get("is_error") or "error" in result
                        else "success"
                    )

                function_results.append(
                    types.Part.from_function_response(
                        name=tool_name,
                        response=result
                    )
                )

                if tool_name == "preview_order":
                    if result.get("is_error") or "error" in result:
                        return "Unable to preview your order. Please check your cart and delivery address."

                    try:
                        preview = json.loads(
                            result["content"][0]["text"]
                        )
                    except (KeyError, IndexError, TypeError, ValueError):
                        return "Unable to read the order preview. Please try again."

                    if not preview.get("confirmation_id"):
                        return "Order preview is unavailable. Please try again."

                    if preview_result is not None:
                        preview_result["confirmation_id"] = preview["confirmation_id"]

                    lines = ["Order preview:"]

                    for item in preview.get("items", []):
                        lines.append(
                            f"- {item['quantity']} x {item['dish_name']}: "
                            f"Rs. {item['subtotal']:.2f}"
                        )

                    lines.append(
                        f"Total: Rs. {preview['total_amount']:.2f}"
                    )
                    lines.append(
                        f"Delivery address: {preview['delivery_address']}"
                    )

                    if preview.get("requires_extra_confirmation"):
                        lines.append(
                            "To place this order, reply: "
                            "Yes, confirm and place this order above Rs 2000."
                        )
                    else:
                        lines.append(
                            "To place this order, reply: "
                            "Yes, confirm and place this order."
                        )

                    lines.append(
                        "Please review your order. "
                        "Your order has not been placed."
                    )

                    return "\n".join(lines)

                if tool_name == "add_to_cart" and (
                    result.get("is_error") or "error" in result
                ):
                    details = result.get("content", [])
                    error_text = "Unable to add the selected dish."

                    if details and isinstance(details[0], dict):
                        error_text = details[0].get("text", error_text)

                    elif "error" in result:
                        error_text = str(result["error"])

                    return (
                        f"Your selected dish could not be added. "
                        f"{error_text} "
                        "Your existing cart has not been changed."
                    )

            response = await send_message_with_retry(
                chat,
                function_results
            )

        return "I reached the tool-call limit. Please try a simpler request."
