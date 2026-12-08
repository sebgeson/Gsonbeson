from decimal import Decimal

def shipping_quote(subtotal, base_fee, free_threshold=None):
    """Apply a verified shipping policy for the selected destination/method."""
    if subtotal is None or not subtotal.is_finite() or subtotal < 0:
        return None
    if free_threshold is not None:
        if not free_threshold.is_finite() or free_threshold < 0:
            return None
        if subtotal >= free_threshold:
            return Decimal(0)
    if base_fee is None or not base_fee.is_finite() or base_fee < 0:
        return None
    return base_fee
