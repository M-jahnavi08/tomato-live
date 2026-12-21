# (from, to): who is allowed to do it
RULES = {
    ("PLACED", "ACCEPTED"): {"restaurant"},
    ("ACCEPTED", "READY"): {"restaurant"},
    ("READY", "PICKED_UP"): {"rider"},
    ("PICKED_UP", "DELIVERED"): {"rider"},
    ("PLACED", "CANCELLED"): {"customer", "restaurant", "admin"},
    ("ACCEPTED", "CANCELLED"): {"restaurant", "admin"},
}

def check(current, new, role, paid):
    if (current, new) not in RULES:
        raise ValueError("ILLEGAL_TRANSITION")
    if role not in RULES[(current, new)]:
        raise ValueError("FORBIDDEN")
    if new == "ACCEPTED" and not paid:
        raise ValueError("PAYMENT_REQUIRED")