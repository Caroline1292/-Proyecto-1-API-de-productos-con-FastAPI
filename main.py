"""
Titulo: Proyecto tiendita
Autor: Carolina Ruiz Gudiño
Descripción: API de la panadería "Caroline's Bakery". Inventario y ventas del turno
              en archivos CSV, histórico de millones de ventas en ventas.parquet,
              análisis con Polars y corte de caja automático con APScheduler.
Fecha: 14-octubre-2026 (Proyecto 3: 15-noviembre-2026, Proyecto 4: 25-noviembre-2026)
"""


from fastapi import FastAPI, Request, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import asyncio
import time
import csv
import os
from datetime import datetime
from contextlib import asynccontextmanager

import polars as pl
from pydantic import BaseModel, Field
from apscheduler.schedulers.asyncio import AsyncIOScheduler


# ---------------------------------------------------------------------
# PROYECTO 4: CORTE DE CAJA AUTOMÁTICO 24/7 CON APSCHEDULER
# ---------------------------------------------------------------------
# AsyncIOScheduler corre en segundo plano junto a FastAPI (mismo bucle de
# eventos), así el corte se ejecuta solo sin apagar la API.
scheduler = AsyncIOScheduler()


async def ejecutar_corte_de_caja():
    # Protegido con el mismo lock de las compras: mientras se hace el corte,
    # las compras esperan unos milisegundos y no se pierde ninguna venta.
    async with lock:
        df_hoy = leer_ventas_csv()
        if df_hoy.is_empty():
            print("[Corte de caja] No hay ventas nuevas en el turno.")
            return

        # 1. Fusionar físicamente las ventas del turno con el histórico
        if os.path.isfile(ARCHIVO_PARQUET):
            df_hist = pl.read_parquet(ARCHIVO_PARQUET).cast(ESQUEMA_VENTAS)
            pl.concat([df_hist, df_hoy]).write_parquet(ARCHIVO_PARQUET)
        else:
            df_hoy.write_parquet(ARCHIVO_PARQUET)

        # 2. Vaciar ventas.csv dejando solo los encabezados para el siguiente turno
        with open(ARCHIVO_VENTAS, "w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow(ENCABEZADO_VENTAS)

        print(f"[Corte de caja] {df_hoy.height} ventas archivadas en {ARCHIVO_PARQUET}.")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Prueba en clase (cada 2 min)
    scheduler.add_job(ejecutar_corte_de_caja, "interval", minutes=2)
    # Producción 24/7: scheduler.add_job(ejecutar_corte_de_caja, "cron", hour=23, minute=59)
    scheduler.start()
    yield
    scheduler.shutdown()


app = FastAPI(title="API Caroline's Bakery", lifespan=lifespan)

#Prueba asyncio
@app.get("/prueba-asyncio")
async def pruebaAsyncio():
    await asyncio.sleep(5)
    print("Se acaba de terminar los 5 segundos")
    return{"Message": "Respuesta después de 5 segundos"}


# MIDDLEWARE: límite de 5 peticiones por segundo (por IP)
# Un middleware es código que se ejecuta ANTES y DESPUÉS de cada petición, sin importar a qué endpoint vaya. 
# Aquí lo usamos para revisar cuántas peticiones ha hecho cada cliente en el último segundo.

MAX_PETICIONES = 5        # Máximo de peticiones permitidas...
VENTANA_SEGUNDOS = 1.0    # ...en este intervalo de tiempo

peticiones_por_ip = {}    # Guarda: IP -> lista de horas de sus peticiones
candado = asyncio.Lock()  # Evita que dos peticiones modifiquen el diccionario al mismo tiempo


# PROYECTO 2: middleware desactivado. Con 100 usuarios de Locust desde la misma IP
# bloquearía casi todo con 429 y no se podría observar la condición de carrera.
# Para volver a activarlo, quitar el # de la siguiente línea.
#@app.middleware("http")
async def limitarPeticiones(request: Request, call_next):
    ip = request.client.host if request.client else "desconocida"

    # Solo una petición a la vez puede entrar a esta sección (asyncio.Lock)
    async with candado:
        ahora = time.monotonic()

        # Nos quedamos solo con las peticiones del último segundo
        recientes = [t for t in peticiones_por_ip.get(ip, []) if ahora - t < VENTANA_SEGUNDOS]

        # Si ya hizo 5 en el último segundo, la rechazamos con error 429
        if len(recientes) >= MAX_PETICIONES:
            peticiones_por_ip[ip] = recientes
            return JSONResponse(
                status_code=429,
                content={"Message": "Demasiadas peticiones. Máximo 5 por segundo."}
            )

        # Si no, registramos esta petición
        recientes.append(ahora)
        peticiones_por_ip[ip] = recientes

    # La petición sigue su camino hacia el endpoint (await = esperamos su respuesta)
    respuesta = await call_next(request)
    return respuesta


# CORS se agrega DESPUÉS del limitador para que quede "por fuera":
# así hasta la respuesta 429 lleva los permisos CORS y el navegador la puede leer.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)


# ---------------------------------------------------------------------
# PROYECTO 3: PERSISTENCIA EN CSV
# ---------------------------------------------------------------------
# El inventario ya no vive en una lista en memoria: se lee y se guarda en
# productos.csv, y cada compra se registra en ventas.csv. Así los datos
# no se pierden aunque se reinicie el servidor.

ARCHIVO_PRODUCTOS = "productos.csv"
ARCHIVO_VENTAS = "ventas.csv"
ARCHIVO_PARQUET = "ventas.parquet"

ENCABEZADO_VENTAS = ["id_venta", "fecha", "producto", "precio", "cantidad", "monto_total"]

# Tipos de cada columna. ventas.csv y ventas.parquet deben tener EXACTAMENTE
# los mismos, si no pl.concat() marca error al unirlos (por ejemplo, si en el
# CSV un precio "20" se lee como entero y en el Parquet como decimal 20.0).
ESQUEMA_VENTAS = {
    "id_venta": pl.Int64,
    "fecha": pl.Utf8,
    "producto": pl.Utf8,
    "precio": pl.Float64,
    "cantidad": pl.Int64,
    "monto_total": pl.Float64,
}

# Candado para que solo una petición a la vez modifique los archivos CSV
# (comprar, agregar y eliminar leen y reescriben productos.csv).
lock = asyncio.Lock()


def cargar_inventario_csv():
    productos = []
    if not os.path.exists(ARCHIVO_PRODUCTOS): return productos
    with open(ARCHIVO_PRODUCTOS, mode="r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            productos.append({"id": int(row["id"]), "nombre": row["nombre"], "precio": float(row["precio"]), "cantidad": int(row["cantidad"])})
    return productos


def guardar_inventario_csv(productos):
    with open(ARCHIVO_PRODUCTOS, mode="w", newline="", encoding="utf-8") as f:
        fieldnames = ["id", "nombre", "precio", "cantidad"]
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(productos)


def registrar_venta_csv(producto_nombre: str, precio: float, cantidad: int = 1):
    file_exists = os.path.isfile(ARCHIVO_VENTAS)

    # El id_venta continúa después del histórico: ventas del Parquet + ventas del turno + 1
    ventas_historicas = 0
    if os.path.isfile(ARCHIVO_PARQUET):
        ventas_historicas = pl.scan_parquet(ARCHIVO_PARQUET).select(pl.len()).collect().item()

    with open(ARCHIVO_VENTAS, mode="a", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        if not file_exists:
            writer.writerow(ENCABEZADO_VENTAS)
            nuevo_id = ventas_historicas + 1
        else:
            with open(ARCHIVO_VENTAS, "r", encoding="utf-8") as f:
                nuevo_id = ventas_historicas + sum(1 for line in f)

        fecha_actual = datetime.now().strftime("%Y-%m-%d %H:%M")
        monto_total = precio*cantidad

        # Cálculo de id_venta consecutivo y escritura de la transacción
        writer.writerow([nuevo_id, fecha_actual, producto_nombre, precio, cantidad, monto_total])


#ejemplo de API - GET para obtener mensaje inicial
@app.get("/")
def home():
    return {"Message": "Bienvenido a Caroline's Bakery"}


#GET Obtiene lista de productos de mi inventario (leyendo productos.csv)
@app.get("/productos")
async def getProductos():
    try:
        return cargar_inventario_csv()
    except Exception as error:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error al leer los productos: {str(error)}"
        )


#GET Obtiene un solo producto por su id
@app.get("/productos/{producto_id}")
async def getProducto(producto_id: int):
    for producto in cargar_inventario_csv():
        if producto["id"] == producto_id:
            return producto
    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="No existe el producto con ese id"
    )


#Modelo de Pydantic: así debe venir un producto nuevo.
#Si falta un campo o el precio no es mayor a 0, FastAPI responde 422 sin entrar a la función.
class crearProducto(BaseModel):
    nombre: str = Field(..., min_length=1, description="Nombre del producto")
    precio: float = Field(..., gt=0, description="Precio del producto")
    cantidad: int = Field(..., ge=0, description="Stock del producto")


#POST Agrega producto a mi inventario (agrega una fila a productos.csv)
@app.post("/productos")
async def addProducto(producto: crearProducto):
    try:
        async with lock:
            inventario = cargar_inventario_csv()

            nuevo_id = max([p["id"] for p in inventario], default=0) + 1
            nuevo_producto = {
                "id": nuevo_id,
                "nombre": producto.nombre,
                "precio": producto.precio,
                "cantidad": producto.cantidad
            }

            inventario.append(nuevo_producto)
            guardar_inventario_csv(inventario)

            return inventario

    except Exception as error:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error al agregar el producto: {str(error)}"
        )


#DELETE Borrar producto de mi inventario (reescribe productos.csv sin ese producto)
@app.delete("/productos/{producto_id}")
async def deleteProducto(producto_id: int):
    try:
        async with lock:
            inventario = cargar_inventario_csv()

            # Nos quedamos con todos los productos MENOS el que se quiere borrar
            restantes = [p for p in inventario if p["id"] != producto_id]

            if len(restantes) == len(inventario):
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="No fue encontrado el producto"
                )

            guardar_inventario_csv(restantes)
            return {"Message": "El producto fue eliminado"}

    except HTTPException:
        raise

    except Exception as error:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error al eliminar el producto: {str(error)}"
        )


# ---------------------------------------------------------------------
# POST Comprar un producto (Venta relámpago)
# ---------------------------------------------------------------------
# Resta 1 a la cantidad en productos.csv y registra la venta en ventas.csv.
# El asyncio.Lock evita la condición de carrera: solo una compra a la vez
# lee, modifica y guarda los archivos.

@app.post("/productos/{producto_id}")
async def comprarProducto(producto_id: int):
    try:
        async with lock:  # Punto de control del experimento
            inventario = cargar_inventario_csv()
            for objeto in inventario:
                if objeto["id"] == producto_id:
                    if objeto["cantidad"] > 0:
                        await asyncio.sleep(0.05)  # Latencia simulada de base de datos
                        objeto["cantidad"] = objeto["cantidad"] - 1
                        guardar_inventario_csv(inventario)

                        registrar_venta_csv(
                            producto_nombre = objeto["nombre"],
                            precio = objeto["precio"],
                            cantidad = 1
                        )
                        return {"mensaje": "Producto comprado"}
                    else:
                        raise HTTPException(
                            status_code=status.HTTP_400_BAD_REQUEST,
                            detail="No hay stock de ese producto"
                        )

            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No existe el ID de ese producto"
            )

    except HTTPException:
        raise

    except Exception as error:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error al comprar producto: {str(error)}"
        )


# ---------------------------------------------------------------------
# PROYECTO 4: ANÁLISIS CON POLARS (histórico Parquet + ventas del turno)
# ---------------------------------------------------------------------
def leer_ventas_csv():
    # Ventas del turno actual. Si el CSV no existe o solo tiene encabezados,
    # regresa una tabla vacía con las mismas columnas.
    if not os.path.isfile(ARCHIVO_VENTAS):
        return pl.DataFrame(schema=ESQUEMA_VENTAS)
    return pl.read_csv(ARCHIVO_VENTAS, schema=ESQUEMA_VENTAS)


def obtener_lazy_ventas():
    fuentes = []
    if os.path.isfile(ARCHIVO_PARQUET):
        # scan_parquet: prepara la lectura del histórico masivo (aún no lee nada)
        fuentes.append(pl.scan_parquet(ARCHIVO_PARQUET).cast(ESQUEMA_VENTAS))

    if os.path.isfile(ARCHIVO_VENTAS):
        with open(ARCHIVO_VENTAS, encoding="utf-8") as f:
            if sum(1 for _ in f) > 1:
                # scan_csv: suma las ventas nuevas del turno si el CSV tiene datos
                fuentes.append(pl.scan_csv(ARCHIVO_VENTAS, schema=ESQUEMA_VENTAS))

    # pl.concat: une ambas fuentes en una sola vista virtual (solo en RAM,
    # ningún archivo se modifica)
    return pl.concat(fuentes) if fuentes else None


#GET Indicadores (KPIs) para las tarjetas del dashboard
@app.get("/api/analisis/kpis")
async def obtener_kpis():
    try:
        lazy_df = obtener_lazy_ventas()
        if lazy_df is None:
            return {
                "ingresos_totales": 0,
                "total_transacciones": 0,
                "ticket_promedio": 0,
                "producto_estrella": "Sin ventas",
                "unidades_producto_estrella": 0
            }

        # .collect() ejecuta la consulta usando todos los núcleos del procesador
        resumen = lazy_df.select(
            pl.col("monto_total").sum().alias("ingresos_totales"),
            pl.len().alias("total_transacciones"),
            pl.col("monto_total").mean().alias("ticket_promedio"),
        ).collect().to_dicts()[0]

        estrella = (
            lazy_df
            .group_by("producto")
            .agg(pl.col("cantidad").sum())
            .sort("cantidad", descending=True)
            .limit(1)
            .collect()
            .to_dicts()[0]
        )

        return {
            "ingresos_totales": round(resumen["ingresos_totales"], 2),
            "total_transacciones": resumen["total_transacciones"],
            "ticket_promedio": round(resumen["ticket_promedio"], 2),
            "producto_estrella": estrella["producto"],
            "unidades_producto_estrella": estrella["cantidad"]
        }
    except Exception as error:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error al calcular los KPIs: {str(error)}"
        )


#GET Productos más vendidos (para la gráfica de barras)
@app.get("/api/analisis/mas-vendidos")
async def obtener_mas_vendidos():
    try:
        lazy_df = obtener_lazy_ventas()
        if lazy_df is None:
            return []

        df_agrupado = (
            lazy_df
            .group_by("producto")
            .agg(pl.col("monto_total").sum(), pl.col("cantidad").sum())
            .sort("monto_total", descending=True)
            .collect()
        )
        return df_agrupado.to_dicts()
    except Exception as error:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error al obtener los más vendidos: {str(error)}"
        )


#GET Ingresos por mes (para la gráfica de líneas)
@app.get("/api/analisis/ventas-por-mes")
async def obtener_ventas_por_mes():
    try:
        lazy_df = obtener_lazy_ventas()
        if lazy_df is None:
            return []

        df_mes = (
            lazy_df
            .with_columns(pl.col("fecha").str.slice(0, 7).alias("mes"))   # "2026-11-25 10:30" -> "2026-11"
            .group_by("mes")
            .agg(pl.col("monto_total").sum())
            .sort("mes")
            .collect()
        )
        return df_mes.to_dicts()
    except Exception as error:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error al agrupar ventas por mes: {str(error)}"
        )


#POST Ejecutar el corte de caja a mano (útil para la demostración en clase)
@app.post("/api/corte-de-caja")
async def corte_manual():
    await ejecutar_corte_de_caja()
    return {"mensaje": "Corte de caja ejecutado"}
