import requests
import pandas as pd
from pathlib import Path
from dotenv import load_dotenv
import os

load_dotenv(Path(__file__).parent.parent.parent / '.env')
COINGLASS_API_KEY = os.getenv('COINGLASS_API_KEY')

FECHA_INICIO = '2021-09-12'
BASE_URL = "https://open-api-v4.coinglass.com"

def descargar_coinglass(endpoint, params, nombre):
    headers = {
        "accept": "application/json",
        "CG-API-KEY": COINGLASS_API_KEY
    }
    response = requests.get(f"{BASE_URL}{endpoint}", headers=headers, params=params)
    
    # 🔍 DIAGNÓSTICO
    print(f"--- {nombre} ---")
    print(f"URL: {response.url}")
    print(f"Status: {response.status_code}")
    print(f"Respuesta: {response.text[:300]}")
    print()
    
    if response.status_code != 200:
        return pd.DataFrame()
    
    data = response.json()
    if 'data' not in data:
        print(f"⚠️ No hay 'data' en la respuesta")
        return pd.DataFrame()
    
    df = pd.DataFrame(data['data'])
    df.columns = ['date', nombre]
    df['date'] = pd.to_datetime(df['date'], unit='ms')
    df[nombre] = pd.to_numeric(df[nombre], errors='coerce')
    return df.dropna().sort_values('date').reset_index(drop=True)

def descargar_open_interest(symbol, nombre):
    endpoint = "/api/futures/open-interest/history"
    params = {"exchange": "Binance", "symbol": symbol, "interval": "1d"}
    return descargar_coinglass(endpoint, params, nombre)

def descargar_funding_rate(symbol, nombre):
    endpoint = "/api/futures/funding-rate/history"
    params = {"exchange": "Binance", "symbol": symbol, "interval": "1d"}
    return descargar_coinglass(endpoint, params, nombre)

if __name__ == "__main__":
    df_btc_oi = descargar_open_interest("BTCUSDT", "btc_open_interest")
    df_sol_oi = descargar_open_interest("SOLUSDT", "sol_open_interest")
    df_btc_fr = descargar_funding_rate("BTCUSDT", "btc_funding_rate")
    df_sol_fr = descargar_funding_rate("SOLUSDT", "sol_funding_rate")
    
    dfs = [df_btc_oi, df_sol_oi, df_btc_fr, df_sol_fr]
    dfs = [df[df['date'] >= FECHA_INICIO].reset_index(drop=True) for df in dfs if not df.empty]
    
    df_derivados = dfs[0]
    for df in dfs[1:]:
        df_derivados = pd.merge(df_derivados, df, on='date', how='outer')
    
    df_derivados = df_derivados.sort_values('date').ffill()
    df_derivados.to_csv('derivados_coinglass.csv', index=False)
    print(df_derivados.head())