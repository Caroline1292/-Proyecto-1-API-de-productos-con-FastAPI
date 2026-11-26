const API_URL = "http://127.0.0.1:8000/productos";
const ANALISIS_URL = "http://127.0.0.1:8000/api/analisis";

// Selección de Elementos del DOM
const formProducto = document.getElementById("formProducto");
const tablaProductos = document.getElementById("tablaProductos");
const totalProductos = document.getElementById("totalProductos");

// Aquí guardamos las gráficas de Chart.js para poder destruirlas
// antes de volver a dibujarlas (si no, se encima una sobre otra).
let graficaProductos = null;
let graficaFechas = null;

// Colores de la panadería para las gráficas
const COLOR_ROSA = "#d9a5a8";    // barras: ingresos por producto
const COLOR_AZUL = "#8fa8cf";    // línea: ingresos por día
const COLOR_TEXTO = "#5f7356";   // textos de los ejes

// Letra y color de texto para todas las gráficas
Chart.defaults.font.family = "Nunito, sans-serif";
Chart.defaults.color = COLOR_TEXTO;


// Muestra un aviso pequeño en la esquina (compra hecha, error, etc.)
function mostrarAviso(mensaje, esError = false) {
    const aviso = document.getElementById("aviso");
    aviso.textContent = mensaje;
    aviso.classList.toggle("error", esError);
    aviso.classList.add("visible");
    setTimeout(() => aviso.classList.remove("visible"), 2500);
}

// Formato corto para los ejes de las gráficas: 2500000 -> $2.5M, 85000 -> $85K
function formatoCorto(valor) {
    if (valor >= 1000000) return "$" + (valor / 1000000).toFixed(1) + "M";
    if (valor >= 1000) return "$" + (valor / 1000).toFixed(0) + "K";
    return "$" + valor;
}

// Formato de dinero: 1234.5 -> $1,234.50
function formatoDinero(valor) {
    return "$" + Number(valor).toLocaleString("es-MX", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}


// 1. Función para Cargar Productos (GET)
async function cargarProductos() {
    try {
        const respuesta = await fetch(API_URL);
        const productos = await respuesta.json();

        tablaProductos.innerHTML = "";
        totalProductos.textContent = `${productos.length} productos`;

        if (productos.length === 0) {
            tablaProductos.innerHTML = `
                <tr>
                    <td colspan="5" class="text-center text-muted py-4">
                        No hay productos registrados en la panadería.
                    </td>
                </tr>`;
            return;
        }

        productos.forEach(p => {
            const fila = document.createElement("tr");
            fila.innerHTML = `
                <td class="fw-bold text-secondary">#${p.id}</td>
                <td>${p.nombre}</td>
                <td class="precio">${formatoDinero(p.precio)}</td>
                <td>
                    <span class="badge ${p.cantidad < 10 ? 'stock-bajo' : 'stock-ok'}">
                        ${p.cantidad} unidades
                    </span>
                </td>
                <td class="text-end text-nowrap">
                    <button class="btn btn-comprar btn-sm me-1" onclick="comprarProducto(${p.id})" ${p.cantidad <= 0 ? "disabled" : ""}>
                        Comprar
                    </button>
                    <button class="btn btn-outline-danger btn-sm" onclick="eliminarProducto(${p.id}, '${p.nombre}')">
                        Eliminar
                    </button>
                </td>
            `;
            tablaProductos.appendChild(fila);
        });

    } catch (error) {
        console.error("Error al cargar productos:", error);
        mostrarAviso("No se pudo conectar con la API", true);
    }
}


// 2. Función para Agregar Producto (POST)
async function agregarProducto(event){
    event.preventDefault();

    var nombre = document.getElementById("nombre").value
    var precio = document.getElementById("precio").value
    var cantidad = document.getElementById("cantidad").value

    const nuevoContenido = {nombre, precio, cantidad}
    try {
        const respuesta = await fetch(API_URL, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(nuevoContenido)});

        if(respuesta.ok){
            formProducto.reset();
            await cargarProductos();
            mostrarAviso(`${nombre} se agregó al menú`);
        }else{
            mostrarAviso("Hubo un problema al guardar el producto", true);
        }
    } catch (error) {
        console.log(error)
    }
}


// 3. Función para Comprar Producto (POST /productos/{id})
// Al comprar se actualizan la tabla, los KPIs y las gráficas.
async function comprarProducto(id_producto){
    try {
        const respuesta = await fetch(API_URL + "/" + id_producto, {method: "POST"});
        const datos = await respuesta.json();

        if(respuesta.ok){
            mostrarAviso("¡Compra registrada!");
        }else{
            // Por ejemplo: 400 "No hay stock de ese producto"
            mostrarAviso(datos.detail, true);
        }

        await cargarProductos();
        await cargarDashboard();
    } catch (error) {
        console.log(error)
    }
}


// 4. Función para Eliminar Producto (DELETE /productos/{id})
async function eliminarProducto(id_producto, nombre){
    if(!confirm(`¿Seguro que quieres eliminar "${nombre}" del menú?`)){
        return;
    }

    try {
        const respuesta = await fetch(API_URL + "/" + id_producto, {method: "DELETE"});

        if(respuesta.ok){
            mostrarAviso(`${nombre} se eliminó del menú`);
            await cargarProductos();
        }else{
            mostrarAviso("Hubo un problema al eliminar el producto", true);
        }
    } catch (error) {
        console.log(error)
    }
}


// 5. Dashboard: KPIs y gráficas (datos calculados con Polars en la API,
//    sumando el histórico de ventas.parquet + las ventas del turno en ventas.csv)
async function cargarDashboard() {
    try {
        // Pedimos los tres endpoints al mismo tiempo
        const [resKpis, resProductos, resFechas] = await Promise.all([
            fetch(ANALISIS_URL + "/kpis"),
            fetch(ANALISIS_URL + "/mas-vendidos"),
            fetch(ANALISIS_URL + "/ventas-por-mes")
        ]);

        const kpis = await resKpis.json();
        const ventasPorProducto = await resProductos.json();
        const ventasPorFecha = await resFechas.json();

        mostrarKpis(kpis);
        dibujarGraficaProductos(ventasPorProducto);
        dibujarGraficaFechas(ventasPorFecha);
    } catch (error) {
        console.error("Error al cargar el dashboard:", error);
    }
}

function mostrarKpis(kpis) {
    document.getElementById("kpiIngresos").textContent = formatoDinero(kpis.ingresos_totales);
    document.getElementById("kpiTransacciones").textContent = Number(kpis.total_transacciones).toLocaleString("es-MX");
    document.getElementById("kpiTicket").textContent = formatoDinero(kpis.ticket_promedio);
    document.getElementById("kpiEstrella").textContent = kpis.producto_estrella;
    document.getElementById("kpiEstrellaUnidades").textContent =
        kpis.unidades_producto_estrella > 0 ? `${Number(kpis.unidades_producto_estrella).toLocaleString("es-MX")} unidades vendidas` : "";
}

// Gráfica de barras: ingresos por producto
function dibujarGraficaProductos(datos) {
    // Destruimos la gráfica anterior antes de dibujar la nueva
    if (graficaProductos) {
        graficaProductos.destroy();
    }

    const contexto = document.getElementById("graficaProductos");
    graficaProductos = new Chart(contexto, {
        type: "bar",
        data: {
            labels: datos.map(d => d.producto),
            datasets: [{
                label: "Ingresos ($)",
                data: datos.map(d => d.monto_total),
                backgroundColor: COLOR_ROSA,
                borderRadius: 6
            }]
        },
        options: {
            indexAxis: "y",   // barras horizontales para que se lean los nombres
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { display: false },
                tooltip: {
                    callbacks: {
                        label: (item) => `${formatoDinero(item.raw)} · ${Number(datos[item.dataIndex].cantidad).toLocaleString("es-MX")} unidades`
                    }
                }
            },
            scales: {
                x: { ticks: { callback: (valor) => formatoCorto(valor) } }
            }
        }
    });
}

// Gráfica de líneas: ingresos por mes
function dibujarGraficaFechas(datos) {
    if (graficaFechas) {
        graficaFechas.destroy();
    }

    const contexto = document.getElementById("graficaFechas");
    graficaFechas = new Chart(contexto, {
        type: "line",
        data: {
            labels: datos.map(d => d.mes),
            datasets: [{
                label: "Ingresos del mes ($)",
                data: datos.map(d => d.monto_total),
                borderColor: COLOR_AZUL,
                backgroundColor: "rgba(143, 168, 207, 0.2)",
                pointBackgroundColor: COLOR_AZUL,
                fill: true,
                tension: 0.3
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { display: false },
                tooltip: {
                    callbacks: { label: (item) => formatoDinero(item.raw) }
                }
            },
            scales: {
                y: { beginAtZero: true, ticks: { callback: (valor) => formatoCorto(valor) } }
            }
        }
    });
}


// Cargar catálogo y dashboard al abrir la página
document.addEventListener("DOMContentLoaded", () => {
    cargarProductos();
    cargarDashboard();
});


// Agregamos el evento para que se abre la función al dar clic en guardar producto
formProducto.addEventListener("submit", agregarProducto);
