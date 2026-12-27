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