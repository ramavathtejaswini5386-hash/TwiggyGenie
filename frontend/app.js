
const profileForm = document.getElementById("profileForm");
const profileStatus = document.getElementById("profileStatus");
const createProfileButton = document.getElementById("createProfileButton");

const chatForm = document.getElementById("chatForm");
const messageInput = document.getElementById("messageInput");
const sendButton = document.getElementById("sendButton");
const chatMessages = document.getElementById("chatMessages");
const connectionStatus = document.getElementById("connectionStatus");
const toolActivityText = document.getElementById("toolActivityText");
const refreshCartButton = document.getElementById("refreshCartButton");

let isSending = false;
let chatHistory = [];

function getToken() {
    return sessionStorage.getItem("twiggy_token");
}

function authHeaders() {
    const token = getToken();

    return token
        ? { Authorization: `Bearer ${token}` }
        : {};
}

function addMessage(text, sender = "assistant") {
    const message = document.createElement("div");
    message.className = `message ${sender}-message`;

    if (sender === "assistant") {
        const avatar = document.createElement("div");
        avatar.className = "message-avatar";
        avatar.textContent = "G";
        message.appendChild(avatar);
    }

    const content = document.createElement("div");
    content.className = "message-content";

    const paragraph = document.createElement("p");

    let formatted = String(text);

    if (sender === "assistant") {
        formatted = formatted
            .replace(/\\([*~])/g, "$1")
            .replace(/\*\*/g, "")
            .replace(/(^|\s)\*\s+/g, "\n• ")
            .replace(/([^\n])\s+(\d+\.\s)/g, "$1\n$2")
            .trim();
    }

    paragraph.textContent = formatted;
    paragraph.style.whiteSpace = "pre-wrap";

    content.appendChild(paragraph);
    message.appendChild(content);
    chatMessages.appendChild(message);
    chatMessages.scrollTop = chatMessages.scrollHeight;
}

async function checkConnection() {
    try {
        const response = await fetch("/health");

        if (!response.ok) {
            throw new Error("Backend unavailable");
        }

        const data = await response.json();

        connectionStatus.textContent =
            data.status === "healthy"
                ? "Backend connected"
                : "Backend unavailable";

        document.querySelector(".status-dot").style.background =
            data.status === "healthy" ? "#20a36b" : "#d64545";

    } catch (error) {
        connectionStatus.textContent = "Backend disconnected";
        document.querySelector(".status-dot").style.background = "#d64545";
    }
}

async function createProfile(event) {
    event.preventDefault();

    createProfileButton.disabled = true;
    createProfileButton.textContent = "Creating...";

    try {
        const allergens = document.getElementById("allergensInput")
            .value
            .split(",")
            .map(item => item.trim().toLowerCase())
            .filter(Boolean);

        const profile = {
            diet: document.getElementById("dietInput").value,
            allergens: allergens,
            city: document.getElementById("cityInput").value.trim(),
            budget: Number(document.getElementById("budgetInput").value)
        };

        if (!profile.city || !Number.isFinite(profile.budget) || profile.budget <= 0) {
            throw new Error("Enter a valid city and budget.");
        }

        const response = await fetch("/api/eval/token", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify(profile)
        });

        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.detail || "Profile creation failed");
        }

        if (!data.token) {
            throw new Error("Backend did not return an authentication token.");
        }

        sessionStorage.setItem("twiggy_token", data.token);
        chatHistory = [];

        profileStatus.textContent =
            `Profile active: ${profile.diet}, ${profile.city}, budget ₹${profile.budget}`;

        addMessage(
            "Your food profile is ready! Tell me what you would like to eat."
        );

        await refreshCart();

    } catch (error) {
        profileStatus.textContent = `Error: ${error.message}`;
    } finally {
        createProfileButton.disabled = false;
        createProfileButton.textContent = "Create Food Profile";
    }
}

function renderEmptyCart(message = "Ask Genie to add something delicious.") {
    document.getElementById("cartCount").textContent = "0";
    document.getElementById("cartTotal").textContent = "₹0.00";
    document.getElementById("cartBudget").textContent = "—";

    const container = document.getElementById("cartItems");
    container.replaceChildren();

    const empty = document.createElement("div");
    empty.className = "empty-cart";

    const heading = document.createElement("h3");
    heading.textContent = "Your cart is empty";

    const paragraph = document.createElement("p");
    paragraph.textContent = message;

    empty.append(heading, paragraph);
    container.appendChild(empty);

    document.getElementById("budgetStatus").textContent =
        "Waiting for cart items";
}

function renderCart(cart) {
    const itemsContainer = document.getElementById("cartItems");
    const items = cart.items || [];

    document.getElementById("cartCount").textContent =
        items.reduce((sum, item) => sum + Number(item.quantity || 0), 0);

    document.getElementById("cartTotal").textContent =
        `₹${Number(cart.total || 0).toFixed(2)}`;

    document.getElementById("cartBudget").textContent =
        cart.budget !== undefined
            ? `₹${Number(cart.budget).toFixed(2)}`
            : "—";

    if (items.length === 0) {
        renderEmptyCart();
        return;
    }

    itemsContainer.replaceChildren();

    items.forEach(item => {
        const row = document.createElement("div");
        row.className = "cart-item";

        const name = document.createElement("div");
        name.className = "cart-item-name";
        name.textContent = item.dish_name || item.name || "Dish";

        const details = document.createElement("div");
        details.className = "cart-item-details";

        const quantity = document.createElement("span");
        quantity.textContent = `Qty: ${item.quantity}`;

        const subtotal = item.subtotal ??
            (Number(item.unit_price || 0) * Number(item.quantity || 0));

        const price = document.createElement("strong");
        price.textContent = `₹${Number(subtotal).toFixed(2)}`;

        details.append(quantity, price);
        row.append(name, details);
        itemsContainer.appendChild(row);
    });

    document.getElementById("budgetStatus").textContent =
        cart.within_budget === false
            ? "Cart exceeds your saved budget"
            : "Cart is within your saved budget";
}

async function refreshCart() {
    if (!getToken()) {
        renderEmptyCart("Create a food profile to view your cart.");
        return;
    }

    try {
        const response = await fetch("/api/cart", {
            headers: {
                ...authHeaders(),
                "Accept": "application/json"
            }
        });

        if (response.status === 401) {
            sessionStorage.removeItem("twiggy_token");
            profileStatus.textContent = "Session expired. Create your profile again.";
            renderEmptyCart("Your session has expired.");
            return;
        }

        if (!response.ok) {
            throw new Error("Could not load cart");
        }

        const cart = await response.json();
        renderCart(cart);

    } catch (error) {
        console.error("Cart refresh failed:", error);
        document.getElementById("budgetStatus").textContent =
            "Unable to load cart";
    }
}

profileForm.addEventListener("submit", createProfile);

chatForm.addEventListener("submit", async event => {
    event.preventDefault();

    const message = messageInput.value.trim();

    if (!message || isSending) {
        return;
    }

    if (!getToken()) {
        addMessage("Please create your food profile before chatting.", "assistant");
        return;
    }

    addMessage(message, "user");
    messageInput.value = "";

    isSending = true;
    sendButton.disabled = true;
    sendButton.textContent = "Sending...";
    toolActivityText.textContent = "Genie is thinking...";

    try {
        const response = await fetch("/api/chat", {
            method: "POST",
            headers: {
                ...authHeaders(),
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                message,
                history: chatHistory
            })
        });

        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.detail || "Chat request failed");
        }

        if (Array.isArray(data.tool_calls) && data.tool_calls.length > 0) {
            const trace = data.tool_calls
                .map(call => `${call.name}: ${call.status}`)
                .join("\n");

            addMessage(`Tool activity:\n${trace}`, "assistant");
        }


        const reply = data.reply || "I could not generate a response.";
        addMessage(reply);
        chatHistory.push(
            { role: "user", content: message },
            { role: "assistant", content: reply }
        );

        // Keep the latest 10 conversation turns.
        chatHistory = chatHistory.slice(-20);
        await refreshCart();

    } catch (error) {
        addMessage(`Sorry, something went wrong: ${error.message}`);
    } finally {
        isSending = false;
        sendButton.disabled = false;
        sendButton.textContent = "Send";
        toolActivityText.textContent = "Ready to help";
        messageInput.focus();
    }
});

refreshCartButton.addEventListener("click", refreshCart);

async function restoreSession() {
    if (!getToken()) {
        renderEmptyCart("Create a food profile to view your cart.");
        return;
    }

    try {
        const response = await fetch("/api/profile/me", {
            headers: authHeaders()
        });

        if (!response.ok) {
            sessionStorage.removeItem("twiggy_token");
            profileStatus.textContent = "Create a food profile to begin.";
            return;
        }

        const profile = await response.json();

        document.getElementById("dietInput").value = profile.diet;
        document.getElementById("allergensInput").value =
            (profile.allergens || []).join(", ");
        document.getElementById("cityInput").value = profile.city;
        document.getElementById("budgetInput").value = profile.budget;

        profileStatus.textContent =
            `Active profile: ${profile.diet}, ${profile.city}, budget ₹${profile.budget}`;

        await refreshCart();

    } catch (error) {
        console.error("Session restore failed:", error);
    }
}

const addressForm = document.getElementById("addressForm");
const addressInput = document.getElementById("addressInput");
const addressStatus = document.getElementById("addressStatus");

addressForm.addEventListener("submit", async event => {
    event.preventDefault();

    if (!getToken()) {
        addressStatus.textContent = "Create your food profile first.";
        return;
    }

    try {
        const response = await fetch("/api/profile/address", {
            method: "PUT",
            headers: {
                ...authHeaders(),
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                delivery_address: addressInput.value.trim()
            })
        });

        const data = await response.json();

        if (!response.ok) {
            throw new Error("Address save failed");
        }

        addressStatus.textContent = data.message;
    } catch (error) {
        addressStatus.textContent = error.message;
    }
});

checkConnection();
restoreSession();
