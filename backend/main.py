
import json
import secrets
import time
import math
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Query, Depends, Header
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.database import get_db, init_db
from backend.auth import create_user_token, get_current_user
from backend import models

from pydantic import model_validator

from contextlib import asynccontextmanager
from mcp_server.server import mcp, mcp_asgi

from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles




# Project paths
BASE_DIR = Path(__file__).resolve().parent.parent
DATASET_DIR = BASE_DIR / "dataset"


def load_json(filename: str):
    file_path = DATASET_DIR / filename

    if not file_path.exists():
        raise FileNotFoundError(f"Dataset missing: {file_path}")

    with file_path.open("r", encoding="utf-8") as file:
        data = json.load(file)

    if not isinstance(data, list):
        raise ValueError(f"{filename} must contain a JSON list")

    return data


# Load and validate seed data
RESTAURANTS = load_json("restaurants.json")
DISHES = load_json("dishes.json")
INTENTS = load_json("intents.json")

if len(RESTAURANTS) != 120:
    raise ValueError("Expected exactly 120 restaurants")

if len(DISHES) != 3000:
    raise ValueError("Expected exactly 3000 dishes")

if len(INTENTS) != 40:
    raise ValueError("Expected exactly 40 evaluation intents")

RESTAURANT_BY_ID = {item["id"]: item for item in RESTAURANTS}

if len(RESTAURANT_BY_ID) != len(RESTAURANTS):
    raise ValueError("Duplicate restaurant IDs found")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    async with mcp.session_manager.run():
        yield


app = FastAPI(
    title="Twiggy Commerce API",
    description="Commerce backend for Twiggy Genie food ordering",
    version="1.0.0",
    lifespan=lifespan
)


# Initialize database when API starts



# Evaluation token request schema
class EvalTokenRequest(BaseModel):
    diet: Literal["veg", "jain", "eggetarian", "nonveg"]
    allergens: list[str] = Field(default_factory=list)
    city: str = Field(min_length=1, max_length=100)
    budget: float = Field(gt=0)


class AddToCartRequest(BaseModel):
    dish_id: str = Field(min_length=5, max_length=20)
    quantity: int = Field(default=1, ge=1, le=20)

class AddressUpdateRequest(BaseModel):
    delivery_address: str = Field(min_length=5, max_length=500)
    delivery_lat: float | None = Field(default=None, ge=-90, le=90)
    delivery_lng: float | None = Field(default=None, ge=-180, le=180)

    @model_validator(mode="after")
    def validate_coordinates(self):
        if (self.delivery_lat is None) != (self.delivery_lng is None):
            raise ValueError(
                "Latitude and longitude must both be provided together"
            )
        return self


class PlaceOrderRequest(BaseModel):
    confirmation_id: str = Field(min_length=10, max_length=100)
    confirm_over_2000: bool = False

class ChatHistoryMessage(BaseModel):
    role: str = Field(pattern="^(user|assistant)$")
    content: str = Field(min_length=1, max_length=12000)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    history: list[ChatHistoryMessage] = Field(
        default_factory=list,
        max_length=20
    )



@app.get("/")
def home():
    return FileResponse(
        BASE_DIR / "frontend" / "index.html"
    )


@app.get("/health")
def health():
    return {
        "status": "healthy",
        "restaurants_loaded": len(RESTAURANTS),
        "dishes_loaded": len(DISHES),
        "evaluation_intents_loaded": len(INTENTS)
    }


# Create a fresh evaluation user and bearer token
@app.post("/api/eval/token")
def create_eval_token(
    profile: EvalTokenRequest,
    db: Session = Depends(get_db)
):
    city = profile.city.strip()

    if not city:
        raise HTTPException(
            status_code=422,
            detail="City cannot be empty"
        )

    allergens = list(dict.fromkeys(
        item.strip().lower()
        for item in profile.allergens
        if item.strip()
    ))

    result = create_user_token(
        diet=profile.diet,
        allergens=allergens,
        city=city,
        budget=profile.budget,
        db=db
    )

    return {
        "token": result["token"]
    }


@app.get("/api/profile/me")
def get_my_profile(user=Depends(get_current_user)):
    return {
        "user_id": user.id,
        "diet": user.diet,
        "allergens": json.loads(user.allergens),
        "city": user.city,
        "budget": user.budget,
        "delivery_address": user.delivery_address,
        "delivery_lat": user.delivery_lat,
        "delivery_lng": user.delivery_lng
    }


@app.put("/api/profile/address")
def update_delivery_address(
    request: AddressUpdateRequest,
    user=Depends(get_current_user),
    db: Session = Depends(get_db)
):
    address = request.delivery_address.strip()

    if len(address) < 5:
        raise HTTPException(status_code=422, detail="Enter a valid delivery address")

    user.delivery_address = address
    user.delivery_lat = request.delivery_lat
    user.delivery_lng = request.delivery_lng
    db.commit()
    db.refresh(user)

    return {
        "message": "Delivery address saved successfully",
        "delivery_address": user.delivery_address
    }

def dish_matches_profile(user, dish, max_price=None):
    try:
        check_diet_and_allergens(user, dish)
    except HTTPException as exc:
        if exc.status_code == 400:
            return False
        raise

    limit = float(user.budget)

    if max_price is not None:
        limit = min(limit, max_price)

    return float(dish["price"]) <= limit


@app.get("/api/restaurants")
def search_restaurants(
    city: str | None = None,
    cuisine: str | None = None,
    min_rating: float = Query(default=0, ge=0, le=5),
    open_only: bool = True,
    veg_only: bool = False,
    max_price: float | None = Query(default=None, gt=0),
    user=Depends(get_current_user)
):
    results = RESTAURANTS

    if city:
        results = [
            r for r in results
            if r["city"].casefold() == city.strip().casefold()
        ]

    if cuisine:
        results = [
            r for r in results
            if cuisine.strip().casefold() in r["cuisine"].casefold()
        ]

    results = [
        r for r in results
        if r["rating"] >= min_rating
    ]

    if open_only:
        results = [
            r for r in results
            if r["is_open"] is True
        ]

    eligible_restaurant_ids = {
        d["restaurant_id"]
        for d in DISHES
        if (
            (not veg_only or d["veg_type"].casefold() == "veg")
            and dish_matches_profile(user, d, max_price)
        )
    }

    results = [
        r for r in results
        if r["id"] in eligible_restaurant_ids
    ]

    return {
        "count": len(results),
        "restaurants": results
    }


@app.get("/api/restaurants/{restaurant_id}/menu")
def get_menu(
    restaurant_id: str,
    veg_only: bool = False,
    max_price: float | None = Query(default=None, gt=0),
    user=Depends(get_current_user)
):
    restaurant = RESTAURANT_BY_ID.get(restaurant_id.upper())

    if restaurant is None:
        raise HTTPException(
            status_code=404,
            detail="Restaurant not found"
        )

    menu = [
        dish for dish in DISHES
        if (
            dish["restaurant_id"] == restaurant["id"]
            and (not veg_only or dish["veg_type"].casefold() == "veg")
            and dish_matches_profile(user, dish, max_price)
        )
    ]

    return {
        "restaurant": restaurant,
        "count": len(menu),
        "menu": menu
    }



def get_or_create_active_cart(user, db):
    cart = (
        db.query(models.Cart)
        .filter(
            models.Cart.user_id == user.id,
            models.Cart.status == "ACTIVE"
        )
        .order_by(models.Cart.id.desc())
        .first()
    )

    if cart is None:
        cart = models.Cart(user_id=user.id, status="ACTIVE")
        db.add(cart)
        db.commit()
        db.refresh(cart)

    return cart


def check_diet_and_allergens(user, dish):
    diet = user.diet.lower()
    veg_type = dish["veg_type"].lower()

    if diet == "veg" and veg_type != "veg":
        raise HTTPException(400, "Only vegetarian dishes are allowed")

    if diet == "jain" and (
        veg_type != "veg" or not dish["jain_friendly"]
    ):
        raise HTTPException(400, "Only Jain-friendly vegetarian dishes are allowed")

    if diet == "eggetarian" and veg_type not in ("veg", "egg"):
        raise HTTPException(400, "Non-vegetarian dishes are not allowed")

    user_allergens = {
        item.strip().casefold()
        for item in json.loads(user.allergens)
    }

    dish_allergens = {
        item.strip().casefold()
        for item in dish.get("allergens", [])
    }

    blocked = user_allergens.intersection(dish_allergens)

    if blocked:
        raise HTTPException(
            400,
            "Dish contains your restricted allergen: " + ", ".join(sorted(blocked))
        )

@app.post("/api/cart/add")
def add_to_cart(
    request: AddToCartRequest,
    user=Depends(get_current_user),
    db: Session = Depends(get_db)
):
    dish_id = request.dish_id.strip().upper()

    dish = next(
        (item for item in DISHES if item["id"] == dish_id),
        None
    )

    if dish is None:
        raise HTTPException(404, "Dish not found")

    check_diet_and_allergens(user, dish)

    restaurant = RESTAURANT_BY_ID.get(dish["restaurant_id"])

    if restaurant is None:
        raise HTTPException(404, "Restaurant not found")

    if restaurant.get("is_open") is not True:
        raise HTTPException(400, "Restaurant is currently closed")

    cart = get_or_create_active_cart(user, db)

    # Do not mix dishes from different restaurants.
    for item in cart.items:
        existing_dish = next(
            (d for d in DISHES if d["id"] == item.dish_id),
            None
        )

        if existing_dish and existing_dish["restaurant_id"] != dish["restaurant_id"]:
            raise HTTPException(
                400,
                "One cart can contain dishes from only one restaurant"
            )

    cart_item = (
        db.query(models.CartItem)
        .filter(
            models.CartItem.cart_id == cart.id,
            models.CartItem.dish_id == dish_id
        )
        .first()
    )

    # Calculate proposed cart total before changing anything.
    current_total = sum(
        item.quantity * item.unit_price
        for item in cart.items
    )

    proposed_total = round(
        current_total + (request.quantity * float(dish["price"])),
        2
    )

    if proposed_total > user.budget:
        raise HTTPException(
            400,
            f"Adding this dish would exceed your budget. "
            f"Current total: Rs. {current_total:.2f}, "
            f"proposed total: Rs. {proposed_total:.2f}, "
            f"budget: Rs. {user.budget:.2f}."
        )

    if cart_item:
        cart_item.quantity += request.quantity
    else:
        cart_item = models.CartItem(
            cart_id=cart.id,
            dish_id=dish_id,
            dish_name=dish["name"],
            quantity=request.quantity,
            unit_price=float(dish["price"])
        )
        db.add(cart_item)

    db.commit()
    db.refresh(cart_item)

    return {
        "message": "Dish added to cart",
        "cart_id": cart.id,
        "dish_id": dish_id,
        "dish_name": dish["name"],
        "quantity": cart_item.quantity,
        "unit_price": cart_item.unit_price
    }



@app.get("/api/cart")
def view_cart(
    user=Depends(get_current_user),
    db: Session = Depends(get_db)
):
    cart = (
        db.query(models.Cart)
        .filter(
            models.Cart.user_id == user.id,
            models.Cart.status == "ACTIVE"
        )
        .order_by(models.Cart.id.desc())
        .first()
    )

    if cart is None:
        return {
            "cart_id": None,
            "items": [],
            "total": 0
        }

    items = []
    total = 0.0

    for item in cart.items:
        subtotal = item.quantity * item.unit_price
        total += subtotal

        items.append({
            "dish_id": item.dish_id,
            "dish_name": item.dish_name,
            "quantity": item.quantity,
            "unit_price": item.unit_price,
            "subtotal": round(subtotal, 2)
        })

    return {
        "cart_id": cart.id,
        "items": items,
        "total": round(total, 2),
        "budget": user.budget,
        "within_budget": total <= user.budget
    }

def calculate_delivery_eta(restaurant, user, prep_minutes):
    # Use user's delivery coordinates when available.
    if user.delivery_lat is not None and user.delivery_lng is not None:
        destination_lat = user.delivery_lat
        destination_lng = user.delivery_lng
        eta_basis = "delivery_coordinates"
    else:
        # Fallback: approximate city centre from dataset restaurants.
        city_restaurants = [
            r for r in RESTAURANTS
            if r["city"].casefold() == user.city.casefold()
        ]

        if not city_restaurants:
            return None

        destination_lat = sum(
            r["lat"] for r in city_restaurants
        ) / len(city_restaurants)

        destination_lng = sum(
            r["lng"] for r in city_restaurants
        ) / len(city_restaurants)

        eta_basis = "city_centre_estimate"

    # Haversine distance in kilometres.
    lat1 = math.radians(restaurant["lat"])
    lng1 = math.radians(restaurant["lng"])
    lat2 = math.radians(destination_lat)
    lng2 = math.radians(destination_lng)

    dlat = lat2 - lat1
    dlng = lng2 - lng1

    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(lat1) * math.cos(lat2)
        * math.sin(dlng / 2) ** 2
    )

    distance_km = 6371 * 2 * math.asin(math.sqrt(a))

    # Assumed average delivery speed: 25 km/hour.
    travel_minutes = math.ceil((distance_km / 25) * 60)

    total_eta = prep_minutes + travel_minutes

    return {
        "distance_km": round(distance_km, 2),
        "prep_minutes": prep_minutes,
        "travel_minutes": travel_minutes,
        "estimated_eta_minutes": total_eta,
        "eta_basis": eta_basis
    }


@app.post("/api/orders/preview")
def preview_order(
    user=Depends(get_current_user),
    db: Session = Depends(get_db)
):
    # Get this user's active cart
    cart = (
        db.query(models.Cart)
        .filter(
            models.Cart.user_id == user.id,
            models.Cart.status == "ACTIVE"
        )
        .order_by(models.Cart.id.desc())
        .first()
    )

    if cart is None or not cart.items:
        raise HTTPException(400, "Your cart is empty")

    # Delivery address is mandatory
    if not user.delivery_address or len(user.delivery_address.strip()) < 5:
        raise HTTPException(
            400,
            "Please save a valid delivery address before ordering"
        )

    preview_items = []
    total = 0.0
    max_prep_minutes = 0
    selected_restaurant = None

    # Recheck every dish and restaurant
    for item in cart.items:
        dish = next(
            (d for d in DISHES if d["id"] == item.dish_id),
            None
        )

        if dish is None:
            raise HTTPException(400, f"Dish {item.dish_id} is unavailable")

        check_diet_and_allergens(user, dish)

        restaurant = RESTAURANT_BY_ID.get(dish["restaurant_id"])

        if restaurant is None or restaurant.get("is_open") is not True:
            raise HTTPException(
                400,
                f"Restaurant for {item.dish_name} is currently closed"
            )

        selected_restaurant = restaurant
        max_prep_minutes = max(
            max_prep_minutes,
            int(dish["prep_minutes"])
        )

        subtotal = round(item.quantity * item.unit_price, 2)
        total += subtotal

        preview_items.append({
            "dish_id": item.dish_id,
            "dish_name": item.dish_name,
            "quantity": item.quantity,
            "unit_price": item.unit_price,
            "subtotal": subtotal
        })

    total = round(total, 2)

    if total > user.budget:
        raise HTTPException(
            400,
            f"Cart total Rs. {total:.2f} exceeds "
            f"your budget of Rs. {user.budget:.2f}. "
            "Please update your cart before ordering."
        )

    delivery_eta = calculate_delivery_eta(
        selected_restaurant,
        user,
        max_prep_minutes
    )

    # Generate a unique confirmation ID valid for 5 minutes
    confirmation_id = "TWG-" + secrets.token_urlsafe(24)
    expires_at = int(time.time()) + 300

    cart_snapshot = json.dumps(
        sorted(
            [
                [item.dish_id, item.quantity, item.unit_price]
                for item in cart.items
            ],
            key=lambda item: item[0]
        ),
        separators=(",", ":")
    )

    confirmation = models.OrderConfirmation(
        confirmation_id=confirmation_id,
        user_id=user.id,
        cart_id=cart.id,
        total_amount=total,
        cart_snapshot=cart_snapshot,
        delivery_address=user.delivery_address,
        expires_at=expires_at,
        used_at=None
    )

    db.add(confirmation)
    db.commit()

    return {
        "message": "Order preview generated. User confirmation required.",
        "cart_id": cart.id,
        "items": preview_items,
        "total_amount": total,
        "budget": user.budget,
        "within_budget": total <= user.budget,
        "delivery_address": user.delivery_address,
        "delivery_eta": delivery_eta,
        "confirmation_id": confirmation_id,
        "confirmation_expires_in_seconds": 300,
        "requires_extra_confirmation": total > 2000,
        "order_placed": False
    }


@app.post("/api/orders/place")
def place_order(
    request: PlaceOrderRequest,
    user=Depends(get_current_user),
    db: Session = Depends(get_db)
):
    now = int(time.time())

    # Confirmation must belong to this user
    confirmation = (
        db.query(models.OrderConfirmation)
        .filter(
            models.OrderConfirmation.confirmation_id == request.confirmation_id,
            models.OrderConfirmation.user_id == user.id
        )
        .first()
    )

    if confirmation is None:
        raise HTTPException(400, "Invalid confirmation ID")

    if confirmation.used_at is not None:
        raise HTTPException(400, "Confirmation ID has already been used")

    if confirmation.expires_at <= now:
        raise HTTPException(400, "Confirmation ID has expired")

    # Retrieve the exact cart linked to the preview
    cart = (
        db.query(models.Cart)
        .filter(
            models.Cart.id == confirmation.cart_id,
            models.Cart.user_id == user.id,
            models.Cart.status == "ACTIVE"
        )
        .first()
    )

    if cart is None or not cart.items:
        raise HTTPException(400, "Cart is unavailable or empty")

    # Recheck cart contents and safety restrictions
    total = 0.0

    for item in cart.items:
        dish = next(
            (d for d in DISHES if d["id"] == item.dish_id),
            None
        )

        if dish is None:
            raise HTTPException(400, f"Dish {item.dish_id} is unavailable")

        check_diet_and_allergens(user, dish)

        restaurant = RESTAURANT_BY_ID.get(dish["restaurant_id"])

        if restaurant is None or restaurant.get("is_open") is not True:
            raise HTTPException(400, "A restaurant in your cart is closed")

        total += item.quantity * item.unit_price

    total = round(total, 2)
    if total > user.budget:
        raise HTTPException(
            400,
            f"Order total Rs. {total:.2f} exceeds "
            f"your budget of Rs. {user.budget:.2f}."
        )

    # Prevent cart or address changes after preview
    current_snapshot = json.dumps(
        sorted(
            [[item.dish_id, item.quantity, item.unit_price]
             for item in cart.items],
            key=lambda item: item[0]
        ),
        separators=(",", ":")
    )

    if (
        confirmation.cart_snapshot != current_snapshot
        or confirmation.delivery_address != user.delivery_address
        or round(confirmation.total_amount, 2) != total
    ):
        raise HTTPException(
            400,
            "Cart or address changed after preview. Please preview your order again."
        )

    if total > 2000 and not request.confirm_over_2000:
        raise HTTPException(
            400,
            "Orders above Rs. 2000 require additional explicit confirmation"
        )

    # Create order
    order = models.Order(
        user_id=user.id,
        status="PLACED",
        total_amount=total,
        confirmation_id=confirmation.confirmation_id,
        delivery_address=confirmation.delivery_address
    )

    db.add(order)
    db.flush()

    for item in cart.items:
        db.add(
            models.OrderItem(
                order_id=order.id,
                dish_id=item.dish_id,
                dish_name=item.dish_name,
                quantity=item.quantity,
                unit_price=item.unit_price
            )
        )

    # Mark confirmation as used and close the cart
    confirmation.used_at = now
    cart.status = "ORDERED"

    db.commit()
    db.refresh(order)

    return {
        "message": "Order placed successfully",
        "order_id": order.id,
        "status": order.status,
        "total_amount": order.total_amount,
        "delivery_address": order.delivery_address
    }


@app.get("/api/orders/{order_id}/track")
def track_order(
    order_id: int,
    user=Depends(get_current_user),
    db: Session = Depends(get_db)
):
    order = (
        db.query(models.Order)
        .filter(
            models.Order.id == order_id,
            models.Order.user_id == user.id
        )
        .first()
    )

    if order is None:
        raise HTTPException(404, "Order not found")

    return {
        "order_id": order.id,
        "status": order.status,
        "total_amount": order.total_amount,
        "delivery_address": order.delivery_address,
        "items": [
            {
                "dish_id": item.dish_id,
                "dish_name": item.dish_name,
                "quantity": item.quantity,
                "unit_price": item.unit_price
            }
            for item in order.items
        ],
        "created_at": order.created_at
    }


@app.post("/api/orders/{order_id}/cancel")
def cancel_order(
    order_id: int,
    user=Depends(get_current_user),
    db: Session = Depends(get_db)
):
    order = (
        db.query(models.Order)
        .filter(
            models.Order.id == order_id,
            models.Order.user_id == user.id
        )
        .first()
    )

    if order is None:
        raise HTTPException(404, "Order not found")

    if order.status not in ("PLACED", "ACCEPTED"):
        raise HTTPException(
            400,
            f"Order cannot be cancelled at status: {order.status}"
        )

    order.status = "CANCELLED"
    db.commit()
    db.refresh(order)

    return {
        "message": "Order cancelled successfully",
        "order_id": order.id,
        "status": order.status
    }


@app.post("/api/orders/{order_id}/advance")
def advance_order_status(
    order_id: int,
    user=Depends(get_current_user),
    db: Session = Depends(get_db)
):
    order = (
        db.query(models.Order)
        .filter(
            models.Order.id == order_id,
            models.Order.user_id == user.id
        )
        .first()
    )

    if order is None:
        raise HTTPException(404, "Order not found")

    status_flow = [
        "PLACED",
        "ACCEPTED",
        "PREPARING",
        "OUT_FOR_DELIVERY",
        "DELIVERED"
    ]

    if order.status == "CANCELLED":
        raise HTTPException(400, "Cancelled orders cannot advance")

    if order.status == "DELIVERED":
        raise HTTPException(400, "Order is already delivered")

    current_index = status_flow.index(order.status)
    order.status = status_flow[current_index + 1]

    db.commit()
    db.refresh(order)

    return {
        "message": "Order status updated",
        "order_id": order.id,
        "previous_status": status_flow[current_index],
        "current_status": order.status
    }

@app.post("/api/chat")
async def chat_with_genie(
    request: ChatRequest,
    authorization: str = Header(default=None),
    user=Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=401,
            detail="Missing Bearer token"
        )

    token = authorization.replace("Bearer ", "", 1).strip()

    if not request.message.strip():
        raise HTTPException(
            status_code=422,
            detail="Message cannot be empty"
        )

    try:
        message = request.message.strip().lower().rstrip(".!")

        confirm_normal = message == "yes, confirm and place this order"
        confirm_high = message == "yes, confirm and place this order above rs 2000"

        if confirm_normal or confirm_high:
            confirmation = (
                db.query(models.OrderConfirmation)
                .filter(
                    models.OrderConfirmation.user_id == user.id,
                    models.OrderConfirmation.presented_at.isnot(None),
                    models.OrderConfirmation.used_at.is_(None),
                    models.OrderConfirmation.expires_at > int(time.time())
                )
                .order_by(
                    models.OrderConfirmation.presented_at.desc()
                )
                .first()
            )

            if confirmation is None:
                return {
                    "reply": "No valid order preview found. Please preview your order first.",
                    "tool_calls": []
                }

            if confirmation.total_amount > 2000 and not confirm_high:
                return {
                    "reply": (
                        "This order exceeds Rs. 2000. "
                        "Reply: Yes, confirm and place this order above Rs 2000."
                    ),
                    "tool_calls": []
                }

            result = place_order(
                request=PlaceOrderRequest(
                    confirmation_id=confirmation.confirmation_id,
                    confirm_over_2000=confirm_high
                ),
                user=user,
                db=db
            )

            return {
                "reply": (
                    f"Order placed successfully. "
                    f"Order ID: {result['order_id']}. "
                    f"Total: Rs. {result['total_amount']:.2f}."
                ),
                "tool_calls": [
                    {"name": "place_order", "status": "completed"}
                ]
            }
        from agent.core import run_agent

        tool_calls = []
        preview_result = {}

        reply = await run_agent(
            user_message=request.message.strip(),
            token=token,
            tool_trace=tool_calls,
            preview_result=preview_result,
            history=[
                item.model_dump()
                for item in request.history
            ],
            user_profile={
                "diet": user.diet,
                "allergens": json.loads(user.allergens),
                "city": user.city,
                "budget": user.budget
            }
        )

        if preview_result.get("confirmation_id"):
            confirmation = (
                db.query(models.OrderConfirmation)
                .filter(
                    models.OrderConfirmation.confirmation_id
                    == preview_result["confirmation_id"],
                    models.OrderConfirmation.user_id == user.id,
                    models.OrderConfirmation.used_at.is_(None),
                    models.OrderConfirmation.expires_at > int(time.time())
                )
                .first()
            )

            if confirmation is not None:
                confirmation.presented_at = int(time.time())
                db.commit()

        return {
            "reply": reply,
            "tool_calls": tool_calls
        }

    except HTTPException:
        raise

    except Exception as exc:
        print("GENIE CHAT ERROR:", repr(exc))

        raise HTTPException(
            status_code=502,
            detail="Genie agent is temporarily unavailable. Please try again."
        )

app.mount(
    "/static",
    StaticFiles(directory=str(BASE_DIR / "frontend")),
    name="static"
)

app.mount("/mcp", mcp_asgi)





