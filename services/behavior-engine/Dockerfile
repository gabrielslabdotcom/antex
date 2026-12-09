FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app
WORKDIR /app
RUN groupadd -g 10001 antex && useradd -u 10001 -g antex -s /usr/sbin/nologin -M antex
COPY services/behavior-engine/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY libs/antex_core ./antex_core
COPY services/behavior-engine/main.py ./main.py
COPY config/threat-scoring-rules.v1.json /app/config/threat-scoring-rules.v1.json
USER 10001:10001
EXPOSE 9800
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "9800"]