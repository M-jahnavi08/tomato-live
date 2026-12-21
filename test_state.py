import pytest
from state import check

def test_paid_order_can_be_accepted():
    check("PLACED", "ACCEPTED", "restaurant", paid=True)

@pytest.mark.parametrize("current,new,role,paid", [
    ("PLACED", "DELIVERED", "rider", True),
    ("PLACED", "ACCEPTED", "restaurant", False),
    ("READY", "PICKED_UP", "customer", True),
])
def test_bad_moves_are_blocked(current, new, role, paid):
    with pytest.raises(ValueError):
        check(current, new, role, paid)