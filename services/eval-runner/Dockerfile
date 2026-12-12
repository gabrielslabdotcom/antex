FROM python:3.12-slim
WORKDIR /app
RUN groupadd -g 10001 antex && useradd -u 10001 -g antex -s /usr/sbin/nologin -M antex
COPY libs/antex_core ./libs/antex_core
COPY schemas ./schemas
COPY services/eval-runner/adapters ./adapters
COPY services/eval-runner/corpus ./corpus
COPY services/eval-runner/tool_client.py ./tool_client.py
COPY services/eval-runner/limits.py ./limits.py
COPY services/eval-runner/provider_json.py ./provider_json.py
COPY services/eval-runner/scoring.py ./scoring.py
COPY services/eval-runner/exit_codes.py ./exit_codes.py
COPY services/eval-runner/harness.py ./harness.py
COPY services/eval-runner/main.py ./main.py
COPY VERSION ./VERSION
ARG ANTEX_GIT_SHA=UNKNOWN
ENV ANTEX_GIT_SHA=${ANTEX_GIT_SHA}
ENV ANTEX_APPLIANCE_VERSION=0.4.2
ENV PYTHONPATH=/app:/app/libs
RUN mkdir -p /data/eval && chown antex:antex /data/eval
USER 10001:10001
CMD ["python3", "main.py"]
