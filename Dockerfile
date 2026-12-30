FROM python:3.12-slim
WORKDIR /srv
COPY requirements*.txt ./
ARG HYBRID=false
RUN pip install --no-cache-dir -r requirements.txt && if [ "$HYBRID" = true ]; then pip install torch==2.9.1 --index-url https://download.pytorch.org/whl/cpu && pip install -r requirements-models.txt; fi
COPY app app
COPY frontend frontend
CMD ["uvicorn", "app.api:app", "--host", "0.0.0.0"]
