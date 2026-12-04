FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends git less \
    && rm -rf /var/lib/apt/lists/*

COPY base.patch /tmp/base.patch
RUN git clone https://github.com/marshmallow-code/marshmallow.git /app && cd /app && git checkout a38b7f6842042e65fd1a485ed152ca99f87880c0 \
    && git apply /tmp/base.patch && rm /tmp/base.patch \
    && rm -rf .git && git init -q && git add -A \
    && git -c user.name=ForgeBench -c user.email=forgebench@localhost commit -qm "Initial import" \
    && pip install --no-cache-dir -e . pytest==8.4.1 simplejson==4.3.0 flit-core==4.2.0
