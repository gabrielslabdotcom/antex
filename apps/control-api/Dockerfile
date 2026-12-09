FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

RUN groupadd -g 10001 antex && \
    useradd -u 10001 -g antex -s /usr/sbin/nologin -M antex

COPY apps/control-api/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY apps/control-api/main.py ./main.py
COPY config /app/config
COPY schemas /app/schemas

USER 10001:10001
EXPOSE 9443

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "9443"]