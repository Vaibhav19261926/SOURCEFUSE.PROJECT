import socket
from fastapi import FastAPI

app = FastAPI()

@app.get("/")
def home():
    return {"message": "Hello from ECS Fargate", "host": socket.gethostname()}

@app.get("/health")
def health():
    return {"status": "ok"}