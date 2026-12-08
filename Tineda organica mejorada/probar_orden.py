import urllib.request, urllib.error, json
base = "http://127.0.0.1:8000"
tok = json.loads(urllib.request.urlopen(urllib.request.Request(f"{base}/api/login", data=json.dumps({"username": "benjamin", "password": "organic_admin_2026"}).encode(), headers={"Content-Type": "application/json"}, method="POST")).read().decode())["access_token"]
for p in ["/api/ordenes", "/api/ordenes/", "/api/orders", "/api/orders/"]:
    req = urllib.request.Request(base + p, data=json.dumps({"direccion_despacho": "Av. Providencia 1234, Santiago", "items": [{"producto_id": 1, "cantidad": 1}]}).encode(), headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req) as r:
            print(p, r.status, r.read().decode())
    except urllib.error.HTTPError as e:
        print(p, e.code, e.read().decode())
try:
    spec = json.loads(urllib.request.urlopen("http://127.0.0.1:9200/openapi.json", timeout=2).read().decode())
    print("RUTAS 9200:", list(spec.get("paths", {}).keys()))
except Exception as ex:
    print("9200 no disponible o sin openapi:", ex)
