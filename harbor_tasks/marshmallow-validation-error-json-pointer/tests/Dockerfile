FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends less \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir pytest==8.4.1 flit-core==4.2.0 simplejson==4.3.0

WORKDIR /app

COPY . /tests/
