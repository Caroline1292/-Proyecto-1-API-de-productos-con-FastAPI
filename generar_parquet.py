"""
Titulo: Generador masivo de ventas - Caroline's Bakery
Autor: Carolina Ruiz Gudiño
Descripción: Crear 2,000,000 de ventas simuladas con NumPy usando los productos
             y precios reales de productos.csv, y las guarda en ventas.parquet
             con Polars (mismas columnas y tipos que ventas.csv).
Fecha: 26-noviembre-2026

Se ejecuta UNA sola vez, antes de encender la API:
    python generar_parquet.py
"""

import csv
import os
from datetime import datetime

import numpy as np
import polars as pl

# 1. Cantidad de ventas simuladas a generar
N = 2_000_000

# 2. Leer los productos reales de la tienda desde productos.csv
productos = []
precios = {}

if os.path.isfile("productos.csv"):
    with open("productos.csv", mode="r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            productos.append(row["nombre"])
            precios[row["nombre"]] = float(row["precio"])

if not productos:
    raise SystemExit("No se encontró productos.csv o está vacío.")

print(f"Generando {N:,} ventas con {len(productos)} productos...")

# 3. Elegir producto, cantidad y precio de cada venta (vectores de NumPy)
prod_elegidos = np.random.choice(productos, N)
cantidades = np.random.randint(1, 6, N)                      # de 1 a 5 piezas
precios_arr = np.array([precios[p] for p in prod_elegidos])  # precio real de cada producto

# 4. Fechas aleatorias desde el 1 de diciembre de 2025 hasta el 24 de noviembre de 2026
fecha_base = np.datetime64("2025-12-01T00:00")
dias_del_periodo = 359
minutos_aleatorios = np.random.randint(0, dias_del_periodo * 24 * 60, N)
fechas = (
    pl.Series("fecha", (fecha_base + minutos_aleatorios.astype("timedelta64[m]")).astype("datetime64[ms]"))
    .dt.strftime("%Y-%m-%d %H:%M")      # mismo formato de texto que ventas.csv
)

# 5. Armar la tabla con las MISMAS 6 columnas y tipos de ventas.csv
df = pl.DataFrame({
    "id_venta": np.arange(1, N + 1),
    "fecha": fechas,
    "producto": prod_elegidos,
    "precio": precios_arr,
    "cantidad": cantidades,
    "monto_total": precios_arr * cantidades,
}).with_columns(
    pl.col("id_venta").cast(pl.Int64),
    pl.col("fecha").cast(pl.Utf8),
    pl.col("producto").cast(pl.Utf8),
    pl.col("precio").cast(pl.Float64),
    pl.col("cantidad").cast(pl.Int64),
    pl.col("monto_total").cast(pl.Float64),
).sort("fecha").with_columns(
    # id_venta consecutivo en orden de fecha
    pl.int_range(1, N + 1, dtype=pl.Int64).alias("id_venta")
)

# 6. Exportar al archivo columnar comprimido
inicio = datetime.now()
df.write_parquet("ventas.parquet")
segundos = (datetime.now() - inicio).total_seconds()

tamano_mb = os.path.getsize("ventas.parquet") / (1024 * 1024)
print(f"Listo: ventas.parquet con {df.height:,} filas ({tamano_mb:.1f} MB) en {segundos:.1f} s")
print(df.head(5))
