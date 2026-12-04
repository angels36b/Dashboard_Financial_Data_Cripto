.PHONY: up down smoke aa-test experiment analyze

up:
	docker compose up -d --build

down:
	docker compose down

smoke:
	docker compose up -d --build backend prometheus cadvisor
	sleep 4
	curl -sf http://127.0.0.1:8000/api/pipeline/extract > /dev/null
	curl -sf http://127.0.0.1:9090/api/v1/targets | grep -q '"health":"up"'
	@echo "✅ Smoke test superado: Backend y Prometheus operativos."

aa-test:
	python runner/run_experiment.py --mode aa
	python analysis/analyze.py --mode aa

experiment:
	python runner/run_experiment.py --mode main

analyze:
	python analysis/analyze.py --mode main
