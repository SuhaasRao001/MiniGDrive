import subprocess
import time
import sys
import os

def start_process(command, env_updates=None):
    env = os.environ.copy()
    if env_updates:
        env.update(env_updates)
    # create new process group so they don't die on terminal close instantly if not wanted, but here we want them to die when this script dies.
    return subprocess.Popen(command, env=env)

if __name__ == "__main__":
    processes = []
    try:
        print("Starting Master Node on port 8000...")
        processes.append(start_process([sys.executable, "-m", "uvicorn", "master.main:app", "--port", "8000"], {"PORT": "8000"}))
        
        time.sleep(2)
        
        print("Starting Data Node 1 on port 8001...")
        processes.append(start_process([sys.executable, "-m", "uvicorn", "data_node.main:app", "--port", "8001"], {"PORT": "8001", "NODE_ID": "node-1"}))
        
        print("Starting Data Node 2 on port 8002...")
        processes.append(start_process([sys.executable, "-m", "uvicorn", "data_node.main:app", "--port", "8002"], {"PORT": "8002", "NODE_ID": "node-2"}))
        
        print("Starting Data Node 3 on port 8003...")
        processes.append(start_process([sys.executable, "-m", "uvicorn", "data_node.main:app", "--port", "8003"], {"PORT": "8003", "NODE_ID": "node-3"}))
        
        time.sleep(2)
        
        print("Starting Gateway on port 3000...")
        processes.append(start_process([sys.executable, "-m", "uvicorn", "gateway.main:app", "--port", "3000"], {"PORT": "3000"}))

        print("\n=== All nodes started! Press Ctrl+C to stop ===\n")
        
        for p in processes:
            p.wait()
            
    except KeyboardInterrupt:
        print("\nStopping all nodes...")
        for p in processes:
            p.terminate()
        for p in processes:
            p.wait()
        print("Done.")
