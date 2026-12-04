FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends git less \
    && rm -rf /var/lib/apt/lists/*

COPY base.patch /tmp/base.patch
RUN git clone https://github.com/pallets/click.git /app && cd /app && git checkout cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 \
    && git apply /tmp/base.patch && rm /tmp/base.patch \
    && rm -rf .git && git init -q && git add -A \
    && git -c user.name=ForgeBench -c user.email=forgebench@localhost commit -qm "Initial import" \
    && pip install --no-cache-dir -e . pytest==8.4.1
