import pandas as pd
import requests
import io
import zipfile

SYMBOL = "SOLUSDT"
YEARS = range(2021, 2027)  # De 2022 a 2026
MONTHS = [f"{m:02d}" for m in range(1, 13)]

def download_binance_metrics(symbol, years, months):
    dfs_oi = []
    
    for year in years:
        for month in months:
            # Ruta alternativa de métricas diarias consolidadas en Binance Vision
            urls_to_try = [
                f"https://data.binance.vision/data/futures/um/monthly/metrics/{symbol}/{symbol}-metrics-{year}-{month}.zip",
                f"https://data.binance.vision/data/futures/um/daily/metrics/{symbol}/{symbol}-metrics-{year}-{month}-01.zip"
            ]
            
            for url in urls_to_try:
                response = requests.get(url)
                if response.status_code == 200:
                    try:
                        with zipfile.ZipFile(io.BytesIO(response.content)) as z:
                            csv_name = z.namelist()[0]
                            with z.open(csv_name) as f:
                                df = pd.read_csv(f)
                                dfs_oi.append(df)
                        print(f"Descargado exitosamente OI: {year}-{month}")
                        break
                    except Exception as e:
                        continue
                
    if not dfs_oi:
        print("⚠️ No se pudieron descargar métricas mensuales de OI desde Binance Vision.")
        return pd.DataFrame()
        
    df_full = pd.concat(dfs_oi, ignore_index=True)
    
    # Identificación flexible de la columna temporal
    time_col = [c for c in df_full.columns if 'time' in c.lower() or 'date' in c.lower()][0]
    
    # Conversión robusta de fecha (milisegundos o string)
    if pd.api.types.is_numeric_dtype(df_full[time_col]):
        df_full['datetime'] = pd.to_datetime(df_full[time_col], unit='ms', utc=True)
    else:
        df_full['datetime'] = pd.to_datetime(df_full[time_col], utc=True)
        
    df_full['date'] = df_full['datetime'].dt.strftime('%Y-%m-%d')
    
    # Cut-off 23:59:59 UTC (tomar el último snapshot diario)
    df_daily = df_full.sort_values('datetime').groupby('date').last().reset_index()
    
    # Identificar columna de Open Interest (sum_open_interest_value o sum_open_interest)
    oi_cols = [c for c in df_daily.columns if 'open_interest' in c.lower()]
    target_col = 'sum_open_interest_value' if 'sum_open_interest_value' in oi_cols else oi_cols[0]
    
    df_daily = df_daily[['date', target_col]].rename(columns={target_col: 'open_interest'})
    df_daily['open_interest'] = pd.to_numeric(df_daily['open_interest'], errors='coerce')
    
    return df_daily

def download_binance_funding(symbol, years, months):
    dfs_fr = []
    
    for year in years:
        for month in months:
            url = f"https://data.binance.vision/data/futures/um/monthly/fundingRate/{symbol}/{symbol}-fundingRate-{year}-{month}.zip"
            response = requests.get(url)
            
            if response.status_code == 200:
                try:
                    with zipfile.ZipFile(io.BytesIO(response.content)) as z:
                        csv_name = z.namelist()[0]
                        with z.open(csv_name) as f:
                            df = pd.read_csv(f)
                            dfs_fr.append(df)
                    print(f"Descargado exitosamente FR: {year}-{month}")
                except Exception as e:
                    print(f"Error procesando FR {year}-{month}: {e}")
            else:
                continue
                
    if not dfs_fr:
        print("⚠️ No se pudieron descargar archivos de Funding Rate.")
        return pd.DataFrame()

    df_full = pd.concat(dfs_fr, ignore_index=True)
    
    # Identificación flexible de columnas
    time_col = [c for c in df_full.columns if 'time' in c.lower() or 'date' in c.lower()][0]
    fr_col = [c for c in df_full.columns if 'funding' in c.lower() or 'rate' in c.lower()][0]

    if pd.api.types.is_numeric_dtype(df_full[time_col]):
        df_full['datetime'] = pd.to_datetime(df_full[time_col], unit='ms', utc=True)
    else:
        df_full['datetime'] = pd.to_datetime(df_full[time_col], utc=True)

    df_full['date'] = df_full['datetime'].dt.strftime('%Y-%m-%d')
    df_full[fr_col] = pd.to_numeric(df_full[fr_col], errors='coerce')
    
    # Agregación diaria por suma de las tasas de financiación del día
    df_daily = df_full.groupby('date')[fr_col].sum().reset_index()
    df_daily.rename(columns={fr_col: 'funding_rate'}, inplace=True)
    
    return df_daily

# --- EJECUCIÓN ---
print("--- 1. Descargando Open Interest (Métricas) ---")
df_oi = download_binance_metrics(SYMBOL, YEARS, MONTHS)

print("\n--- 2. Descargando Funding Rate ---")
df_fr = download_binance_funding(SYMBOL, YEARS, MONTHS)

if not df_oi.empty and not df_fr.empty:
    df_derivatives = pd.merge(df_oi, df_fr, on="date", how="inner").sort_values("date")

    # Z-Score móvil de 30 días respetando la regla past-only (shift=1)
    for col in ['open_interest', 'funding_rate']:
        mean = df_derivatives[col].shift(1).rolling(window=30).mean()
        std = df_derivatives[col].shift(1).rolling(window=30).std()
        df_derivatives[f'{col}_zscore'] = (df_derivatives[col] - mean) / std

    output_file = "sol_derivatives_5years.parquet"
    df_derivatives.to_parquet(output_file, index=False)
    print(f"\n✅ ¡Éxito! Dataset consolidado generado: {output_file}")
    print(f"Total de días registrados: {len(df_derivatives)}")
    print(df_derivatives.head())
else:
    print("\n❌ Error: Uno de los DataFrames sigue vacío. Revisa si Binance Vision publicó métricas para el símbolo especificado.")