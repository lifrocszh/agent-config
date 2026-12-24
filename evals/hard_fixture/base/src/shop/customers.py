from dataclasses import dataclass


@dataclass(frozen=True)
class Customer:
    id: str
    name: str
    group: str = "retail"
    region: str = "west"


def greeting(customer: Customer) -> str:
    return f"Dear {customer.name.strip() or 'customer'},"
