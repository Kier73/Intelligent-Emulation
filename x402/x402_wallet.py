from typing import Dict, Any, Optional

class AgentWallet:
    """
    A simulated wallet holding compute credits for an Agent.
    """
    def __init__(self, initial_balance: int = 100):
        self.balance = initial_balance
        self.held_tokens = [] # Tokens we've bought but haven't used yet

    def pay(self, gateway, invoice: Dict[str, Any]) -> Optional[str]:
        """
        Evaluate an invoice and pay it if we have enough funds.
        """
        amount = invoice.get("amount", 0)
        invoice_id = invoice.get("id")

        if self.balance >= amount:
            print(f"  [Wallet] Authorized payment of {amount} credits for {invoice_id}. Balance before: {self.balance}")
            self.balance -= amount

            # Execute payment to the gateway
            response = gateway.pay_invoice(invoice_id, amount)
            if response.get("status") == 200:
                token = response.get("token")
                print(f"  [Wallet] Payment successful. Received token. New balance: {self.balance}")
                return token
            else:
                print(f"  [Wallet] Payment failed: {response.get('error')}")
                # Refund
                self.balance += amount
                return None
        else:
            print(f"  [Wallet] Insufficient funds! Balance: {self.balance}, Required: {amount}")
            return None

class X402AgentClient:
    """
    An Agent client that seamlessly handles X402 interactions.
    """
    def __init__(self, gateway, wallet: AgentWallet):
        self.gateway = gateway
        self.wallet = wallet

    def call_capability(self, capability_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        """
        Attempts to call the API. If blocked by 402, attempts to pay and retry.
        """
        print(f"[Agent] Attempting to call '{capability_id}'...")

        # 1. Initial attempt without a token
        response = self.gateway.call(capability_id, payload)

        # 2. Handle 402 Payment Required
        if response.get("status") == 402:
            invoice = response.get("invoice")
            print(f"[Agent] Caught 402 Payment Required. Evaluating invoice...")

            # Decide to pay
            token = self.wallet.pay(self.gateway, invoice)

            if token:
                print(f"[Agent] Retrying call to '{capability_id}' with token...")
                # 3. Retry with token
                response = self.gateway.call(capability_id, payload, token=token)
            else:
                print(f"[Agent] Could not acquire token. Aborting capability call.")

        return response
