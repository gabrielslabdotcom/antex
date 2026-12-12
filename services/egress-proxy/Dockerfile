FROM python:3.12-slim
WORKDIR /app
RUN groupadd -g 10001 antex && useradd -u 10001 -g antex -s /usr/sbin/nologin -M antex
COPY services/egress-proxy/main.py ./main.py
RUN mkdir -p /data/egress && chown antex:antex /data/egress
USER 10001:10001
EXPOSE 3128
CMD ["python3", "main.py"]
