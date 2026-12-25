"""Payment adapter. It deliberately never marks a payment successful."""
import os
def create_payment_instruction(provider, kind, amount_tzs, phone):
    provider=(provider or "manual").lower()
    if provider=="selcom":
        key=os.getenv("SELCOM_API_KEY")
        return "Selcom adapter not activated: configure merchant credentials and implement signed provider API/webhook. " + ("API key detected." if key else "SELCOM_API_KEY missing.")
    if provider=="azampay":
        key=os.getenv("AZAMPAY_API_KEY")
        return "AzamPay adapter not activated: configure merchant credentials and implement signed provider API/webhook. " + ("API key detected." if key else "AZAMPAY_API_KEY missing.")
    return "Manual verification required. Admin must compare the payment reference against the merchant statement."
