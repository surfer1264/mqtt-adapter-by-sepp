FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
RUN apt-get update && apt-get install -y --no-install-recommends nftables iproute2 && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir paho-mqtt==2.1.0
COPY grid_access.py access_store.py zha_identity.py cloud_mqtt_guard.py cloud_mqtt_probe.py wan_control.py bridge.py trace_monitor.py translator.py supervisor_api.py index.html LICENSE LICENSE_BSFAI /app/
CMD ["python", "/app/bridge.py"]
