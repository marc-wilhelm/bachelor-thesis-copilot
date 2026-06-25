from currency_converter import CurrencyConverter


def fmt(value: float, decimals: int = 4) -> str:
    """Zahl nach deutscher Konvention (Punkt = Tausender, Komma = Dezimaltrenner)"""
    formatted = f"{value:,.{decimals}f}"
    return formatted.replace(",", "X").replace(".", ",").replace("X", ".")

def simulate_cost_per_month(
    token_count: int,
    cost_index: int,
    cost_of_cost_index: float,
    currency: str,
    users: int,
    requests_per_user_per_day: int,
    work_days_per_month: int,
) -> float:
    """Monatliche Token-Gesamtkosten für eine gegebene Token-Zahl pro Anfrage"""
    cost_per_request_usd = round(cost_of_cost_index / cost_index * token_count, 6)
    cost_per_request_converted = round(CurrencyConverter().convert(cost_per_request_usd, "USD", currency), 6)

    total_requests = users * requests_per_user_per_day * work_days_per_month
    total_cost_usd = round(cost_per_request_usd * total_requests, 4)
    total_cost_converted = round(CurrencyConverter().convert(total_cost_usd, "USD", currency), 4)

    print(f"{'Token pro Anfrage:':<34}{fmt(token_count, 0)}")
    print(f"{'Kosten pro Anfrage in USD:':<34}${fmt(cost_per_request_usd, 6)}")
    print(f"{f'Kosten pro Anfrage in {currency}:':<34}{fmt(cost_per_request_converted, 6)} {currency}")
    print("-" * 70)
    print(f"Nutzer: {fmt(users, 0)} | Anfragen/Nutzer/Tag: {fmt(requests_per_user_per_day, 0)} | Arbeitstage/Monat: {fmt(work_days_per_month, 0)}")
    print(f"{'Anfragen pro Monat gesamt:':<34}{fmt(total_requests, 0)}")
    print(f"{'Monatliche Gesamtkosten in USD:':<34}${fmt(total_cost_usd, 4)}")
    print(f"{f'Monatliche Gesamtkosten in {currency}:':<34}{fmt(total_cost_converted, 4)} {currency}")
    print("\nHinweis: Berücksichtigt nur die angegebene Eingabe-Token-Zahl. Die tatsächlichen Kosten liegen höher durch generierten Output, Konversationsverlauf und zusätzlichen Kontext.")
    return total_cost_usd

if __name__ == "__main__":
    simulate_cost_per_month(
        token_count=10000,
        cost_index=1_000_000,
        cost_of_cost_index=2.5,
        currency="EUR",
        users=50,
        requests_per_user_per_day=5,
        work_days_per_month=20,
    )