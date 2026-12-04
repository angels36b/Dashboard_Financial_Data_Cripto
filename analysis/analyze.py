import argparse
import json
from pathlib import Path
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]


def ci95(x):
    arr = np.asarray(x)
    if len(arr) < 2 or np.all(arr == arr[0]):
        return float(np.median(arr)), float(np.median(arr))
    res = stats.bootstrap((arr,), np.median, confidence_level=0.95, method="percentile", random_state=0)
    return float(res.confidence_interval.low), float(res.confidence_interval.high)



def cliffs_delta(a, b):
    return float(np.sign(np.subtract.outer(np.asarray(a), np.asarray(b))).mean())


def interpret_delta(d):
    ad = abs(d)
    if ad < 0.147:
        return "despreciable"
    elif ad < 0.33:
        return "pequeño"
    elif ad < 0.474:
        return "mediano"
    return "grande"


def load_runs(raw_dir: Path) -> pd.DataFrame:
    rows = []
    for m in sorted(raw_dir.glob("*.json")):
        meta = json.loads(m.read_text(encoding="utf-8"))
        stats_csv = raw_dir / f"{meta['run_id']}_stats.csv"
        if not stats_csv.exists():
            continue
        df_csv = pd.read_csv(stats_csv)
        agg = df_csv.query("Name == 'Aggregated'").iloc[0]
        rows.append({
            "run_id": meta["run_id"],
            **meta["params"],
            "rep": meta["repetition"],
            "started_at": meta["started_at"],
            "p50": float(agg["50%"]),
            "p95": float(agg["95%"]),
            "rps": float(agg["Requests/s"]),
            "fail": int(agg["Failure Count"]),
        })
    return pd.DataFrame(rows).sort_values("started_at").reset_index(drop=True)


def analyze_aa():
    raw_dir = ROOT / "results" / "aa_raw"
    df = load_runs(raw_dir)
    if df.empty:
        print("⚠️ No hay datos en results/aa_raw. Ejecuta primero: make aa-test")
        return

    out_dir = ROOT / "results" / "processed"
    out_dir.mkdir(parents=True, exist_ok=True)
    df.to_csv(out_dir / "aa_runs.csv", index=False)

    g1 = df.query("group == 'A1'")["p95"]
    g2 = df.query("group == 'A2'")["p95"]
    u, p = stats.mannwhitneyu(g1, g2, alternative="two-sided")
    delta = cliffs_delta(g1, g2)
    noise_iqr = df["p95"].quantile(0.75) - df["p95"].quantile(0.25)

    print("\n=== RESULTADOS DEL TEST A/A (CALIBRACIÓN DE RUIDO) ===")
    print(f"Mediana global p95: {df['p95'].median():.2f} ms | Ruido base (IQR): {noise_iqr:.2f} ms")
    print(f"Comparación A1 vs A2: Mann-Whitney p = {p:.4f} | Cliff's delta = {delta:+.3f} ({interpret_delta(delta)})")
    if p > 0.05:
        print("✅ Banco calibrado: No hay diferencia estadísticamente significativa entre grupos idénticos.")
    else:
        print("⚠️ Advertencia: Se detectó diferencia significativa en el test A/A; revisa procesos en segundo plano.")


def analyze_main():
    raw_dir = ROOT / "results" / "raw"
    df = load_runs(raw_dir)
    if df.empty:
        print("⚠️ No hay datos en results/raw. Ejecuta primero: make experiment")
        return

    out_dir = ROOT / "results" / "processed"
    out_dir.mkdir(parents=True, exist_ok=True)
    df.to_csv(out_dir / "runs.csv", index=False)

    print("\n=== RESUMEN ESTADÍSTICO POR CONFIGURACIÓN (p95 ms) ===")
    summary = (
        df.groupby(["impl", "users"])["p95"]
        .agg(
            median="median",
            iqr=lambda s: s.quantile(0.75) - s.quantile(0.25),
            ci95=ci95,
            n="count",
        )
    )
    print(summary)

    print("\n=== PRUEBAS DE HIPÓTESIS (IMPL=a vs IMPL=b) ===")
    for users, g in df.groupby("users"):
        a = g.query("impl == 'a'")["p95"]
        b = g.query("impl == 'b'")["p95"]
        u, p = stats.mannwhitneyu(a, b, alternative="two-sided")
        delta = cliffs_delta(a, b)
        print(
            f"Usuarios={users}: Mediana A={a.median():.1f}ms vs Mediana B={b.median():.1f}ms | "
            f"Mann-Whitney p={p:.4f} | Cliff's delta={delta:+.3f} ({interpret_delta(delta)})"
        )

    # Gráfico 1: Boxplot + puntos individuales de p95 por configuración
    plt.figure(figsize=(9, 5))
    configs = [f"impl={imp}\nu={u}" for imp, u in df.groupby(["impl", "users"]).groups.keys()]
    data_groups = [g["p95"].values for _, g in df.groupby(["impl", "users"])]

    plt.boxplot(data_groups, tick_labels=configs, showfliers=False)
    for idx, vals in enumerate(data_groups, 1):
        jitter = np.random.default_rng(42).normal(0, 0.04, size=len(vals))
        plt.scatter(np.repeat(idx, len(vals)) + jitter, vals, alpha=0.8, color="#0fb9b1", zorder=3)

    plt.title("Latencia p95 por implementación (Secuencial A vs Asíncrona B)")
    plt.ylabel("Latencia p95 (ms)")
    plt.grid(axis="y", linestyle="--", alpha=0.5)
    plt.tight_layout()
    plt.savefig(out_dir / "boxplot_p95.png", dpi=150)
    plt.close()

    # Gráfico 2: Estabilidad temporal (p95 vs orden de ejecución)
    plt.figure(figsize=(9, 4))
    for imp, g in df.groupby("impl"):
        plt.plot(g.index + 1, g["p95"], marker="o", linestyle="-", label=f"impl={imp}")
    plt.title("Estabilidad temporal: Latencia p95 vs Orden de corrida")
    plt.xlabel("Número secuencial de corrida")
    plt.ylabel("Latencia p95 (ms)")
    plt.legend()
    plt.grid(True, linestyle="--", alpha=0.5)
    plt.tight_layout()
    plt.savefig(out_dir / "stability_trend.png", dpi=150)
    plt.close()

    print(f"\n📊 Gráficos guardados en: {out_dir}/boxplot_p95.png y {out_dir}/stability_trend.png")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", default="main", choices=["main", "aa"])
    args = parser.parse_args()
    if args.mode == "aa":
        analyze_aa()
    else:
        analyze_main()
