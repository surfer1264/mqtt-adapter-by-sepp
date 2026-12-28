FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
RUN pip install --no-cache-dir paho-mqtt==2.1.0
COPY bridge.py translator.py supervisor_api.py index.html LICENSE LICENSE_BSFAI /app/
CMD ["python", "/app/bridge.py"]
