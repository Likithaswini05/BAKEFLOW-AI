"""Indian Rupee (INR / en-IN) formatting helpers."""

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation


def format_inr(amount: Decimal | int | float | str | None, include_symbol: bool = True) -> str:
    """Format a numeric amount using Indian (en-IN) grouping and ₹ symbol.

    Examples:
        250 -> ₹250.00
        1250 -> ₹1,250.00
        12500 -> ₹12,500.00
        125000 -> ₹1,25,000.00
    """
    if amount is None:
        dec = Decimal("0.00")
    else:
        try:
            dec = Decimal(str(amount))
        except (InvalidOperation, ValueError, TypeError):
            dec = Decimal("0.00")

    quantized = dec.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    is_negative = quantized < 0
    abs_val = abs(quantized)

    int_str, dec_str = f"{abs_val:.2f}".split(".")
    if len(int_str) <= 3:
        grouped = int_str
    else:
        last_three = int_str[-3:]
        remaining = int_str[:-3]
        groups = []
        while len(remaining) > 2:
            groups.append(remaining[-2:])
            remaining = remaining[:-2]
        if remaining:
            groups.append(remaining)
        grouped = f"{','.join(reversed(groups))},{last_three}"

    prefix = "-" if is_negative else ""
    symbol = "₹" if include_symbol else ""
    return f"{prefix}{symbol}{grouped}.{dec_str}"
