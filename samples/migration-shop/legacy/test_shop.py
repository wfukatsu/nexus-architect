"""The only test the legacy shop ever had."""
import shop


def test_hold_days():
    assert shop.HOLD_DAYS == 3
