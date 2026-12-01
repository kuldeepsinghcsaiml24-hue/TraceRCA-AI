import os

# Disable the real OTLP receiver during tests to avoid port conflicts.
# This must run before application settings are imported.
os.environ["OTEL_RECEIVER_ENABLED"] = "false"
