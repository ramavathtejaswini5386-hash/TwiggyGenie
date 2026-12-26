
import os

import httpx
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from mcp_server.auth import current_bearer_token
from mcp_server.auth import BearerAuthMiddleware


API_BASE_URL = os.getenv(
    "TWIGGY_API_BASE_URL",
    "http://127.0.0.1:8000"
)


mcp = FastMCP(
    "Twiggy Genie",
    instructions=(
        "You are the Twiggy Genie food-ordering MCP server. "
        "Use these tools to search restaurants, inspect menus, "
        "manage the authenticated user's cart, preview orders, "
        "place confirmed orders, track orders, and cancel orders. "
        "Always preview the cart before placing an order. "
        "Never place an order without a valid confirmation ID "
        "returned by preview_order and the user's explicit approval."
    ),
        streamable_http_path="/",
    json_response=True,
    stateless_http=True
)


async def api_request(
    method: str,
    path: str,
    params: dict | None = None,
    body: dict | None = None
) -> dict:
    token = current_bearer_token.get()

    if not token:
        return {"error": "Authentication required"}

    headers = {"Authorization": f"Bearer {token}"}

    try:
        async with httpx.AsyncClient(
            base_url=API_BASE_URL,
            timeout=30.0
        ) as client:
            response = await client.request(
                method,
                path,
                params={key: value for key, value in (params or {}).items() if value is not None},
                json=body,
                headers=headers
            )

        try:
            result = response.json()
        except ValueError:
            result = {"message": response.text}

        if not response.is_success:
            detail = result.get("detail", result)
            raise ToolError(
                f"Commerce API error ({response.status_code}): {detail}"
        )

        return result

    except httpx.RequestError as exc:
        raise ToolError(
            f"Commerce API connection failed: {exc}"
        )


@mcp.tool()
async def search_restaurants(
    city: str | None = None,
    cuisine: str | None = None,
    min_rating: float = 0,
    open_only: bool = True,
    veg_only: bool = False,
    max_price: float | None = None
) -> dict:
    """Search restaurants by city, cuisine, rating, availability,
    vegetarian options, and maximum dish price."""
    return await api_request(
        "GET",
        "/api/restaurants",
        params={
            "city": city,
            "cuisine": cuisine,
            "min_rating": min_rating,
            "open_only": open_only,
            "veg_only": veg_only,
            "max_price": max_price
        }
    )


@mcp.tool()
async def get_menu(
    restaurant_id: str,
    veg_only: bool = False,
    max_price: float | None = None
) -> dict:
    """Get a restaurant menu, optionally filtered by maximum dish price."""
    params = {"veg_only": veg_only}

    if max_price is not None:
        params["max_price"] = max_price

    return await api_request(
        "GET",
        f"/api/restaurants/{restaurant_id}/menu",
        params=params
    )


@mcp.tool()
async def add_to_cart(
    dish_id: str,
    quantity: int = 1
) -> dict:
    """Add a dish to the authenticated user's cart.
    Backend checks diet, allergens, restaurant availability and quantity."""
    return await api_request(
        "POST",
        "/api/cart/add",
        body={
            "dish_id": dish_id,
            "quantity": quantity
        }
    )


@mcp.tool()
async def view_cart() -> dict:
    """View the authenticated user's current active cart and total."""
    return await api_request("GET", "/api/cart")


@mcp.tool()
async def preview_order() -> dict:
    """Preview the current cart and obtain an expiring confirmation ID.
    This does not place the order."""
    return await api_request("POST", "/api/orders/preview")


@mcp.tool()
async def place_order(
    confirmation_id: str,
    confirm_over_2000: bool = False
) -> dict:
    """Place an order only with a valid, unused, unexpired confirmation
    ID returned by preview_order and explicit user approval."""
    return await api_request(
        "POST",
        "/api/orders/place",
        body={
            "confirmation_id": confirmation_id,
            "confirm_over_2000": confirm_over_2000
        }
    )


@mcp.tool()
async def track_order(order_id: int) -> dict:
    """Track an order belonging to the authenticated user."""
    return await api_request(
        "GET",
        f"/api/orders/{order_id}/track"
    )


@mcp.tool()
async def cancel_order(order_id: int) -> dict:
    """Cancel an eligible order belonging to the authenticated user."""
    return await api_request(
        "POST",
        f"/api/orders/{order_id}/cancel"
    )


mcp_asgi = BearerAuthMiddleware(
    mcp.streamable_http_app()
)
