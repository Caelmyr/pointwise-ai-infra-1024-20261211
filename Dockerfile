FROM python:3.11-slim
WORKDIR /aisle
COPY . .
ENV PYTHONPATH=/aisle/src PYTHONDONTWRITEBYTECODE=1
CMD ["python3", "-m", "aislecheck", "serve", "--host", "0.0.0.0"]
