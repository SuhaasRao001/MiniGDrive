import os
import math
import httpx
import logging
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.middleware.cors import CORSMiddleware

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("gateway")

PORT = int(os.environ.get("PORT", "3000"))
MASTER_URL = os.environ.get("MASTER_URL", "http://localhost:8000")
CHUNK_SIZE = 1024 * 1024 # 1 MB chunks

app = FastAPI(title="DFS Gateway API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.post("/upload")
async def upload_file(file: UploadFile = File(...)):
    """Handles file upload from frontend, splitting and distributing to data nodes."""
    content = await file.read()
    file_size = len(content)
    num_chunks = math.ceil(file_size / CHUNK_SIZE)
    if num_chunks == 0:
        num_chunks = 1 # Handle empty files
        
    logger.info(f"Uploading {file.filename} ({file_size} bytes, {num_chunks} chunks)")

    async with httpx.AsyncClient() as client:
        # 1. Ask Master for allocation
        try:
            alloc_response = await client.post(f"{MASTER_URL}/file/upload/allocate", json={
                "filepath": file.filename,
                "num_chunks": num_chunks
            })
            if alloc_response.status_code != 200:
                raise HTTPException(status_code=500, detail=alloc_response.text)
            alloc_data = alloc_response.json()
        except Exception as e:
            logger.error(f"Failed to allocate with master: {e}")
            raise HTTPException(status_code=500, detail="Master Node allocation failed")
            
        allocation = alloc_data["allocation"]
        
        # 2. Upload chunks to Data Nodes
        for i in range(num_chunks):
            start = i * CHUNK_SIZE
            end = start + CHUNK_SIZE
            chunk_data = content[start:end]
            
            chunk_id = allocation[i]["chunk_id"]
            data_node_ports = allocation[i]["data_nodes"]
            
            # Upload to all assigned replicas
            for node_port in data_node_ports:
                node_url = f"http://localhost:{node_port}/chunk/{chunk_id}"
                try:
                    # Upload file part using multipart
                    files = {'file': (chunk_id, chunk_data)}
                    res = await client.post(node_url, files=files)
                    if res.status_code != 200:
                        logger.error(f"Failed to upload chunk {chunk_id} to port {node_port}")
                except Exception as e:
                    logger.error(f"Error uploading chunk {chunk_id} to port {node_port}: {e}")
                    
        return {"status": "success", "filename": file.filename}

@app.get("/files")
async def list_files():
    """Proxy to list files from Master."""
    async with httpx.AsyncClient() as client:
        try:
            res = await client.get(f"{MASTER_URL}/files")
            return res.json()
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Failed to reach master: {e}")

@app.get("/download/{filename}")
async def download_file(filename: str):
    """Downloads a file by fetching all its chunks and streaming them."""
    # Use a separate client just for the locate call
    async with httpx.AsyncClient() as locate_client:
        try:
            locate_res = await locate_client.get(f"{MASTER_URL}/file/download/locate", params={"filepath": filename})
            if locate_res.status_code == 404:
                raise HTTPException(status_code=404, detail="File not found")
            locate_data = locate_res.json()
        except HTTPException:
            raise
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Error contacting master: {e}")

    chunks = locate_data["chunks"]

    # IMPORTANT: The httpx client MUST be created inside the generator.
    # If created outside, it closes when this function returns (before
    # StreamingResponse consumes the generator), producing a 0B file.
    async def file_streamer():
        async with httpx.AsyncClient() as stream_client:
            for chunk_info in chunks:
                chunk_id = chunk_info["chunk_id"]
                data_nodes = chunk_info["data_nodes"]

                chunk_fetched = False
                for node_port in data_nodes:
                    node_url = f"http://localhost:{node_port}/chunk/{chunk_id}"
                    try:
                        res = await stream_client.get(node_url)
                        if res.status_code == 200:
                            yield res.content
                            chunk_fetched = True
                            break
                    except Exception:
                        continue

                if not chunk_fetched:
                    logger.error(f"Could not fetch chunk {chunk_id} from any node")
                    break

    return StreamingResponse(file_streamer(), media_type="application/octet-stream", headers={
        "Content-Disposition": f"attachment; filename={filename}"
    })

@app.delete("/file/{filename}")
async def delete_file(filename: str):
    async with httpx.AsyncClient() as client:
        try:
            # First locate chunks to delete them from data nodes
            locate_res = await client.get(f"{MASTER_URL}/file/download/locate", params={"filepath": filename})
            if locate_res.status_code == 200:
                chunks = locate_res.json()["chunks"]
                for chunk_info in chunks:
                    chunk_id = chunk_info["chunk_id"]
                    for node_port in chunk_info["data_nodes"]:
                        try:
                            await client.delete(f"http://localhost:{node_port}/chunk/{chunk_id}")
                        except:
                            pass
            
            # Then delete from master
            res = await client.delete(f"{MASTER_URL}/file", params={"filepath": filename})
            if res.status_code == 404:
                raise HTTPException(status_code=404, detail="File not found")
            return {"status": "deleted"}
        except HTTPException:
            raise
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Error during deletion: {e}")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=PORT, reload=True)
