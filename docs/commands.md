Run these commands in your TraceRCA PowerShell terminal to start the Docker containers:
docker start tracerca-postgres tracerca-redis tracerca-neo4j


Verify that all three are running:
docker ps


Then start your FastAPI backend:
uvicorn backend.app.main:app --reload


Keep that terminal open. Open a second PowerShell terminal for the dashboard and run:
cd "C:\Users\Kuldeeep Singh\TraceRCA-AI\frontend"
npm run dev



Set-Location "C:\Users\Kuldeeep Singh\TraceRCA-AI"
.\.venv\Scripts\Activate.ps1
python -m backend.app.telemetry.rca_worker


python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000