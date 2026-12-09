FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app

WORKDIR /app

RUN groupadd -g 10001 antex && \
    useradd -u 10001 -g antex -s /usr/sbin/nologin -M antex

COPY services/event-pipeline/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY libs/antex_core ./antex_core
COPY services/event-pipeline/store.py ./store.py
COPY services/event-pipeline/main.py ./main.py
COPY schemas /app/schemas

RUN mkdir -p /data/events && chown -R antex:antex /data

USER 10001:10001
EXPOSE 9600

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "9600"]