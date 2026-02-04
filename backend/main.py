import threading
import time
import logging
import csv
from queue import Queue
from fastapi import FastAPI, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

from scanner import RealtimeScanner
from historic_scanner import HistoricScanner
from enricher import WhoisEnricher, EnrichmentWorker

# Configure Logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

app = FastAPI()

# Allow CORS for development (Frontend running on 5173, Backend on 8000)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, specify ["http://localhost:5173"]
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global State
class ServiceState:
    def __init__(self):
        self.is_running = False
        self.domain_queue = Queue()
        self.enricher = WhoisEnricher(output_file="../public/leads.csv")
        self.rt_scanner = None
        self.rt_thread = None
        self.hist_scanner = None
        self.hist_thread = None
        self.workers = []

state = ServiceState()

@app.get("/api/status")
def get_status():
    return {
        "is_running": state.is_running, 
        "queue_size": state.domain_queue.qsize()
    }

@app.post("/api/start")
def start_scan():
    if state.is_running:
        return {"status": "Already running"}

    logger.info("Starting Scanners via API...")
    state.is_running = True
    
    # 1. Start Workers (if not already alive - simplistic check)
    if not state.workers:
        for i in range(3):
            w = EnrichmentWorker(state.domain_queue, state.enricher)
            w.start()
            state.workers.append(w)

    # 2. Start Real-time Scanner
    state.rt_scanner = RealtimeScanner(state.domain_queue)
    state.rt_thread = threading.Thread(target=state.rt_scanner.start)
    state.rt_thread.daemon = True
    state.rt_thread.start()

    # 3. Start Historical Scanner
    state.hist_scanner = HistoricScanner(state.domain_queue)
    state.hist_thread = threading.Thread(target=state.hist_scanner.run_scan)
    state.hist_thread.daemon = True
    state.hist_thread.start()

    return {"status": "Started"}

@app.post("/api/stop")
def stop_scan():
    if not state.is_running:
        return {"status": "Not running"}

    logger.info("Stopping Scanners via API...")
    state.is_running = False
    
    if state.rt_scanner:
        state.rt_scanner.stop()
    
    # Historical scanner is harder to stop gracefully without logic changes, 
    # but strictly it will finish its current loop and stop if we added a check.
    # For MVP, we just let it finish or rely on daemon threads.
    
    return {"status": "Stopped"}

@app.get("/api/leads")
def get_leads():
    # Helper to return JSON data so frontend doesn't rely solely on CSV parsing
    # Reads the CSV and returns as JSON
    leads = []
    try:
        with open("../public/leads.csv", "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                leads.append(row)
        # Sort by timestamp desc
        leads.sort(key=lambda x: float(x.get('timestamp', 0)), reverse=True)
    except Exception as e:
        logger.error(f"Error reading csv: {e}")
        return []
    return leads

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)
