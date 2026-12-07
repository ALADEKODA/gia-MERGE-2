# Paystack

1. Dashboard -> Settings -> API Keys. Put the **secret key** in the SERVER's `PAYSTACK_SECRET_KEY` (start with `sk_test_...`).
   It never goes in the app.
2. Settings -> API Keys -> **Webhook URL**: `https://your-server/api/pay/webhook`
3. Set `PUBLIC_BASE_URL=https://your-server` (payers are sent to a thank-you page there).
4. Test with Paystack's test card, then switch to the live key.

Flow: student taps Pay -> server creates the checkout link -> the app opens the phone's **default browser**
(`gia/browser.py`, Android Intent; https + paystack.com links only) -> student pays on Paystack's page (card details never touch
your app or server) -> Paystack's signed webhook credits the fees ledger on the server (even if the app is closed) ->
the app confirms and refreshes. A payment can never be applied twice, and a wrong amount is flagged instead of credited.
