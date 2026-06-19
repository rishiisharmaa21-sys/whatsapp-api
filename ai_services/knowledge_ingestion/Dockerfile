FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY data ./data
COPY start.sh ./start.sh

RUN chmod +x /app/start.sh

EXPOSE 8103

ENTRYPOINT ["/app/start.sh"]
