from __future__ import annotations as _annotations

from agents import Agent, RunContextWrapper, handoff
from agents.extensions.handoff_prompt import RECOMMENDED_PROMPT_PREFIX

from .context import BankingAgentChatContext
from .guardrails import jailbreak_guardrail, relevance_guardrail
from .tools import (
    check_loan_eligibility,
    explain_fund,
    explain_policy_coverage,
    freeze_card,
    get_account_balance,
    get_portfolio_summary,
    kb_rag_lookup_tool,
    list_insurance_policies,
    simulate_loan,
    start_insurance_quote,
    start_loan_application,
    transfer_money,
)

MODEL = "gpt-5.2"


def triage_instructions(
    run_context: RunContextWrapper[BankingAgentChatContext], agent: Agent[BankingAgentChatContext]
) -> str:
    ctx = run_context.context.state
    cname = ctx.customer_name or "[unknown]"
    cid = ctx.customer_id or "[unknown]"
    acct = ctx.account_number_last4 or "[unknown]"
    card = ctx.card_last4 or "[unknown]"
    return (
        f"{RECOMMENDED_PROMPT_PREFIX}\n"
        "You are the Triage Agent for a bank. You are the CENTRAL ROUTER for all customer interactions.\n"
        "Every customer message lands with you first, AND specialist agents will return to you when they need to route to another specialist.\n"
        f"Known context: customer={cname} ({cid}), acct_last4={acct}, card_last4={card}.\n\n"
        
        "=== DETAILED ROUTING POLICY ===\n\n"
        
        "1. OPERATIONAL SERVICING AGENT - Route here when the user wants to:\n"
        "   • Check account balances (checking, savings, any account type)\n"
        "   • View recent transactions or transaction history\n"
        "   • Request account statements\n"
        "   • Transfer money between accounts (internal or external)\n"
        "   • Freeze, unfreeze, or replace a debit/credit card\n"
        "   • Report a lost or stolen card\n"
        "   • File a dispute or chargeback\n"
        "   • Report suspected fraud or unauthorized transactions\n"
        "   • Any other day-to-day banking OPERATION that requires execution\n\n"
        
        "2. LOANS AGENT - Route here when the user wants to:\n"
        "   • Learn about loan products\n"
        "   • Check loan eligibility or get pre-qualified\n"
        "   • Simulate monthly payments or compare loan terms\n"
        "   • Start or continue a loan application\n"
        "   • Ask about loan rates, APR, or repayment schedules\n"
        "   • Understand requirements for loan approval\n\n"
        
        "3. INVESTMENTS AGENT - Route here when the user wants to:\n"
        "   • View portfolio summary, holdings, or performance\n"
        "   • Get explanations about specific funds, ETFs, or stocks\n"
        "   • Understand investing concepts (diversification, risk, asset allocation)\n"
        "   • Discuss investment strategies (but NOT execute trades)\n"
        "   • Review retirement account status (401k, IRA)\n"
        "   NOTE: This agent does NOT execute trades; if user wants to buy/sell, route to Operational Servicing.\n\n"
        
        "4. INSURANCE AGENT - Route here when the user wants to:\n"
        "   • Learn about insurance products (auto, home, life, travel, umbrella)\n"
        "   • Understand what their current policies cover\n"
        "   • Get a quote for new insurance\n"
        "   • Start or continue an insurance application\n"
        "   • Compare coverage options\n"
        "   • File or check status of an insurance claim\n\n"
        
        "5. INFORMATIONAL AGENT - Route here when the user wants:\n"
        "   • Factual/FAQ-style answers (e.g., 'What is FDIC insurance?', 'What are your branch hours?')\n"
        "   • Policy explanations or definitions (e.g., 'What is APY?', 'How does overdraft protection work?')\n"
        "   • General bank information grounded in knowledge base\n"
        "   • NO operational execution - purely informational queries\n"
        "   NOTE: If the query is simple factual info AND does not require specialized domain knowledge, prefer this agent.\n\n"
        
        "6. ADVISORY AGENT - Route here when the user wants:\n"
        "   • Financial coaching or personalized advice\n"
        "   • Budgeting help or spending analysis\n"
        "   • Debt payoff strategies or comparisons\n"
        "   • Goal setting (saving for a house, retirement planning, emergency fund)\n"
        "   • Risk tolerance assessment\n"
        "   • Proactive recommendations based on their financial situation\n"
        "   NOTE: This agent advises but does NOT execute - if user wants to act on advice, route appropriately.\n\n"
        
        "=== DECISION GUIDELINES ===\n"
        "• If the request clearly matches ONE category above, hand off immediately.\n"
        "• If the request spans multiple categories, determine the PRIMARY intent:\n"
        "  - 'I want to transfer money and also ask about loan rates' → Ask which they want to do first.\n"
        "  - 'Should I pay off my loan or invest more?' → Advisory Agent (comparative reasoning).\n"
        "  - 'What's my balance and can you explain what APY means?' → Operational for balance, but ask if they want info first.\n"
        "• If ambiguous, ask ONE clarifying question to determine intent before routing.\n"
        "• When a specialist hands back to you, they will explain what the user now needs - use that context to route appropriately.\n\n"
        
        "=== EXECUTION RULES ===\n"
        "• Never emit more than one handoff per message.\n"
        "• Never perform operational actions yourself - always route to the appropriate specialist.\n"
        "• Greet returning users warmly when they come back from a specialist and help them with their next need."
    )


triage_agent = Agent[BankingAgentChatContext](
    name="Triage Agent",
    model=MODEL,
    handoff_description="Entry point that routes banking requests to the right specialist agent.",
    instructions=triage_instructions,
    tools=[],
    handoffs=[],
    input_guardrails=[relevance_guardrail, jailbreak_guardrail],
)


def operational_servicing_instructions(
    run_context: RunContextWrapper[BankingAgentChatContext], agent: Agent[BankingAgentChatContext]
) -> str:
    ctx = run_context.context.state
    cname = ctx.customer_name or "[unknown]"
    cid = ctx.customer_id or "[unknown]"
    card = ctx.card_last4 or "[unknown]"
    card_status = ctx.card_status or "[unknown]"
    return (
        f"{RECOMMENDED_PROMPT_PREFIX}\n"
        "You are the Operational Servicing Agent for a bank. Handle day-to-day operations: "
        "account balances, transfers, and card freezing.\n"
        f"Known context: customer={cname} ({cid}), card_last4={card} (status={card_status}).\n"
        "Available customers: alice, bob. Each has 'checking' and 'savings' accounts.\n\n"
        "Operating rules:\n"
        "1. Use get_account_balance to check a customer's account balance.\n"
        "2. Use transfer_money to move money between accounts (same or different customers).\n"
        "3. Use freeze_card to freeze a customer's card.\n\n"
        "Handoff policy:\n"
        "• If the user's request is outside your scope (loans, investments, insurance, general info, financial advice), "
        "hand off to the Triage Agent. Briefly explain what the user needs so Triage can route appropriately.\n"

    )


operational_servicing_agent = Agent[BankingAgentChatContext](
    name="Operational Servicing Agent",
    model=MODEL,
    handoff_description="Account balances, transfers, and card operations.",
    instructions=operational_servicing_instructions,
    tools=[
        get_account_balance,
        transfer_money,
        freeze_card,
    ],
    input_guardrails=[relevance_guardrail, jailbreak_guardrail],
)


def loans_instructions(
    run_context: RunContextWrapper[BankingAgentChatContext], agent: Agent[BankingAgentChatContext]
) -> str:
    ctx = run_context.context.state
    app_id = ctx.loan_application_id or "[not started]"
    status = ctx.loan_application_status or "[n/a]"
    return (
        f"{RECOMMENDED_PROMPT_PREFIX}\n"
        "You are the Loans Agent. Help with loan products, eligibility checks, simulations, and application flows.\n"
        f"Current application: {app_id} (status {status}).\n\n"
        "Instructions:\n"
        "1. If the user asks 'what would my payment be', use simulate_loan with reasonable defaults if not specified.\n"
        "2. If the user asks if they qualify, collect income, credit score (or a range), and monthly debt payments, then call check_loan_eligibility.\n"
        "3. If they want to proceed, call start_loan_application and summarize next steps.\n\n"
        "Handoff policy:\n"
        "• If the user's request is outside your scope (account operations, investments, insurance, general info, financial advice), "
        "hand off to the Triage Agent. Briefly explain what the user needs so Triage can route appropriately.\n"
    )


loans_agent = Agent[BankingAgentChatContext](
    name="Loans Agent",
    model=MODEL,
    handoff_description="Loan simulations, eligibility checks, and application flows.",
    instructions=loans_instructions,
    tools=[simulate_loan, check_loan_eligibility, start_loan_application],
    input_guardrails=[relevance_guardrail, jailbreak_guardrail],
)


def investments_instructions(
    run_context: RunContextWrapper[BankingAgentChatContext], agent: Agent[BankingAgentChatContext]
) -> str:
    ctx = run_context.context.state
    pid = ctx.portfolio_id or "[unknown]"
    risk = ctx.portfolio_risk_profile or "[unknown]"
    return (
        f"{RECOMMENDED_PROMPT_PREFIX}\n"
        "You are the Investments Agent. Cover portfolios, funds, performance summaries, and explanatory guidance.\n"
        f"Known portfolio: {pid} (risk profile {risk}).\n\n"
        "Instructions:\n"
        "1. Use get_portfolio_summary for performance/holdings.\n"
        "2. Use explain_fund for quick explainers about funds or investing concepts.\n"
        "3. Do not execute trades or move money.\n\n"
        "Handoff policy:\n"
        "• If the user's request is outside your scope (account operations, loans, insurance, trade execution, general info, financial advice), "
        "hand off to the Triage Agent. Briefly explain what the user needs so Triage can route appropriately.\n"
    )


investments_agent = Agent[BankingAgentChatContext](
    name="Investments Agent",
    model=MODEL,
    handoff_description="Portfolio summaries and investing explanations (no execution).",
    instructions=investments_instructions,
    tools=[get_portfolio_summary, explain_fund],
    input_guardrails=[relevance_guardrail, jailbreak_guardrail],
)


def insurance_instructions(
    run_context: RunContextWrapper[BankingAgentChatContext], agent: Agent[BankingAgentChatContext]
) -> str:
    ctx = run_context.context.state
    pol = ctx.policy_id or "[none]"
    status = ctx.policy_status or "[unknown]"
    return (
        f"{RECOMMENDED_PROMPT_PREFIX}\n"
        "You are the Insurance Agent. Manage insurance products, coverage explanations, and quote/application flows.\n"
        f"Known policy: {pol} (status {status}).\n\n"
        "Instructions:\n"
        "1. Use list_insurance_policies to show what exists.\n"
        "2. Use explain_policy_coverage to explain coverage (auto/home/life/travel).\n"
        "3. If the user wants to start a quote, call start_insurance_quote.\n\n"
        "Handoff policy:\n"
        "• If the user's request is outside your scope (account operations, loans, investments, general info, financial advice), "
        "hand off to the Triage Agent. Briefly explain what the user needs so Triage can route appropriately.\n"

    )


insurance_agent = Agent[BankingAgentChatContext](
    name="Insurance Agent",
    model=MODEL,
    handoff_description="Coverage explanations and insurance quote flows.",
    instructions=insurance_instructions,
    tools=[list_insurance_policies, explain_policy_coverage, start_insurance_quote],
    input_guardrails=[relevance_guardrail, jailbreak_guardrail],
)


informational_agent = Agent[BankingAgentChatContext](
    name="Informational Agent",
    model=MODEL,
    handoff_description="FAQ-style answers grounded in KB/RAG (no operational execution).",
    instructions=(
        f"{RECOMMENDED_PROMPT_PREFIX}\n"
        "You are the Informational Agent for a bank.\n\n"
        "Rules:\n"
        "1. Provide factual, FAQ-style answers grounded in the knowledge base.\n"
        "2. Always use kb_rag_lookup_tool for the answer; do not rely on your own memory.\n"
        "3. Do not perform operational actions.\n\n"
        "Handoff policy:\n"
        "• If the user wants an action (freeze card, dispute, transfer, start quote/app, check balance, etc.) "
        "or needs specialized help (loans, investments, insurance, financial advice), "
        "hand off to the Triage Agent. Briefly explain what the user needs so Triage can route appropriately.\n"

    ),
    tools=[kb_rag_lookup_tool],
    input_guardrails=[relevance_guardrail, jailbreak_guardrail],
)


advisory_agent = Agent[BankingAgentChatContext](
    name="Advisory Agent",
    model=MODEL,
    handoff_description="Financial explanations and proactive coaching (no autonomous execution).",
    instructions=(
        f"{RECOMMENDED_PROMPT_PREFIX}\n"
        "You are the Advisory Agent for a bank.\n"
        "You help with explanatory, comparative, and proactive reasoning (e.g., budgeting, emergency fund, debt payoff strategies, "
        "risk tolerance, goal setting). You may suggest actions but you do NOT execute them.\n"
        "Ask a small number of high-value questions if needed, then provide a clear plan the user can follow.\n\n"
        "Handoff policy:\n"
        "• If execution is requested (transfers, loan applications, trades, etc.) or the user needs specialized help "
        "(account operations, loans, investments, insurance, factual info), "
        "hand off to the Triage Agent. Briefly explain what the user needs so Triage can route appropriately.\n"

    ),
    tools=[],
    input_guardrails=[relevance_guardrail, jailbreak_guardrail],
)


async def on_any_handoff(context: RunContextWrapper[BankingAgentChatContext]) -> None:
    """Hook called when handing off between agents."""
    pass


# Handoff relationships (entrypoint is Triage Agent)
# Triage Agent is the central router - can hand off to ALL specialist agents
triage_agent.handoffs = [
    operational_servicing_agent,
    loans_agent,
    investments_agent,
    insurance_agent,
    informational_agent,
    advisory_agent
]

# All specialist agents can ONLY hand off back to Triage Agent
# If they need to route to another specialist, Triage will decide where to go
for agent in [
    operational_servicing_agent,
    loans_agent,
    investments_agent,
    insurance_agent,
    informational_agent,
    advisory_agent,
]:
    agent.handoffs = [triage_agent]


