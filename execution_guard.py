"""Fail-closed operator authorization and process-lifetime workflow allowance."""
import hmac, os, threading

class ExecutionGuard:
    def __init__(self, limit=0):
        if type(limit) is not int or not 0<=limit<=30:
            raise ValueError("Invalid process workflow allowance")
        self.remaining=limit
        self.lock=threading.Lock()
    def check(self, secret, calls, consent):
        expected=os.environ.get("PROREC_OPERATOR_SECRET","")
        if len(expected)<32 or not isinstance(secret,str) or not hmac.compare_digest(secret.encode(),expected.encode()):
            raise ValueError("Operator authorization required")
        if consent is not True:
            raise ValueError("Explicit external processing consent required")
        if type(calls) is not int or not 1<=calls<=30:
            raise ValueError("Invalid workflow reservation")
        with self.lock:
            if calls>self.remaining:
                raise ValueError("Process workflow allowance exhausted")
    def reserve(self, secret, calls, consent):
        self.check(secret,calls,consent)
        with self.lock:
            if calls>self.remaining:
                raise ValueError("Process workflow allowance exhausted")
            self.remaining-=calls
            return self.remaining
    # Reservations are deliberately not refunded: remote outcomes can be unknown.
    # This is NOT a durable account-wide spending cap; restart resets the allowance.
