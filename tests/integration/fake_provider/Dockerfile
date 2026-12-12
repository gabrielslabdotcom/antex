FROM python:3.12-slim
WORKDIR /app
COPY tests/integration/fake_provider/server.py ./server.py
USER nobody
ENV PORT=8089
EXPOSE 8089
CMD ["python3", "server.py"]
