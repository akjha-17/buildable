FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1
WORKDIR /srv

# pyosmium (the OpenStreetMap reader) links to the system's expat, bz2, zlib and lz4 libraries; the slim
# image lacks expat. Found by the first region build inside the Cloud Run Job (17 Oct).
RUN apt-get update && apt-get install -y --no-install-recommends libexpat1 libbz2-1.0 zlib1g liblz4-1 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY onboarding ./onboarding
COPY regions ./regions
# The opening view's JAPAC layer (python -m onboarding.global_layers)
COPY global ./global

# The API by default. The onboarding Cloud Run Job uses the same image with the command
# `python -m onboarding.run` and the build's arguments (D4).
# Cloud Run sets PORT; default to 8080 for local runs.
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8080}"]
