"""
Titulo: Proyecto tiendita
Autor: Carolina Ruiz Gudiño
Descripción: API de la panadería "Caroline's Bakery". Inventario y ventas guardados en
              archivos CSV, y análisis de ventas con Pandas para el dashboard.
Fecha: 14-octubre-2026 (Proyecto 3: 15-noviembre-2026)
"""


from fastapi import FastAPI, Request, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import asyncio
import time
import csv
import os
from datetime import datetime
import pandas as pd


app = FastAPI(title="API Caroline's Bakery")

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
    with open(ARCHIVO_VENTAS, mode="a", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        if not file_exists:
            writer.writerow(["id_venta", "fecha", "producto", "precio", "cantidad", "monto_total"])
            nuevo_id = 1
        else:
            with open(ARCHIVO_VENTAS, "r", encoding="utf-8") as f:
                nuevo_id = sum(1 for line in f)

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


#POST Agrega producto a mi inventario (agrega una fila a productos.csv)
@app.post("/productos")
async def addProducto(producto: dict):
    try:
        async with lock:
            inventario = cargar_inventario_csv()

            nuevo_id = max([p["id"] for p in inventario], default=0) + 1
            nuevo_producto = {
                "id": nuevo_id,
                "nombre": producto["nombre"],
                "precio": float(producto["precio"]),
                "cantidad": int(producto["cantidad"])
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
# PROYECTO 3: ENDPOINTS ANALÍTICOS CON PANDAS (para el dashboard)
# ---------------------------------------------------------------------
def cargar_ventas_df():
    # Si todavía no hay ventas, regresamos un DataFrame vacío con las columnas
    if not os.path.exists(ARCHIVO_VENTAS):
        return pd.DataFrame(columns=["id_venta", "fecha", "producto", "precio", "cantidad", "monto_total"])
    return pd.read_csv(ARCHIVO_VENTAS)


#GET Indicadores simples (KPIs) para las tarjetas del dashboard
@app.get("/dashboard/kpis")
async def getKpis():
    try:
        df_ventas = cargar_ventas_df()

        if df_ventas.empty:
            return {
                "ingresos_totales": 0,
                "total_transacciones": 0,
                "ticket_promedio": 0,
                "producto_estrella": "Sin ventas",
                "unidades_producto_estrella": 0
            }

        ingresos_totales = df_ventas["monto_total"].sum()
        total_transacciones = df_ventas["id_venta"].count()
        ticket_promedio = df_ventas["monto_total"].mean()

        # Producto más comprado (por unidades vendidas)
        unidades_por_producto = df_ventas.groupby("producto")["cantidad"].sum()
        producto_estrella = unidades_por_producto.idxmax()

        return {
            "ingresos_totales": round(float(ingresos_totales), 2),
            "total_transacciones": int(total_transacciones),
            "ticket_promedio": round(float(ticket_promedio), 2),
            "producto_estrella": producto_estrella,
            "unidades_producto_estrella": int(unidades_por_producto.max())
        }
    except Exception as error:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error al calcular los KPIs: {str(error)}"
        )


#GET Serie para gráfica: ingresos y unidades vendidas por producto
@app.get("/dashboard/ventas-por-producto")
async def getVentasPorProducto():
    try:
        df_ventas = cargar_ventas_df()
        if df_ventas.empty:
            return []

        ventas_por_producto = (
            df_ventas.groupby("producto")[["monto_total", "cantidad"]]
            .sum()
            .reset_index()
            .sort_values(by="monto_total", ascending=False)
        )
        return ventas_por_producto.to_dict(orient="records")
    except Exception as error:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error al agrupar ventas por producto: {str(error)}"
        )


#GET Serie para gráfica: evolución de ingresos por fecha (día)
@app.get("/dashboard/ventas-por-fecha")
async def getVentasPorFecha():
    try:
        df_ventas = cargar_ventas_df()
        if df_ventas.empty:
            return []

        # Nos quedamos solo con el día (sin la hora) para agrupar
        df_ventas["dia"] = pd.to_datetime(df_ventas["fecha"]).dt.strftime("%Y-%m-%d")

        ventas_por_fecha = (
            df_ventas.groupby("dia")["monto_total"]
            .sum()
            .reset_index()
            .sort_values(by="dia")
        )
        return ventas_por_fecha.to_dict(orient="records")
    except Exception as error:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error al agrupar ventas por fecha: {str(error)}"
        )
