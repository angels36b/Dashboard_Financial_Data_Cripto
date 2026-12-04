import subprocess
import sys
import time
import urllib.request

def run(cmd):
    subprocess.run(cmd, check=True)

def smoke():
    print("🔍 Ejecutando Smoke Test...")
    run(["docker", "compose", "up", "-d", "--build", "backend", "prometheus", "cadvisor"])
    time.sleep(4)
    with urllib.request.urlopen("http://127.0.0.1:8000/api/pipeline/extract") as r:
        assert r.status == 200
    with urllib.request.urlopen("http://127.0.0.1:9090/api/v1/targets") as r:
        body = r.read().decode("utf-8")
        assert '"health":"up"' in body
    print("✅ Smoke test superado: Backend y Prometheus operativos.")

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Uso: python manage.py [up | down | smoke | aa-test | experiment | analyze]")
        sys.exit(1)

    action = sys.argv[1]
    if action == "up":
        run(["docker", "compose", "up", "-d", "--build"])
    elif action == "down":
        run(["docker", "compose", "down"])
    elif action == "smoke":
        smoke()
    elif action == "aa-test":
        run([sys.executable, "runner/run_experiment.py", "--mode", "aa"])
        run([sys.executable, "analysis/analyze.py", "--mode", "aa"])
    elif action == "experiment":
        run([sys.executable, "runner/run_experiment.py", "--mode", "main"])
    elif action == "analyze":
        run([sys.executable, "analysis/analyze.py", "--mode", "main"])
    else:
        print(f"Comando desconocido: {action}")
        sys.exit(1)
