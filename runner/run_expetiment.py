import argparse
import itertools
import json
import os
import platform
import random
import subprocess
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parents[1]


def sh(*args, env=None):
    return subprocess.run(
        args,
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
        env={**os.environ, **(env or {})},
    ).stdout.strip()


def safe_git(cmd, default="unknown"):
    try:
        return sh(*cmd)
    except Exception:
        return default


def build_manifest(run_id, params, rep, seed, mode):
    return {
        "run_id": run_id,
        "experiment_mode": mode,
        "params": params,
        "repetition": rep,
        "seed": seed,
        "git_commit": safe_git(["git", "rev-parse", "HEAD"]),
        "git_dirty": bool(safe_git(["git", "status", "--porcelain"], default="")),
        "images": sh("docker", "compose", "images", "--format", "json"),
        "host": {
            "os": platform.platform(),
            "cpu_count": os.cpu_count(),
            "machine": platform.machine(),
        },
        "started_at": datetime.now(timezone.utc).isoformat(),
    }


def run_locust(users, seconds, prefix):
    sh(
        "docker", "compose", "--profile", "run", "run", "--rm", "load",
        "-f", "/mnt/locust/locustfile.py",
        "--headless",
        "-u", str(users),
        "-r", str(users),
        "-t", f"{seconds}s",
        "--host", "http://backend:8000",
        "--csv", f"/results/{prefix}",
    )


def main():
    parser = argparse.ArgumentParser(description="Orquestador experimental Práctica 4")
    parser.add_argument("--config", default="configs/experiment.yaml", help="Ruta al YAML de configuración")
    parser.add_argument("--mode", default="main", choices=["main", "aa"], help="Modo: main (experimento) o aa (test A/A)")
    args = parser.parse_args()

    cfg = yaml.safe_load((ROOT / args.config).read_text(encoding="utf-8"))

    if args.mode == "aa":
        # Test A/A: 10 repeticiones idénticas de impl=a divididas aleatoriamente en grupos A1 y A2
        out_dir = ROOT / "results" / "aa_raw"
        plan = [
            {"impl": "a", "group": "A1" if r < 5 else "A2", "users": 40, "rep": r}
            for r in range(10)
        ]
    else:
        out_dir = ROOT / "results" / "raw"
        plan = [
            dict(zip(cfg["factors"].keys(), combo), rep=r)
            for combo in itertools.product(*cfg["factors"].values())
            for r in range(cfg["repetitions"])
        ]

    if cfg.get("randomize_order", True):
        random.Random(cfg["seed"]).shuffle(plan)

    out_dir.mkdir(parents=True, exist_ok=True)
    # Limpiar resultados previos de esa carpeta para no mezclar corridas viejas
    for old_file in out_dir.glob("*"):
        old_file.unlink()

    # Asegurar que prometheus y cadvisor estén arriba
    sh("docker", "compose", "up", "-d", "prometheus", "cadvisor")

    # Ajustar volumen de resultados temporalmente según modo
    print(f"🚀 Iniciando ejecución en modo [{args.mode.upper()}] - Total corridas: {len(plan)}")

    for i, p in enumerate(plan, 1):
        tag = p.get("group", p["impl"])
        run_id = f"{tag}_u{p['users']}_r{p['rep']}_{uuid.uuid4().hex[:6]}"
        print(f"\n[{i}/{len(plan)}] Ejecutando corrida: {run_id}")

        # Recreación limpia del SUT para eliminar estado residual
        sh(
            "docker", "compose", "up", "-d", "--force-recreate", "backend",
            env={"IMPL": p["impl"], "DATA_MODE": "offline"},
        )
        time.sleep(4)  # Esperar arranque de los 2 workers de uvicorn

        # Fase de calentamiento (no entra en el análisis)
        print(f"   -> Warmup ({cfg['warmup_seconds']}s)...")
        run_locust(p["users"], cfg["warmup_seconds"], f"warmup_{run_id}")

        # Fase de medición real
        print(f"   -> Medición ({cfg['duration_seconds']}s)...")
        run_locust(p["users"], cfg["duration_seconds"], run_id)

        # Si estamos en modo A/A, mover los archivos generados por Locust desde results/raw a results/aa_raw
        if args.mode == "aa":
            raw_default = ROOT / "results" / "raw"
            for f in raw_default.glob(f"*{run_id}*"):
                f.rename(out_dir / f.name)

        params = {k: v for k, v in p.items() if k != "rep"}
        manifest_data = build_manifest(run_id, params, p["rep"], cfg["seed"], args.mode)
        (out_dir / f"{run_id}.json").write_text(json.dumps(manifest_data, indent=2), encoding="utf-8")

    print("\n✅ Todas las corridas han finalizado correctamente.")


if __name__ == "__main__":
    main()
