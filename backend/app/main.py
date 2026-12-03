import os
import asyncio
import sqlite3
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.database import db_manager
from prometheus_fastapi_instrumentator import Instrumentator

from app.extractors import whale_agent, news_agent, macro_agent


async def task_whales():
    """Extract data from blockchain every 10 minutes"""
    while True:
        try:
            await asyncio.to_thread(whale_agent.process_and_save_whales)
        except Exception as e:
            print(f"Error in extract whale {e}")
        await asyncio.sleep(600)


async def task_news():
    """Extract financial news every 60 minutes"""
    while True:
        try:
            await asyncio.to_thread(news_agent.fetch_and_filter_news)
        except Exception as e:
            print(f"Error in extract of News: {e}")
        await asyncio.sleep(3600)


async def task_macro():
    """Extract macro indicators every 12 hours"""
    while True:
        try:
            await asyncio.to_thread(macro_agent.process_and_save_macro)
        except Exception as e:
            print(f"Error in extract macroEconomic: {e}")
        await asyncio.sleep(43200)


@asynccontextmanager
async def lifespan(app: FastAPI):
    db_manager.init_db()
    db_manager.init_macro_table()
    db_manager.init_whale_table()

    data_mode = os.getenv("DATA_MODE", "online").lower()
    tasks = []

    # En modo online corren los recolectores en segundo plano;
    # en modo offline (experimento) evitamos ruido de fondo en SQLite.
    if data_mode != "offline":
        tasks = [
            asyncio.create_task(task_whales()),
            asyncio.create_task(task_news()),
            asyncio.create_task(task_macro()),
        ]

    yield

    for t in tasks:
        t.cancel()


app = FastAPI(title="Solana Data API", lifespan=lifespan)

# Instrumentación para Prometheus (/metrics)
Instrumentator().instrument(app).expose(app)

origins = [
    "http://localhost:5173",
    "http://127.0.0.1:5173"
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)

DB_PATH = "app/database/market_data.db"


def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


### ENDPOINTS DE LA API (RUTAS)
@app.get("/")
def read_root():
    """Health check: confirma que la API está activa y muestra la variante IMPL."""
    return {
        "status": "online",
        "impl": os.getenv("IMPL", "a"),
        "data_mode": os.getenv("DATA_MODE", "online"),
        "message": "добро пожаловать",
        "data_endpoint": "/api/news"
    }


@app.get("/api/pipeline/extract")
async def run_extraction_pipeline():
    """
    Endpoint bajo prueba (SUT) para el experimento de la Práctica 4.
    Compara ejecución secuencial/bloqueante (IMPL=a) vs concurrente (IMPL=b)
    sobre los 3 agentes de extracción.
    """
    impl = os.getenv("IMPL", "a").lower()

    if impl == "a":
        # Variante A (Baseline): Ejecución secuencial y síncrona (bloquea el event loop)
        macro_res = macro_agent.fetch_real_macro_data()
        news_res = news_agent.fetch_and_filter_news(persist=False)
        whale_res = whale_agent.fetch_free_onchain_whales()
    else:
        # Variante B (Optimizada): Ejecución concurrente no bloqueante con asyncio.gather
        macro_res, news_res, whale_res = await asyncio.gather(
            asyncio.to_thread(macro_agent.fetch_real_macro_data),
            asyncio.to_thread(news_agent.fetch_and_filter_news, False),
            asyncio.to_thread(whale_agent.fetch_free_onchain_whales),
        )

    return {
        "status": "success",
        "impl": impl,
        "counts": {
            "macro": len(macro_res),
            "news": len(news_res),
            "whales": len(whale_res),
        }
    }


@app.get("/api/news")
def get_latest_news():
    """Extrae las últimas 10 noticias de la base de datos."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute('''
            SELECT source, headline, impact, published_at
            FROM geopolitical_news
            ORDER BY id DESC
            LIMIT 10
        ''')
        rows = cursor.fetchall()
        conn.close()
        return {"status": "success", "data": [dict(row) for row in rows]}
    except Exception as e:
        return {"status": "error", "message": str(e)}


@app.get("/api/macro")
def get_macro_indicators():
    """Extrae los indicadores macro de la base de datos."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT indicator_name, actual_value, forecast_value, surprise, event_date, status 
            FROM macro_indicators 
            ORDER BY event_date ASC, indicator_name ASC
        """)
        rows = cursor.fetchall()
        conn.close()
        return {"status": "success", "data": [dict(row) for row in rows]}
    except Exception as e:
        return {"status": "error", "message": str(e)}


@app.get("/api/whales")
def get_whale_flows():
    """Extrae los flujos institucionales de la base de datos."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT direction, amount, exchange, timestamp
            FROM whale_flows
            ORDER BY timestamp DESC
            LIMIT 10
        """)
        rows = cursor.fetchall()
        conn.close()
        return {"status": "success", "data": [dict(row) for row in rows]}
    except Exception as e:
        return {"status": "error", "message": str(e)}
