FROM python:3.12-alpine
COPY weather/server.py /srv/server.py
COPY data_ext/weather_kmdt_2025-12.csv /data/weather_kmdt_2025-12.csv
EXPOSE 8080
CMD ["python", "/srv/server.py"]
