"""Fail-closed operator authorization and process-lifetime workflow allowance."""
import hmac, os, threading

class AllowanceExhausted(ValueError):
    """Authenticated, known local rejection before any new external workflow call."""
    def __init__(self, requested, remaining):
        self.requested=requested
        self.remaining=remaining
        super().__init__("Process workflow allowance exhausted")
    def response(self):
        return {"error":f"AI call allowance is insufficient: {self.requested} requested, {self.remaining} remaining. No AI call was made for this attempt.",
                "code":"allowance_exhausted","requested_calls":self.requested,"remaining_calls":self.remaining,
                "external_calls_made":0}

class ExecutionGuard:
    def __init__(self, limit=0):
        if type(limit) is not int or not 0<=limit<=30:
            raise ValueError("Invalid process workflow allowance")
        self.remaining=limit
        self.lock=threading.Lock()
    def _authorize(self, secret, calls, consent):
        expected=os.environ.get("PROREC_OPERATOR_SECRET","")
        if len(expected)<32 or not isinstance(secret,str) or not hmac.compare_digest(secret.encode(),expected.encode()):
            raise ValueError("Operator authorization required")
        if consent is not True:
            raise ValueError("Explicit external processing consent required")
        if type(calls) is not int or not 1<=calls<=30:
            raise ValueError("Invalid workflow reservation")
    def availability(self, secret, calls, consent):
        """Authenticated read-only snapshot. Never reserves or calls a provider."""
        self._authorize(secret,calls,consent)
        with self.lock:
            return {"requested_calls":calls,"remaining_calls":self.remaining,
                    "fits":calls<=self.remaining,"external_calls_made":0}
    def check(self, secret, calls, consent):
        snapshot=self.availability(secret,calls,consent)
        if not snapshot["fits"]:
            raise AllowanceExhausted(calls,snapshot["remaining_calls"])
    def reserve(self, secret, calls, consent):
        self._authorize(secret,calls,consent)
        with self.lock:
            if calls>self.remaining:
                raise AllowanceExhausted(calls,self.remaining)
            self.remaining-=calls
            return self.remaining
    # Reservations are deliberately not refunded: remote outcomes can be unknown.
    # This is NOT a durable account-wide spending cap; restart resets the allowance.
