from __future__ import annotations as _annotations

from chatkit.agents import AgentContext
from pydantic import BaseModel


class BankingAgentContext(BaseModel):
    """
    Context for banking customer support agents.

    This is a demo context with Alice Smith pre-loaded. In a real system this
    would be loaded from your banking core / CRM / card processor / portfolio system.
    """

    # Identity / profile
    customer_name: str | None = None
    customer_id: str | None = None

    # Accounts
    selected_account_id: str | None = None
    accounts: list[dict[str, str]] | None = None  # internal snapshot (not surfaced to UI)
    account_number_last4: str | None = None  # safe-to-display

    # Cards
    card_last4: str | None = None
    card_status: str | None = None  # e.g. active/frozen/replaced
    dispute_case_id: str | None = None
    dispute_status: str | None = None  # e.g. opened/submitted/closed

    # Loans
    loan_application_id: str | None = None
    loan_application_status: str | None = None

    # Investments
    portfolio_id: str | None = None
    portfolio_risk_profile: str | None = None

    # Insurance
    policy_id: str | None = None
    policy_status: str | None = None

    # Internal-only fields
    scenario: str | None = None
    recent_transactions: list[dict[str, str]] | None = None  # internal only
    risk_flags: list[str] | None = None  # internal only


class BankingAgentChatContext(AgentContext[dict]):
    """
    AgentContext wrapper used during ChatKit runs.
    Holds the persisted BankingAgentContext in `state`.
    """

    state: BankingAgentContext


def create_initial_context() -> BankingAgentContext:
    """Factory for a new BankingAgentContext with Alice's data pre-loaded."""
    return BankingAgentContext(
        customer_name="Alice Smith",
        customer_id="alice",
        account_number_last4="1234",
        card_last4="1234",
        card_status="active",
    )


def public_context(ctx: BankingAgentContext) -> dict:
    """
    Return a filtered view of the context for UI display.

    Hides internal fields like account snapshots and transaction lists.
    """
    data = ctx.model_dump()
    hidden_keys = {
        "accounts",
        "recent_transactions",
        "scenario",
        "risk_flags",
    }
    for key in list(data.keys()):
        if key in hidden_keys:
            data.pop(key, None)
    return data


