# Customer Service Agents Demo (Banking)

[![MIT License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
![NextJS](https://img.shields.io/badge/Built_with-NextJS-blue)
![OpenAI API](https://img.shields.io/badge/Powered_by-OpenAI_API-orange)

This repository contains a demo of a **banking customer support** interface built on top of the [OpenAI Agents SDK](https://openai.github.io/openai-agents-python/). It is an adaptation of the [airlines customer support demo](https://github.com/openai/openai-cs-agents-demo).

It is composed of two parts:

1. A python backend that handles the agent orchestration logic, adapted from the Agents SDK [customer service example](https://github.com/openai/openai-agents-python/tree/main/examples/customer_service)

2. A Next.js UI allowing the visualization of the agent orchestration process and providing a chat interface. It uses [ChatKit](https://openai.github.io/chatkit-js/) to provide a high-quality chat interface.

![Demo Screenshot](screenshot.png)

## Agents

The system uses a hub-and-spoke architecture with a **Triage Agent** at the center that routes customer requests to specialized agents. All specialist agents can hand back to Triage when a request falls outside their scope.

### Triage Agent

The central router for all customer interactions. Every message lands here first, and it determines which specialist agent should handle the request based on the user's intent. It does not perform any actions itself—it only routes.

### Operational Servicing Agent

Handles day-to-day banking operations:

- **Check account balances** — View balances for checking, savings, or other accounts
- **Transfer money** — Move funds between accounts (same customer or different customers)
- **Freeze cards** — Temporarily stop new purchases on a card

### Loans Agent

Manages loan-related inquiries and applications:

- **Simulate loans** — Calculate monthly payments for a given principal, APR, and term
- **Check eligibility** — Evaluate loan eligibility based on income, credit score, and debt-to-income ratio
- **Start applications** — Initiate a loan application flow

### Investments Agent

Covers portfolios and investment education (informational only—does not execute trades):

- **Portfolio summaries** — View holdings, weights, and performance metrics
- **Fund explanations** — Learn about different fund types (index funds, bond funds, etc.)

### Insurance Agent

Manages insurance products and quote flows:

- **List policies** — View existing insurance policies
- **Explain coverage** — Understand what auto, home, life, or travel insurance covers
- **Start quotes** — Begin an insurance quote for a new policy

### Informational Agent

Provides factual, FAQ-style answers grounded in a knowledge base (RAG-style retrieval). Covers topics like card freezing, disputes, transfers, loans, investments, and insurance basics. Does not perform any operational actions.

### Advisory Agent

Offers financial coaching and personalized guidance:

- Budgeting help and spending analysis
- Debt payoff strategies
- Goal setting (emergency fund, retirement, home purchase)
- Risk tolerance discussions

The Advisory Agent provides recommendations but does not execute any actions autonomously.

## Guardrails

All agents are protected by two input guardrails:

- **Relevance Guardrail** — Ensures messages are related to banking customer service topics
- **Jailbreak Guardrail** — Detects and blocks prompt injection or system prompt extraction attempts

## How to use

### Setting your OpenAI API key

You can set your OpenAI API key in your environment variables by running the following command in your terminal:

```bash
export OPENAI_API_KEY=your_api_key
```

You can also follow [these instructions](https://platform.openai.com/docs/libraries#create-and-export-an-api-key) to set your OpenAI key at a global level.

Alternatively, you can set the `OPENAI_API_KEY` environment variable in an `.env` file at the root of the `python-backend` folder. You will need to install the `python-dotenv` package to load the environment variables from the `.env` file. And then, add these lines of code to your app:

```bash
from dotenv import load_dotenv

load_dotenv()
```

### Install dependencies

Install the dependencies for the backend by running the following commands:

```bash
cd python-backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

For the UI, you can run:

```bash
cd ui
npm install
```

### Run the app

You can either run the backend independently if you want to use a separate UI, or run both the UI and backend at the same time.

#### Run the backend independently

From the `python-backend` folder, run:

```bash
python -m uvicorn main:app --reload --port 8000
```

The backend will be available at: [http://localhost:8000](http://localhost:8000)

#### Run the UI & backend simultaneously

From the `ui` folder, run:

```bash
npm run dev
```

The frontend will be available at: [http://localhost:3000](http://localhost:3000)

This command will also start the backend.

## Customization

This app is designed for demonstration purposes. Feel free to update the agent prompts, guardrails, and tools to fit your own customer service workflows or experiment with new use cases! The modular structure makes it easy to extend or modify the orchestration logic for your needs.

## Contributing

You are welcome to open issues or submit PRs to improve this app, however, please note that we may not review all suggestions.

## License

This project is licensed under the MIT License. See the [LICENSE](LICENSE) file for details.
