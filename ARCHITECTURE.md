# Twiggy Genie — Architecture

## Overview
Twiggy Genie is an AI-powered food ordering assistant that helps users discover food, manage carts and place orders with explicit confirmation.

## Components
- Frontend: Chat interface for user interactions.
- AI Agent: Gemini processes user requests and selects appropriate tools.
- MCP Server: Exposes restaurant, menu, cart and order tools.
- FastAPI Backend: Handles business logic, dietary restrictions, budgets and order validation.
- SQLite: Stores user profiles, carts, orders and confirmations.

## Request Flow
User → Frontend → Gemini Agent → MCP Tools → Backend → SQLite

## Order Safety
- Dietary restrictions are validated by the backend.
- Users must preview orders before placement.
- Explicit confirmation is required to place an order.
- Duplicate order placement is blocked.
- Orders can be tracked and cancelled.

## Deployment
The application is deployed on Render.

## Data Model
SQLite stores the following entities:
- Users: User profiles and preferences.
- Carts: User shopping carts.
- Cart Items: Selected dishes and quantities.
- Orders: Placed orders and their status.
- Order Items: Individual dishes included in an order.
- Order Confirmations: Preview and confirmation records used to validate order placement.

## Budget Validation
- The backend checks the user's budget before allowing cart additions.
- Orders exceeding the configured budget are blocked.

## Design Trade-offs
- SQLite keeps the application lightweight and simple to deploy.
- MCP provides a structured interface between the AI agent and backend tools.
- Backend validation ensures dietary restrictions and order safety do not depend solely on the AI model.
- Gemini enables natural-language interactions but depends on external API availability.