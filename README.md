# Twiggy Genie

An AI-powered food ordering assistant built for India AI Open Round 2.

**Live Demo:** https://twiggygenie-zyym.onrender.com

## Features

- Restaurant search and menu browsing
- Vegetarian, Jain and eggetarian preferences
- Allergen restrictions and budget-aware ordering
- Cart management
- Order preview and explicit confirmation
- Additional confirmation for orders above ₹2,000
- Order placement, tracking and cancellation

## Tech Stack

- Python 3.14.2
- FastAPI and SQLAlchemy
- SQLite
- Gemini API
- MCP
- HTML, CSS and JavaScript

## Local Setup

### 1. Create and activate a virtual environment

Run from the project root on Windows CMD:

```cmd
python -m venv venv
venv\Scripts\activate
```

### 2. Install dependencies

```cmd
python -m pip install -r requirements.txt
```

### 3. Configure Gemini

Copy `.env.example` to `.env`:

```cmd
copy .env.example .env
```

Open `.env` and replace the placeholder with your own Gemini API key. Do not commit `.env` to GitHub.

### 4. Initialize the database

```cmd
python -m backend.init_db
```

### 5. Start the application

```cmd
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000 in your browser.

## Project Structure

- `agent/` - Gemini agent, MCP client and agent tests
- `backend/` - FastAPI application, database models and initialization
- `dataset/` - Restaurant, dish and intent datasets
- `frontend/` - HTML, CSS and JavaScript interface
- `mcp_server/` - MCP tools for food ordering
- `evaluations/` - Evaluation scripts, results and test evidence
- `requirements.txt` - Python dependencies
- `.env.example` - Environment variable template

## Evaluation Summary

- Dataset: 120 restaurants, 3,000 dishes and 40 intents.
- Original validation results: 4 CHECKS_PASS, 34 MANUAL_REVIEW and 2 FAIL.
- Separate egg-allergen retests were performed for intents 26 and 33. The original validation results are preserved.
- In the order safety test, a ₹2,058 order was blocked without additional explicit confirmation.

### Evaluation Files

- `evaluations/intent_results.jsonl` - Original intent evaluation results
- `evaluations/validation_report.jsonl` - Original validation report
- `evaluations/retest_egg.py` and `evaluations/retest_egg_mumbai.py` - Separate egg-allergen retest scripts
- `evaluations/order_safety_result.txt` - Order safety test output with the confirmation ID redacted

## Feature Status

- Restaurant search and menu browsing: Implemented
- Dietary preferences and allergen validation: Implemented
- Budget validation: Implemented
- Cart management: Implemented
- Order preview and explicit confirmation: Implemented
- Order tracking and cancellation: Implemented

## AI Usage Log

- Gemini API powers the application's conversational AI agent.
- ChatGPT was used for development assistance, debugging and documentation.
- Backend validation enforces dietary restrictions, budgets and order confirmation independently of the AI agent.
- Evaluation results and separate retests are preserved in the `evaluations/` directory.