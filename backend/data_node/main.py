import os
import uuid
import httpx
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.responses import FileResponse
import asyncio

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("data_node")

# Configuration from Environment Variables
NODE_ID = os.environ.get("NODE_ID", str(uuid.uuid4())[:8])
PORT = int(os.environ.get("PORT", "8001"))
MASTER_URL = os.environ.get("MASTER_URL", "http://localhost:8000")
STORAGE_DIR = f"storage_data_node_{PORT}"

os.makedirs(STORAGE_DIR, exist_ok=True)

async def heartbeat_loop():
    """Periodically sends heartbeats to the Master Node."""
    async with httpx.AsyncClient() as client:
        while True:
            try:
                # Get list of stored chunks
                chunks = os.listdir(STORAGE_DIR)
                payload = {
                    "node_id": NODE_ID,
                    "port": PORT,
                    "status": "active",
                    "chunks": chunks
                }
                response = await client.post(f"{MASTER_URL}/heartbeat", json=payload)
                logger.info(f"Heartbeat sent to master: {response.status_code}")
            except Exception as e:
                logger.error(f"Failed to send heartbeat to master: {e}")
            await asyncio.sleep(5)  # Send heartbeat every 5 seconds

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: Run heartbeat loop in background
    heartbeat_task = asyncio.create_task(heartbeat_loop())
    yield
    # Shutdown
    heartbeat_task.cancel()

app = FastAPI(lifespan=lifespan, title=f"Data Node {NODE_ID}")

@app.get("/")
def root():
    return {"status": "ok", "node_id": NODE_ID, "chunks_count": len(os.listdir(STORAGE_DIR))}

@app.post("/chunk/{chunk_id}")
async def upload_chunk(chunk_id: str, file: UploadFile = File(...)):
    """Upload a chunk to this data node."""
    chunk_path = os.path.join(STORAGE_DIR, chunk_id)
    try:
        with open(chunk_path, "wb") as f:
            content = await file.read()
            f.write(content)
        return {"status": "success", "chunk_id": chunk_id, "size": len(content)}
    except Exception as e:
        logger.error(f"Failed to save chunk {chunk_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to save chunk")

@app.get("/chunk/{chunk_id}")
async def download_chunk(chunk_id: str):
    """Download a chunk from this data node."""
    chunk_path = os.path.join(STORAGE_DIR, chunk_id)
    if not os.path.exists(chunk_path):
        raise HTTPException(status_code=404, detail="Chunk not found")
    return FileResponse(chunk_path)

@app.delete("/chunk/{chunk_id}")
async def delete_chunk(chunk_id: str):
    """Delete a chunk from this data node."""
    chunk_path = os.path.join(STORAGE_DIR, chunk_id)
    if os.path.exists(chunk_path):
        os.remove(chunk_path)
        return {"status": "deleted", "chunk_id": chunk_id}
    raise HTTPException(status_code=404, detail="Chunk not found")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=PORT, reload=True)
