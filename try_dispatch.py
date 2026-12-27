import hashlib, hmac, json, sys, time
import urllib.error, urllib.request

BASE = sys.argv[1].rstrip("/")
SECRET = "whsec_aiopen_r2_test"
LAT, LNG = 17.38, 78.48

def call(method, path, body=None, token=None, headers=None):
    data = json.dumps(body).encode() if body is not None else None
    h = {"Content-Type": "application/json", **(headers or {})}
    if token:
        h["Authorization"] = "Bearer " + token
    req = urllib.request.Request(BASE + path, data=data, headers=h, method=method)
    try:
        r = urllib.request.urlopen(req, timeout=60)
        return r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()

def pay(order):
    raw = json.dumps({"id": f"evt_{order['id']}_{time.time()}", "type": "payment.succeeded",
                      "data": {"order_id": order["id"], "amount": order["total"]}}).encode()
    t = int(time.time())
    sig = hmac.new(SECRET.encode(), f"{t}.".encode() + raw, hashlib.sha256).hexdigest()
    req = urllib.request.Request(BASE + "/api/payments/webhook", data=raw, headers={
        "Content-Type": "application/json", "X-Signature": f"t={t},v1={sig}"})
    urllib.request.urlopen(req, timeout=60).read()

_, actors = call("POST", "/api/eval/actors", {"riders": 3, "restaurants": 1, "customers": 1,
                 "near": {"lat": LAT, "lng": LNG}, "rider_capacity": 1})
riders, rest, cust = actors["riders"], actors["restaurants"][0], actors["customers"][0]

for i, r in enumerate(riders):  # rider 0 is nearest, rider 2 is farthest
    call("POST", f"/api/riders/{r['id']}/location", {"lat": LAT + 0.001 + i * 0.01, "lng": LNG}, r["token"])

for n in range(2):
    _, o = call("POST", "/api/orders", {"restaurant_id": rest["id"], "total": 250}, cust["token"],
                {"Idempotency-Key": f"demo-{time.time()}-{n}"})
    pay(o)
    call("POST", f"/api/orders/{o['id']}/status", {"status": "READY"}, rest["token"])
    print("order", o["id"], "is READY")

time.sleep(4)
for i, r in enumerate(riders):
    print(f"rider {r['id']} (distance rank {i + 1}) offers:", call("GET", f"/api/riders/{r['id']}/offers", token=r["token"])[1])

_, data = call("GET", f"/api/riders/{riders[0]['id']}/offers", token=riders[0]["token"])
path = f"/api/riders/{riders[0]['id']}/offers/{data['offers'][0]['offer_id']}/accept"
print("accept:      ", call("POST", path, token=riders[0]["token"]))
print("accept again:", call("POST", path, token=riders[0]["token"]))

print("RIDER ID:", riders[0]["id"], " RIDER TOKEN:", riders[0]["token"])
print("TRACK THIS ORDER:", data["offers"][0]["order_id"])
print("CUSTOMER TOKEN:", cust["token"])