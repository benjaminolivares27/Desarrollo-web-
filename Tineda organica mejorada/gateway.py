import os
import httpx
import strawberry
from fastapi import Depends, FastAPI, HTTPException, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel
from strawberry.fastapi import GraphQLRouter
from strawberry.types import Info

app = FastAPI(title="API Gateway Seguro - Tienda Orgánica")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

AUTH_SERVICE_URL = os.getenv("AUTH_SERVICE_URL", "http://127.0.0.1:8100")
CLIENTES_SERVICE_URL = os.getenv("CLIENTES_SERVICE_URL", "http://127.0.0.1:9001")
PRODUCTOS_SERVICE_URL = os.getenv("PRODUCTOS_SERVICE_URL", "http://127.0.0.1:9100")
ORDENES_SERVICE_URL = os.getenv("ORDENES_SERVICE_URL", "http://127.0.0.1:9200")
PAGOS_SERVICE_URL = os.getenv("PAGOS_SERVICE_URL", "http://127.0.0.1:9200")

INTERNAL_GATEWAY_SECRET = os.getenv("INTERNAL_GATEWAY_SECRET")
AUTH_INTROSPECTION_SECRET = os.getenv("AUTH_INTROSPECTION_SECRET")

if not INTERNAL_GATEWAY_SECRET:
    raise RuntimeError("INTERNAL_GATEWAY_SECRET no está configurado en el entorno")
if not AUTH_INTROSPECTION_SECRET:
    raise RuntimeError("AUTH_INTROSPECTION_SECRET no está configurado en el entorno")

bearer_scheme = HTTPBearer(auto_error=False)


class LoginPayload(BaseModel):
    username: str
    password: str


@app.post("/api/login")
async def gateway_login(payload: LoginPayload):
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            response = await client.post(
                f"{AUTH_SERVICE_URL}/login",
                json={"username": payload.username, "password": payload.password},
                headers={"x-gateway-auth-secret": AUTH_INTROSPECTION_SECRET},
            )
    except httpx.RequestError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Servicio de autenticación no disponible",
        )

    if response.status_code != status.HTTP_200_OK:
        raise HTTPException(
            status_code=response.status_code,
            detail=response.json().get("detail", "Credenciales inválidas"),
        )

    return response.json()


async def validate_token_with_auth(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> dict:
    if not credentials or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Bearer token requerido",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            response = await client.post(
                f"{AUTH_SERVICE_URL}/introspect",
                json={"token": credentials.credentials},
                headers={"x-gateway-auth-secret": AUTH_INTROSPECTION_SECRET},
            )
    except httpx.RequestError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Servicio de autenticación no disponible",
        )

    if response.status_code != status.HTTP_200_OK:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token no válido",
        )

    data = response.json()
    if not data.get("active"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token inválido o expirado",
        )

    return data


@strawberry.type
class OrdenGQL:
    order_id: str
    user_id: str
    direccion_despacho: str
    total: int
    estado: str


@strawberry.type
class PerfilResumenGQL:
    user_id: str
    username: str
    roles: list[str]
    cliente: strawberry.scalars.JSON | None
    ordenes: list[OrdenGQL]
    productos_destacados: strawberry.scalars.JSON


async def get_graphql_context(
    auth_data: dict = Depends(validate_token_with_auth),
):
    return {"auth_data": auth_data}


@strawberry.type
class Query:
    @strawberry.field
    async def mi_resumen_integral(self, info: Info) -> PerfilResumenGQL:
        auth_data = info.context["auth_data"]
        user_id = str(auth_data.get("user_id", ""))
        username = str(auth_data.get("username", ""))
        roles = auth_data.get("roles", [])
        roles_str = ",".join(roles) if isinstance(roles, list) else str(roles)

        internal_headers = {
            "X-Gateway-Secret": INTERNAL_GATEWAY_SECRET,
            "X-Authenticated-User": username,
            "X-Authenticated-User-Id": user_id,
            "X-Authenticated-Roles": roles_str,
        }

        async with httpx.AsyncClient(timeout=10.0) as client:
            res_cliente = await client.get(
                f"{CLIENTES_SERVICE_URL}/clientes/me",
                headers=internal_headers,
            )
            res_ordenes = await client.get(
                f"{ORDENES_SERVICE_URL}/orders",
                headers=internal_headers,
            )
            res_productos = await client.get(
                f"{PRODUCTOS_SERVICE_URL}/productos",
                headers=internal_headers,
            )

        cliente_data = res_cliente.json() if res_cliente.status_code == 200 else None
        ordenes_raw = (
            res_ordenes.json().get("orders", [])
            if res_ordenes.status_code == 200
            else []
        )
        productos_data = (
            res_productos.json() if res_productos.status_code == 200 else []
        )

        ordenes_gql = [
            OrdenGQL(
                order_id=o["order_id"],
                user_id=o["user_id"],
                direccion_despacho=o["direccion_despacho"],
                total=o["total"],
                estado=o["estado"],
            )
            for o in ordenes_raw
        ]

        return PerfilResumenGQL(
            user_id=user_id,
            username=username,
            roles=roles if isinstance(roles, list) else [roles_str],
            cliente=cliente_data,
            ordenes=ordenes_gql,
            productos_destacados=productos_data,
        )


schema = strawberry.Schema(query=Query)
graphql_app = GraphQLRouter(schema, context_getter=get_graphql_context)
app.include_router(graphql_app, prefix="/graphql")


def resolve_target_url(path: str) -> str:
    clean_path = path.lstrip("/")
    routes = {
        "productos": PRODUCTOS_SERVICE_URL,
        "clientes": CLIENTES_SERVICE_URL,
        "orders": ORDENES_SERVICE_URL,
        "payments": PAGOS_SERVICE_URL,
    }
    for prefix, base_url in routes.items():
        if clean_path == prefix or clean_path.startswith(f"{prefix}/"):
            return f"{base_url}/{clean_path}"
    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="Ruta no encontrada en el Gateway",
    )


async def forward_request(path: str, request: Request, auth_data: dict) -> Response:
    clean_path = path.lstrip("/")
    roles = auth_data.get("roles", [])
    roles_list = roles if isinstance(roles, list) else [str(roles)]

    if (
        clean_path == "productos" or clean_path.startswith("productos/")
    ) and request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        if "admin" not in roles_list:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Acceso denegado: se requiere rol 'admin' para gestionar productos",
            )

    target_url = resolve_target_url(path)
    body = await request.body()

    roles_str = ",".join(roles_list)

    headers = {
        "X-Gateway-Secret": INTERNAL_GATEWAY_SECRET,
        "X-Authenticated-User": str(auth_data.get("username", "")),
        "X-Authenticated-User-Id": str(auth_data.get("user_id", "")),
        "X-Authenticated-Roles": roles_str,
    }

    content_type = request.headers.get("content-type")
    if content_type:
        headers["Content-Type"] = content_type

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            upstream = await client.request(
                method=request.method,
                url=target_url,
                params=request.query_params,
                content=body,
                headers=headers,
            )
    except httpx.RequestError:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Microservicio backend no disponible",
        )

    response_headers = {}
    if "content-type" in upstream.headers:
        response_headers["content-type"] = upstream.headers["content-type"]

    return Response(
        content=upstream.content,
        status_code=upstream.status_code,
        headers=response_headers,
    )


@app.get("/api/health")
def gateway_health():
    return {"status": "OK", "service": "API Gateway - Tienda Orgánica"}


@app.get("/api/{path:path}", operation_id="proxy_get")
async def proxy_get(
    path: str,
    request: Request,
    auth_data: dict = Depends(validate_token_with_auth),
):
    return await forward_request(path, request, auth_data)


@app.post("/api/{path:path}", operation_id="proxy_post")
async def proxy_post(
    path: str,
    request: Request,
    auth_data: dict = Depends(validate_token_with_auth),
):
    return await forward_request(path, request, auth_data)


@app.put("/api/{path:path}", operation_id="proxy_put")
async def proxy_put(
    path: str,
    request: Request,
    auth_data: dict = Depends(validate_token_with_auth),
):
    return await forward_request(path, request, auth_data)


@app.patch("/api/{path:path}", operation_id="proxy_patch")
async def proxy_patch(
    path: str,
    request: Request,
    auth_data: dict = Depends(validate_token_with_auth),
):
    return await forward_request(path, request, auth_data)


@app.delete("/api/{path:path}", operation_id="proxy_delete")
async def proxy_delete(
    path: str,
    request: Request,
    auth_data: dict = Depends(validate_token_with_auth),
):
    return await forward_request(path, request, auth_data)

