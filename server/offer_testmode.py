"""Build the CAP V7 offer in Stripe test mode only, without changing production."""
from urllib.parse import quote

async def first_month_discount(billing, customer):
    if billing.live:
        raise RuntimeError("Cette préparation est réservée au mode test.")
    # Keep one persistent customer per verified member, including after cancellation.
    invoices = await billing.stripe("GET", "invoices", {"customer": customer, "status": "paid", "limit": "1"})
    if invoices["data"]:
        return {}
    coupon = await billing.stripe("GET", "coupons/" + quote(billing.discovery_coupon, safe=""))
    if not (coupon.get("valid") and coupon.get("livemode") is False
            and coupon.get("currency") == "eur" and coupon.get("amount_off") == 1000
            and coupon.get("duration") == "once" and not coupon.get("applies_to")):
        raise RuntimeError("La remise de test doit être de 10 EUR sur la première facture.")
    return {"discounts[0][coupon]": coupon["id"]}
