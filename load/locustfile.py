from locust import HttpUser, task, constant

class PipelineUser(HttpUser):
    wait_time = constant(0)

    @task
    def call_extract_pipeline(self):
        self.client.get("/api/pipeline/extract", name="/api/pipeline/extract")