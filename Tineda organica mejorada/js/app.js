const GATEWAY_URL = "http://127.0.0.1:8000";
const AUTH_URL = "http://127.0.0.1:8100";

const CATALOGO_BASE = [
    {
        id: 1,
        nombre: "Palta Hass Orgánica (1 kg)",
        categoria: "FRUTAS",
        precio: 5990,
        stock: 20,
        imagen: "https://images.unsplash.com/photo-1523049673857-eb18f1d7b578?auto=format&fit=crop&w=500&q=80"
    },
    {
        id: 2,
        nombre: "Manzana Roja Orgánica (1 kg)",
        categoria: "FRUTAS",
        precio: 2490,
        stock: 35,
        imagen: "https://images.unsplash.com/photo-1560806887-1e4cd0b6cbd6?auto=format&fit=crop&w=500&q=80"
    },
    {
        id: 3,
        nombre: "Tomate Limachino (1 kg)",
        categoria: "VERDURAS",
        precio: 2690,
        stock: 28,
        imagen: "https://images.unsplash.com/photo-1592924357228-91a4daadcfea?auto=format&fit=crop&w=500&q=80"
    },
    {
        id: 4,
        nombre: "Lechuga Hidropónica Verde",
        categoria: "VERDURAS",
        precio: 1390,
        stock: 40,
        imagen: "https://images.unsplash.com/photo-1622206151226-18ca2c9ab4a1?auto=format&fit=crop&w=500&q=80"
    },
    {
        id: 5,
        nombre: "Arándanos Frescos (250 g)",
        categoria: "FRUTAS",
        precio: 2990,
        stock: 18,
        imagen: "https://images.unsplash.com/photo-1498557850523-fd3d118b962e?auto=format&fit=crop&w=500&q=80"
    },
    {
        id: 6,
        nombre: "Zanahoria Orgánica (1 kg)",
        categoria: "VERDURAS",
        precio: 1590,
        stock: 32,
        imagen: "https://images.unsplash.com/photo-1598170845058-32b9d6a5da37?auto=format&fit=crop&w=500&q=80"
    }
];

let productos = [...CATALOGO_BASE];
let filtroCategoria = "TODOS";
let textoBusqueda = "";
let indiceInicio = 0;
let carrito = [];
let tokenActual = "";

const formatoCLP = (valor) =>
    new Intl.NumberFormat("es-CL", { style: "currency", currency: "CLP", maximumFractionDigits: 0 }).format(valor);

function obtenerProductosFiltrados() {
    return productos.filter((p) => {
        const coincideCat = filtroCategoria === "TODOS" || (p.categoria || "").toUpperCase() === filtroCategoria;
        const coincideTexto = (p.nombre || "").toLowerCase().includes(textoBusqueda.toLowerCase());
        return coincideCat && coincideTexto;
    });
}

function renderProductos() {
    const grid = document.getElementById("gridProductos");
    const badge = document.getElementById("badgeFiltro");
    const btnVerTodos = document.getElementById("btnVerTodos");
    if (!grid) return;

    if (badge) badge.textContent = filtroCategoria === "TODOS" ? "Todos" : filtroCategoria;
    if (btnVerTodos) btnVerTodos.classList.toggle("d-none", filtroCategoria === "TODOS" && !textoBusqueda);

    const filtrados = obtenerProductosFiltrados();
    if (filtrados.length === 0) {
        grid.innerHTML = `<div class="col-12 text-center py-4 text-muted">No se encontraron productos para ese filtro.</div>`;
        return;
    }

    if (indiceInicio >= filtrados.length) indiceInicio = 0;
    const visibles = filtrados.slice(indiceInicio, indiceInicio + 4);

    grid.innerHTML = visibles.map((prod) => {
        const img = prod.imagen || "https://images.unsplash.com/photo-1542838132-92c53300491e?auto=format&fit=crop&w=500&q=80";
        const stock = Number(prod.stock ?? 10);
        return `
            <div class="col-sm-6 col-lg-3">
                <div class="card h-100 border-0 shadow-sm producto-card">
                    <img src="${img}" class="card-img-top producto-img" alt="${prod.nombre}">
                    <div class="card-body d-flex flex-column justify-content-between">
                        <div>
                            <span class="badge bg-success-subtle text-success mb-1">${prod.categoria || "ORGÁNICO"}</span>
                            <h6 class="fw-bold mb-1">${prod.nombre}</h6>
                            <small class="text-muted">Stock: ${stock}</small>
                        </div>
                        <div class="mt-3">
                            <div class="fw-bold text-success fs-5 mb-2">${formatoCLP(prod.precio)}</div>
                            <button type="button" class="btn btn-dark btn-sm w-100 rounded-pill btn-add" data-id="${prod.id}">
                                + Añadir al carrito
                            </button>
                        </div>
                    </div>
                </div>
            </div>
        `;
    }).join("");

    grid.querySelectorAll(".btn-add").forEach((btn) => {
        btn.addEventListener("click", () => agregarAlCarrito(Number(btn.dataset.id)));
    });
}

function agregarAlCarrito(id) {
    const prod = productos.find((p) => Number(p.id) === Number(id));
    if (!prod) return;

    const item = carrito.find((c) => Number(c.id) === Number(id));
    if (item) {
        item.cantidad += 1;
    } else {
        carrito.push({ id: prod.id, nombre: prod.nombre, precio: Number(prod.precio), cantidad: 1 });
    }
    renderCarrito();
}

function renderCarrito() {
    const lista = document.getElementById("itemsCarrito");
    const totalEl = document.getElementById("totalCarrito");
    const contadorEl = document.getElementById("contadorCarrito");

    const totalUnidades = carrito.reduce((acc, i) => acc + i.cantidad, 0);
    const totalPrecio = carrito.reduce((acc, i) => acc + i.precio * i.cantidad, 0);

    if (contadorEl) contadorEl.textContent = totalUnidades;
    if (totalEl) totalEl.textContent = formatoCLP(totalPrecio);
    if (!lista) return;

    if (carrito.length === 0) {
        lista.innerHTML = `<p class="text-muted text-center my-4">Tu carrito está vacío.</p>`;
        return;
    }

    lista.innerHTML = carrito.map((item) => `
        <div class="list-group-item d-flex justify-content-between align-items-center px-0">
            <div>
                <div class="fw-semibold">${item.nombre}</div>
                <small class="text-muted">${formatoCLP(item.precio)} c/u</small>
            </div>
            <div class="d-flex align-items-center gap-1">
                <button class="btn btn-sm btn-outline-secondary btn-menos" data-id="${item.id}">-</button>
                <span class="px-2 fw-bold">${item.cantidad}</span>
                <button class="btn btn-sm btn-outline-secondary btn-mas" data-id="${item.id}">+</button>
            </div>
        </div>
    `).join("");

    lista.querySelectorAll(".btn-menos").forEach((b) =>
        b.addEventListener("click", () => cambiarCantidad(Number(b.dataset.id), -1))
    );
    lista.querySelectorAll(".btn-mas").forEach((b) =>
        b.addEventListener("click", () => cambiarCantidad(Number(b.dataset.id), 1))
    );
}

function cambiarCantidad(id, delta) {
    const idx = carrito.findIndex((i) => Number(i.id) === Number(id));
    if (idx === -1) return;
    carrito[idx].cantidad += delta;
    if (carrito[idx].cantidad <= 0) carrito.splice(idx, 1);
    renderCarrito();
}

async function iniciarSesionGateway() {
    const username = document.getElementById("txtUsuario")?.value.trim() || "benjamin";
    const password = document.getElementById("txtPassword")?.value || "";
    const msg = document.getElementById("msgLogin");
    const estadoApi = document.getElementById("estadoApi");

    if (!password) {
        if (msg) msg.textContent = "Escribe tu contraseña para autenticarte.";
        return;
    }

    try {
        const res = await fetch(`${GATEWAY_URL}/api/login`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ username, password })
        });

        if (!res.ok) {
            if (msg) msg.textContent = `Error de autenticación (${res.status}).`;
            return;
        }

        const data = await res.json();
        tokenActual = data.access_token || data.token || "";
        document.getElementById("lblUsuarioNav").textContent = username;
        if (msg) msg.textContent = "Sesión iniciada correctamente.";

        const gql = await fetch(`${GATEWAY_URL}/graphql`, {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                "Authorization": `Bearer ${tokenActual}`
            },
            body: JSON.stringify({
                query: `{ miResumenIntegral { username roles productosDestacados } }`
            })
        });

        const gqlJson = await gql.json();
        const prodsApi = gqlJson?.data?.miResumenIntegral?.productosDestacados?.productos;
        if (Array.isArray(prodsApi) && prodsApi.length > 0) {
            productos = prodsApi.map((p, i) => ({
                id: p.id || i + 1,
                nombre: p.nombre,
                categoria: i % 2 === 0 ? "FRUTAS" : "VERDURAS",
                precio: p.precio || 2500,
                stock: p.stock ?? 15,
                imagen: CATALOGO_BASE[i % CATALOGO_BASE.length].imagen
            }));
            indiceInicio = 0;
            renderProductos();
        }

        if (estadoApi) {
            estadoApi.textContent = `Conectado al API Gateway como ${username}. Catálogo sincronizado.`;
            estadoApi.className = "small text-success fw-semibold mt-3";
        }
    } catch (e) {
        if (msg) msg.textContent = "No se pudo conectar (revisa que el Gateway 8000 esté corriendo y tenga CORS).";
    }
}

document.addEventListener("DOMContentLoaded", () => {
    renderProductos();
    renderCarrito();

    document.getElementById("cardFrutas")?.addEventListener("click", () => {
        filtroCategoria = "FRUTAS";
        indiceInicio = 0;
        renderProductos();
    });

    document.getElementById("cardVerduras")?.addEventListener("click", () => {
        filtroCategoria = "VERDURAS";
        indiceInicio = 0;
        renderProductos();
    });

    document.getElementById("btnVerTodos")?.addEventListener("click", () => {
        filtroCategoria = "TODOS";
        textoBusqueda = "";
        document.getElementById("txtBuscar").value = "";
        indiceInicio = 0;
        renderProductos();
    });

    document.getElementById("btnResetFiltro")?.addEventListener("click", (e) => {
        e.preventDefault();
        filtroCategoria = "TODOS";
        textoBusqueda = "";
        document.getElementById("txtBuscar").value = "";
        indiceInicio = 0;
        renderProductos();
    });

    document.getElementById("txtBuscar")?.addEventListener("input", (e) => {
        textoBusqueda = e.target.value;
        indiceInicio = 0;
        renderProductos();
    });

    document.getElementById("btnSiguiente")?.addEventListener("click", () => {
        const filtrados = obtenerProductosFiltrados();
        indiceInicio = (indiceInicio + 1) % filtrados.length;
        renderProductos();
    });

    document.getElementById("btnLogin")?.addEventListener("click", iniciarSesionGateway);

    document.getElementById("btnVaciarCarrito")?.addEventListener("click", () => {
        carrito = [];
        renderCarrito();
    });

    document.getElementById("btnComprar")?.addEventListener("click", () => {
        if (carrito.length === 0) {
            alert("Tu carrito está vacío.");
            return;
        }
        const total = carrito.reduce((acc, i) => acc + i.precio * i.cantidad, 0);
        alert(`Compra realizada por ${formatoCLP(total)}.`);
        carrito = [];
        renderCarrito();
    });
});