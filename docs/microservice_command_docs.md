Start Payment Service in normal mode in textbed

$env:PAYMENT_FAIL_MODE = "false"

$env:PYTHONPATH = "$PWD\services\payment-service\app;$PWD\shared"

python -m uvicorn main:app --app-dir ".\services\payment-service\app" --host 127.0.0.1 --port 8002


 Start Payment Service in fail mode in test bed 

$env:PAYMENT_FAIL_MODE = "true"

$env:PYTHONPATH = "$PWD\services\payment-service\app;$PWD\shared"

python -m uvicorn main:app --app-dir ".\services\payment-service\app" --host 127.0.0.1 --port 8002