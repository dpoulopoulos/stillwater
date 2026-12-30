from fastapi import FastAPI

app = FastAPI(title="stillwater")


@app.get("/health")
def health() -> dict[str, str]:
    """Report that the app is up and serving."""
    return {"status": "ok"}
