import urllib.request, json
base = "http://127.0.0.1:8000"
login_req = urllib.request.Request(f"{base}/api/login", data=json.dumps({"username": "benjamin", "password": "organic_admin_2026"}).encode(), headers={"Content-Type": "application/json"}, method="POST")
token = json.loads(urllib.request.urlopen(login_req).read().decode())["access_token"]
payload = {"query": "query { miResumenIntegral { userId username roles cliente ordenes { orderId userId direccionDespacho total estado } productosDestacados } }"}
gql_req = urllib.request.Request(f"{base}/graphql", data=json.dumps(payload).encode(), headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"}, method="POST")
print(json.dumps(json.loads(urllib.request.urlopen(gql_req).read().decode()), indent=2, ensure_ascii=False))
