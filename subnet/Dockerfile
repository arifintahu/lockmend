FROM docker:28-cli AS docker
FROM python:3.12-slim-bookworm
COPY --from=docker /usr/local/bin/docker /usr/local/bin/docker
RUN pip install --no-cache-dir bittensor==11.3.17
WORKDIR /app
COPY checker checker
COPY subnet/*.py subnet/
ENV PYTHONUNBUFFERED=1
