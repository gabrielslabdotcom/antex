FROM python:3.12-slim
WORKDIR /app
RUN groupadd -g 10001 antex && useradd -u 10001 -g antex -s /usr/sbin/nologin -M antex
COPY services/eval-runner/main.py ./main.py
RUN mkdir -p /data/eval && chown antex:antex /data/eval
USER 10001:10001
CMD ["python3", "main.py"]