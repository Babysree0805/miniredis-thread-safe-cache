FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    MINIREDIS_HOST=0.0.0.0 \
    MINIREDIS_PORT=5000 \
    MINIREDIS_CAPACITY=100

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app/ app/
COPY config.py run.py ./

EXPOSE 5000

CMD ["python", "run.py"]
