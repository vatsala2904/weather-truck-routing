FROM node:24-alpine AS frontend
WORKDIR /app
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.13-slim
ENV PYTHONUNBUFFERED=1
WORKDIR /app/backend
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ ./
COPY --from=frontend /app/dist /app/frontend/dist
# Requests mostly wait on other APIs, so threads suit this better than more processes.
# Memory on the free 512 MB plan: one worker peaks near 255 MB with four heavy trips at once;
# two workers reached the limit and crashed. Four threads cap a burst, and recycling the worker
# every ~1,000 requests stops slow growth. Hosts can raise WEB_CONCURRENCY on bigger machines.
CMD ["sh", "-c", "gunicorn config.wsgi --bind 0.0.0.0:${PORT:-8000} --workers ${WEB_CONCURRENCY:-1} --threads 4 --timeout 120 --max-requests 1000 --max-requests-jitter 100"]
