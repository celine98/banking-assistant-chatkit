from __future__ import annotations as _annotations

import math
import random
import re

from agents import RunContextWrapper, function_tool
from chatkit.types import ProgressUpdateEvent

from .context import BankingAgentChatContext
from .demo_data import get_customer


def _tokenize(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", (text or "").lower()) if len(t) >= 2}


def _score_overlap(query: str, doc: str) -> float:
    q = _tokenize(query)
    d = _tokenize(doc)
    if not q or not d:
        return 0.0
    inter = len(q & d)
    return inter / math.sqrt(len(q) * len(d))


# --- Informational KB (tiny demo RAG) -----------------------------------------
KB_DOCS: list[dict[str, str]] = [
    {
        "id": "kb_cards_001",
        "title": "Debit & credit cards: freezing, replacement, and travel notices",
        "body": (
            "You can temporarily freeze your card to stop new purchases. Existing recurring bills may still go through. "
            "If your card is lost or stolen, request a replacement. For fraud, freeze first, then dispute transactions. "
            "For travel, ensure your contact details are up to date; some regions may require additional verification."
        ),
    },
    {
        "id": "kb_disputes_001",
        "title": "Transaction disputes (chargebacks) basics",
        "body": (
            "Disputes are for unauthorized or incorrect card transactions. Provide the merchant name, date, and amount. "
            "We may issue a provisional credit while investigating depending on eligibility. Resolution times vary by network."
        ),
    },
    {
        "id": "kb_transfers_001",
        "title": "Transfers: internal, external, and limits",
        "body": (
            "Transfers can be immediate or scheduled. External transfers may take 1-3 business days. "
            "Some transfers require step-up verification. Limits depend on account type and risk review."
        ),
    },
    {
        "id": "kb_loans_001",
        "title": "Loans: eligibility, APR, and pre-qualification",
        "body": (
            "Eligibility commonly considers income, credit history, debt-to-income ratio, and recent delinquencies. "
            "Pre-qualification may use a soft credit check. APR and terms depend on risk and product availability."
        ),
    },
    {
        "id": "kb_investing_001",
        "title": "Investing basics: portfolios, funds, and risk",
        "body": (
            "A portfolio can include funds and stocks. Risk profiles (conservative/balanced/growth) target different volatility. "
            "Past performance does not guarantee future results. Diversification helps manage risk but does not eliminate it."
        ),
    },
    {
        "id": "kb_insurance_001",
        "title": "Insurance basics: coverage, deductibles, and premiums",
        "body": (
            "Coverage describes what events are protected. A deductible is what you pay before coverage applies. "
            "Premiums are periodic payments to keep a policy active. Exclusions and waiting periods may apply."
        ),
    },
]


@function_tool(
    name_override="kb_rag_lookup_tool",
    description_override="Answer banking FAQs using a tiny demo KB (RAG-style retrieval).",
)
async def kb_rag_lookup_tool(question: str) -> str:
    """Retrieve the most relevant KB snippets and return a grounded answer."""
    scored = sorted(
        ((d, _score_overlap(question, f"{d['title']}\n{d['body']}")) for d in KB_DOCS),
        key=lambda x: x[1],
        reverse=True,
    )
    top = [(d, s) for (d, s) in scored if s > 0][:3]
    if not top:
        return (
            "I couldn't find an exact match in the demo knowledge base. "
            "Try asking about cards (freeze/replace), disputes, transfers, loans, investments, or insurance."
        )
    sources = "\n".join([f"- {d['id']}: {d['title']}" for d, _ in top])
    # Keep the “answer” compact and explicitly grounded to retrieved docs.
    key_points: list[str] = []
    for d, _ in top:
        key_points.append(d["body"])
    answer = " ".join(key_points)
    return f"{answer}\n\nSources:\n{sources}"


# --- Operational servicing tools ----------------------------------------------
@function_tool(
    name_override="get_account_balance",
    description_override="Get the balance for a specific account of a customer.",
)
async def get_account_balance(
    context: RunContextWrapper[BankingAgentChatContext],
    customer_id: str,
    account_id: str,
) -> str:
    """Get the balance for a customer's account (checking, savings, etc.)."""
    await context.context.stream(ProgressUpdateEvent(text="Fetching account balance..."))
    
    customer = get_customer(customer_id)
    if not customer:
        return f"Customer '{customer_id}' not found."
    
    account = customer["accounts"].get(account_id.lower())
    if not account:
        available = ", ".join(customer["accounts"].keys())
        return f"Account '{account_id}' not found for {customer['name']}. Available accounts: {available}."
    
    await context.context.stream(ProgressUpdateEvent(text="Balance retrieved"))
    return f"{customer['name']}'s {account['type']} account ({account_id}): ${account['balance']:,.2f}"


@function_tool(
    name_override="transfer_money",
    description_override="Transfer money between accounts. Can be within same customer or between different customers.",
)
async def transfer_money(
    context: RunContextWrapper[BankingAgentChatContext],
    from_customer_id: str,
    from_account_id: str,
    to_customer_id: str,
    to_account_id: str,
    amount: float,
) -> str:
    """Transfer money between accounts (same customer or different customers)."""
    await context.context.stream(ProgressUpdateEvent(text="Processing transfer..."))
    
    if amount <= 0:
        return "Transfer amount must be positive."
    
    # Get source customer and account
    from_customer = get_customer(from_customer_id)
    if not from_customer:
        return f"Source customer '{from_customer_id}' not found."
    
    from_account = from_customer["accounts"].get(from_account_id.lower())
    if not from_account:
        return f"Source account '{from_account_id}' not found for {from_customer['name']}."
    
    # Get destination customer and account
    to_customer = get_customer(to_customer_id)
    if not to_customer:
        return f"Destination customer '{to_customer_id}' not found."
    
    to_account = to_customer["accounts"].get(to_account_id.lower())
    if not to_account:
        return f"Destination account '{to_account_id}' not found for {to_customer['name']}."
    
    # Check sufficient funds
    if from_account["balance"] < amount:
        return f"Insufficient funds. Available balance: ${from_account['balance']:,.2f}"
    
    # Perform transfer
    from_account["balance"] -= amount
    to_account["balance"] += amount
    
    await context.context.stream(ProgressUpdateEvent(text="Transfer complete"))
    
    if from_customer_id.lower() == to_customer_id.lower():
        return (
            f"Transferred ${amount:,.2f} from {from_account_id} to {to_account_id} "
            f"for {from_customer['name']}.\n"
            f"New balances: {from_account_id}=${from_account['balance']:,.2f}, "
            f"{to_account_id}=${to_account['balance']:,.2f}"
        )
    else:
        return (
            f"Transferred ${amount:,.2f} from {from_customer['name']}'s {from_account_id} "
            f"to {to_customer['name']}'s {to_account_id}.\n"
            f"New balance for {from_customer['name']}'s {from_account_id}: ${from_account['balance']:,.2f}"
        )


@function_tool(
    name_override="freeze_card",
    description_override="Freeze a customer's card to stop new purchases.",
)
async def freeze_card(
    context: RunContextWrapper[BankingAgentChatContext],
    customer_id: str,
) -> str:
    """Freeze a customer's card."""
    await context.context.stream(ProgressUpdateEvent(text="Freezing card..."))
    
    customer = get_customer(customer_id)
    if not customer:
        return f"Customer '{customer_id}' not found."
    
    card = customer["card"]
    if card["status"] == "frozen":
        return f"Card ending in {card['last4']} for {customer['name']} is already frozen."
    
    card["status"] = "frozen"
    
    await context.context.stream(ProgressUpdateEvent(text="Card frozen"))
    return f"Card ending in {card['last4']} for {customer['name']} has been frozen."


# --- Loans tools ---------------------------------------------------------------
@function_tool(
    name_override="simulate_loan",
    description_override="Simulate a fixed-rate installment loan payment (demo).",
)
async def simulate_loan(
    principal_amount: float,
    apr_percent: float,
    term_months: int,
) -> str:
    if principal_amount <= 0 or term_months <= 0 or apr_percent < 0:
        return "Invalid inputs. Provide principal_amount>0, term_months>0, apr_percent>=0."
    r = (apr_percent / 100.0) / 12.0
    if r == 0:
        payment = principal_amount / term_months
    else:
        payment = principal_amount * (r * (1 + r) ** term_months) / ((1 + r) ** term_months - 1)
    total_paid = payment * term_months
    total_interest = total_paid - principal_amount
    return (
        f"Loan simulation (demo): principal ${principal_amount:,.2f}, APR {apr_percent:.2f}%, term {term_months} months.\n"
        f"Estimated monthly payment: ${payment:,.2f}\n"
        f"Estimated total paid: ${total_paid:,.2f} (interest: ${total_interest:,.2f})"
    )


@function_tool(
    name_override="check_loan_eligibility",
    description_override="Run a simple, demo eligibility check for a personal loan.",
)
async def check_loan_eligibility(
    context: RunContextWrapper[BankingAgentChatContext],
    annual_income: float,
    credit_score: int,
    monthly_debt_payments: float = 0.0,
) -> str:
    if annual_income <= 0 or credit_score <= 0:
        return "Invalid inputs. Provide annual_income>0 and a credit_score>0."
    monthly_income = annual_income / 12.0
    dti = (monthly_debt_payments / monthly_income) if monthly_income else 1.0
    flags = context.context.state.risk_flags or []
    # Simple heuristics
    eligible = credit_score >= 660 and dti <= 0.45 and "possible_card_compromise" not in flags
    max_amount = 0.0
    if eligible:
        max_amount = min(50000.0, annual_income * 0.5)
    return (
        "Loan eligibility (demo):\n"
        f"- credit_score: {credit_score}\n"
        f"- estimated DTI: {dti:.2f}\n"
        f"- eligible: {eligible}\n"
        f"- estimated max principal: ${max_amount:,.2f}"
    )


@function_tool(
    name_override="start_loan_application",
    description_override="Start a loan application flow (demo).",
)
async def start_loan_application(
    context: RunContextWrapper[BankingAgentChatContext],
    product: str = "Personal Loan",
    requested_amount: float | None = None,
) -> str:
    await context.context.stream(ProgressUpdateEvent(text="Starting loan application..."))
    ctx = context.context.state
    app_id = ctx.loan_application_id or f"APP-{random.randint(10000, 99999)}"
    ctx.loan_application_id = app_id
    ctx.loan_application_status = "started"
    await context.context.stream(ProgressUpdateEvent(text=f"Loan application {app_id} started"))
    amt = f"${requested_amount:,.2f}" if isinstance(requested_amount, (int, float)) else "unspecified"
    return (
        f"Started {product} application (demo): id {app_id}, requested_amount {amt}. "
        f"Status: {ctx.loan_application_status}."
    )


# --- Investments tools ---------------------------------------------------------
@function_tool(
    name_override="get_portfolio_summary",
    description_override="Get a portfolio performance & holdings summary (demo).",
)
async def get_portfolio_summary(context: RunContextWrapper[BankingAgentChatContext]) -> str:
    await context.context.stream(ProgressUpdateEvent(text="Fetching portfolio summary..."))
    ctx = context.context.state
    pid = ctx.portfolio_id or "PORT-UNKNOWN"
    risk = ctx.portfolio_risk_profile or "Balanced"

    # Demo holdings
    holdings = [
        {"name": "US Equity Index Fund", "ticker": "UIX", "weight": "45%", "ytd": "+12.4%"},
        {"name": "International Equity Fund", "ticker": "IEX", "weight": "20%", "ytd": "+8.1%"},
        {"name": "Bond Fund", "ticker": "BND", "weight": "30%", "ytd": "+3.2%"},
        {"name": "Cash", "ticker": "CASH", "weight": "5%", "ytd": "+0.0%"},
    ]
    perf = {"1m": "+1.1%", "ytd": "+8.7%", "1y": "+10.2%"}
    lines = [f"Portfolio {pid} (risk profile: {risk})", f"Performance: 1m {perf['1m']} | YTD {perf['ytd']} | 1y {perf['1y']}"]
    lines.append("Holdings:")
    for h in holdings:
        lines.append(f"- {h['name']} ({h['ticker']}): weight {h['weight']} | YTD {h['ytd']}")
    lines.append("Note: demo values; past performance does not guarantee future results.")
    await context.context.stream(ProgressUpdateEvent(text="Portfolio summary ready"))
    return "\n".join(lines)


@function_tool(
    name_override="explain_fund",
    description_override="Explain an investment fund or concept (demo, informational).",
)
async def explain_fund(query: str) -> str:
    q = (query or "").lower()
    if "bond" in q:
        return (
            "Bond funds hold a diversified basket of bonds. They typically have lower volatility than equities, "
            "but are sensitive to interest-rate changes. Rising rates can reduce bond prices in the short term."
        )
    if "index" in q:
        return (
            "Index funds aim to track a market index (like a broad US equity index). "
            "They usually have lower fees and broad diversification, but still carry market risk."
        )
    return (
        "In general, funds pool investor money to buy a diversified set of assets. "
        "Key dimensions include fees, diversification, strategy, and risk level."
    )


# --- Insurance tools -----------------------------------------------------------
@function_tool(
    name_override="list_insurance_policies",
    description_override="List the customer's insurance policies (demo).",
)
async def list_insurance_policies(context: RunContextWrapper[BankingAgentChatContext]) -> str:
    ctx = context.context.state
    if not ctx.policy_id:
        return "No insurance policies found for this customer in the demo dataset."
    return f"Policies:\n- {ctx.policy_id} — status: {ctx.policy_status or 'unknown'}"


@function_tool(
    name_override="explain_policy_coverage",
    description_override="Explain coverage basics for a policy (demo).",
)
async def explain_policy_coverage(policy_type: str = "Home") -> str:
    pt = (policy_type or "").lower()
    if "auto" in pt:
        return (
            "Auto insurance commonly includes liability (injury/property), collision, comprehensive, and uninsured motorist. "
            "Your deductible applies to collision/comprehensive claims; liability typically does not have a deductible."
        )
    if "life" in pt:
        return (
            "Life insurance pays a benefit to beneficiaries if the insured person passes away while coverage is active. "
            "Term life covers a period; permanent life can include cash value components."
        )
    if "travel" in pt:
        return (
            "Travel insurance commonly covers trip cancellation/interruption, medical emergencies abroad, and baggage delay. "
            "Coverage depends on plan and may exclude pre-existing conditions."
        )
    return (
        "Home insurance commonly covers dwelling, personal property, liability, and additional living expenses for covered events. "
        "Coverage exclusions and deductibles apply."
    )


@function_tool(
    name_override="start_insurance_quote",
    description_override="Start an insurance quote flow (demo).",
)
async def start_insurance_quote(
    context: RunContextWrapper[BankingAgentChatContext],
    policy_type: str = "Home",
) -> str:
    await context.context.stream(ProgressUpdateEvent(text="Starting insurance quote..."))
    ctx = context.context.state
    quote_id = f"QUO-{random.randint(10000, 99999)}"
    ctx.policy_id = ctx.policy_id or quote_id
    ctx.policy_status = "quote_started"
    await context.context.stream(ProgressUpdateEvent(text=f"Quote {quote_id} started"))
    return f"Started {policy_type} insurance quote (demo): quote id {quote_id}. Status: {ctx.policy_status}."


