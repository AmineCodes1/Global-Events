FROM python:3.11.18-slim-trixie
WORKDIR /app
COPY app.py /app/app.py
RUN pip install --no-cache-dir fastapi==0.118.0 uvicorn==0.37.0
EXPOSE 9000
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "9000", "--no-access-log"]
