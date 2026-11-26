# 🥐 Caroline's Bakery — Tiendita Full-Stack

Proyecto de **Programación IV**: sistema web de una panadería y cafetería con API en **FastAPI**, persistencia en archivos **CSV**, análisis de ventas con **Pandas** y dashboard con **Chart.js**.

**Autora:** Carolina Ruiz Gudiño
**Profesor:** Diego Alberto Ayala Vazquez

## Funcionalidades

- **Inventario en CSV:** los productos se leen y se guardan en `productos.csv` (consultar, agregar, comprar y eliminar).
- **Registro de ventas:** cada compra descuenta 1 unidad y se guarda en `ventas.csv` con fecha, producto, precio, cantidad y monto total.
- **Compras seguras:** `asyncio.Lock()` evita la condición de carrera cuando muchos clientes compran al mismo tiempo.
- **Dashboard:** tarjetas de KPIs (ingresos totales, ventas realizadas, ticket promedio y producto estrella) y dos gráficas (ingresos por producto e ingresos por día) que se actualizan solas después de cada compra.
- **Pruebas de carga** con Locust (`locustfile.py`).

## Estructura

| Archivo | Descripción |
| --- | --- |
| `main.py` | API en FastAPI (endpoints de productos, compras y dashboard) |
| `productos.csv` | Inventario de la panadería |
| `ventas.csv` | Historial de ventas |
| `index.html` | Interfaz web de la panadería |
| `estilos.css` | Colores y estilos personalizados |
| `app.js` | Lógica del cliente: `fetch()` a la API y gráficas con Chart.js |
| `locustfile.py` | Pruebas de carga con Locust |

## Endpoints

| Método | Ruta | Descripción |
| --- | --- | --- |
| GET | `/productos` | Lista el inventario de `productos.csv` |
| GET | `/productos/{id}` | Consulta un producto |
| POST | `/productos` | Agrega un producto al CSV |
| POST | `/productos/{id}` | Compra un producto y registra la venta |
| DELETE | `/productos/{id}` | Elimina un producto del CSV |
| GET | `/dashboard/kpis` | Indicadores calculados con Pandas |
| GET | `/dashboard/ventas-por-producto` | Ingresos y unidades por producto |
| GET | `/dashboard/ventas-por-fecha` | Ingresos por día |

## Cómo ejecutarlo

1. Instalar dependencias:
   ```
   python -m pip install fastapi uvicorn pandas
   ```
2. Encender la API:
   ```
   python -m uvicorn main:app --reload
   ```
3. Abrir `index.html` con Live Server (o con doble clic).
