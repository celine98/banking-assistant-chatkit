from __future__ import annotations as _annotations

# Simple demo data: customers with accounts and cards
# Balances are stored as floats for easy arithmetic
CUSTOMERS: dict[str, dict] = {
    "alice": {
        "name": "Alice Smith",
        "accounts": {
            "checking": {"balance": 5000.00, "type": "Checking"},
            "savings": {"balance": 12000.00, "type": "Savings"},
        },
        "card": {"last4": "1234", "status": "active"},
    },
    "bob": {
        "name": "Bob Johnson",
        "accounts": {
            "checking": {"balance": 3200.00, "type": "Checking"},
            "savings": {"balance": 8500.00, "type": "Savings"},
        },
        "card": {"last4": "5678", "status": "active"},
    },
}


def get_customer(customer_id: str) -> dict | None:
    """Get a customer by ID (case-insensitive)."""
    return CUSTOMERS.get(customer_id.lower())


