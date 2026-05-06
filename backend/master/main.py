import os
import sys
import json
import uuid
import time
import logging
from typing import List, Dict
from pydantic import BaseModel
from fastapi import FastAPI, HTTPException, BackgroundTasks
from contextlib import asynccontextmanager
import asyncio

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("master_node")

PORT = int(os.environ.get("PORT", "8000"))
STATE_FILE = "master_state.json"
REPLICATION_FACTOR = 2

# State variables
# Data Nodes: { node_id: {"port": int, "last_heartbeat": float, "chunks": [chunk_ids]} }
active_nodes: Dict[str, dict] = {}
# File Namespace: { filepath: { "size": int, "chunks": [chunk_ids] } }
file_namespace: Dict[str, dict] = {}

def load_state():
    global file_namespace
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r") as f:
                data = json.load(f)
                file_namespace = data.get("file_namespace", {})
                logger.info("Master state loaded from disk.")
        except Exception as e:
            logger.error(f"Error loading state: {e}")

def save_state():
    with open(STATE_FILE, "w") as f:
        json.dump({"file_namespace": file_namespace}, f, indent=2)

async def check_node_health():
    """Periodically remove nodes that haven't sent a heartbeat recently."""
    while True:
        now = time.time()
        dead_nodes = []
        for node_id, info in active_nodes.items():
            if now - info["last_heartbeat"] > 15: # Timeout after 15 seconds
                dead_nodes.append(node_id)
        
        for node_id in dead_nodes:
            logger.warning(f"Data Node {node_id} is considered dead.")
            del active_nodes[node_id]
        
        await asyncio.sleep(5)

@asynccontextmanager
async def lifespan(app: FastAPI):
    load_state()
    health_task = asyncio.create_task(check_node_health())
    yield
    save_state()
    health_task.cancel()

app = FastAPI(lifespan=lifespan, title="Master Node")

class HeartbeatPayload(BaseModel):
    node_id: str
    port: int
    status: str
    chunks: List[str]

@app.post("/heartbeat")
async def receive_heartbeat(payload: HeartbeatPayload):
    active_nodes[payload.node_id] = {
        "port": payload.port,
        "last_heartbeat": time.time(),
        "chunks": payload.chunks,
    }
    return {"status": "ack"}

class FileAllocateRequest(BaseModel):
    filepath: str
    num_chunks: int

@app.post("/file/upload/allocate")
async def allocate_chunks(req: FileAllocateRequest):
    """Allocates chunk IDs and targets for a new file upload."""
    if len(active_nodes) == 0:
        raise HTTPException(status_code=503, detail="No active data nodes available")
    
    # Simple allocation: round robin or random. Here we just pick available nodes.
    # For each chunk, assign to REPLICATION_FACTOR nodes
    available_nodes_ids = list(active_nodes.keys())
    
    chunk_allocation = []
    chunk_ids = []
    
    for i in range(req.num_chunks):
        chunk_id = str(uuid.uuid4())
        chunk_ids.append(chunk_id)
        
        # Select nodes for this chunk (wrap around if not enough nodes)
        # In a real DFS, we'd pick nodes with most free space
        assigned_nodes = []
        for j in range(min(REPLICATION_FACTOR, len(available_nodes_ids))):
            node_idx = (i + j) % len(available_nodes_ids)
            assigned_nodes.append(active_nodes[available_nodes_ids[node_idx]]["port"])
        
        chunk_allocation.append({
            "chunk_id": chunk_id,
            "data_nodes": assigned_nodes # Sending ports so gateway knows where to connect
        })
    
    # Save to namespace
    file_namespace[req.filepath] = {
        "chunks": chunk_ids
    }
    save_state()
    
    return {"filepath": req.filepath, "allocation": chunk_allocation}

@app.get("/file/download/locate")
async def locate_file(filepath: str):
    """Returns the chunks and where to find them."""
    if filepath not in file_namespace:
        raise HTTPException(status_code=404, detail="File not found")
        
    file_info = file_namespace[filepath]
    chunk_locations = []
    
    for chunk_id in file_info["chunks"]:
        # Find which nodes currently have this chunk
        nodes_with_chunk = []
        for node_id, node_info in active_nodes.items():
            if chunk_id in node_info["chunks"]:
                nodes_with_chunk.append(node_info["port"])
        
        chunk_locations.append({
            "chunk_id": chunk_id,
            "data_nodes": nodes_with_chunk
        })
        
    return {"filepath": filepath, "chunks": chunk_locations}
    
@app.get("/files")
async def list_files():
    """List all files in the namespace."""
    return {"files": list(file_namespace.keys())}
    
@app.delete("/file")
async def delete_file(filepath: str):
    if filepath in file_namespace:
        del file_namespace[filepath]
        save_state()
        return {"status": "deleted"}
    raise HTTPException(status_code=404, detail="File not found")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=PORT, reload=True)
