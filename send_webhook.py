import hashlib, hmac, json, sys, time
import urllib.error, urllib.request

base, order_id, amount = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
SECRET = "whsec_aiopen_r2_test"

def send(body, secret=SECRET, t=None):
    t = t or int(time.time())
    raw = json.dumps(body).encode()
    sig = hmac.new(secret.encode(), f"{t}.".encode() + raw, hashlib.sha256).hexdigest()
    req = urllib.request.Request(base + "/api/payments/webhook", data=raw, headers={
        "Content-Type": "application/json", "X-Signature": f"t={t},v1={sig}"})
    try:
        r = urllib.request.urlopen(req)
        return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()

event = {"id": f"evt_{order_id}_{int(time.time())}", "type": "payment.succeeded",
         "data": {"order_id": order_id, "amount": amount}}
print("1 valid:  ", send(event))
print("2 replay: ", send(event))
print("3 forged: ", send({**event, "id": "evt_fake"}, secret="wrong"))
print("4 too old:", send({**event, "id": "evt_old"}, t=int(time.time()) - 3600))