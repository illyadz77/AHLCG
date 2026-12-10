# Arkham Horror Support: la web del constructor y un pequeño servidor para guardar mazos y campañas
FROM python:3.12-alpine
LABEL org.opencontainers.image.title="Arkham Horror Support"
WORKDIR /app
COPY docker/server.py /app/server.py
COPY web/ /app/web/
COPY VERSION /app/VERSION
RUN mkdir -p /data /app/web/guias
ENV AHLCG_WEB=/app/web AHLCG_DATA=/data AHLCG_PORT=8080 PYTHONUNBUFFERED=1
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s CMD wget -qO- http://127.0.0.1:8080/healthz || exit 1
# Arranca como root solo para ajustar los permisos de /data y pasa al usuario PUID:PGID
CMD ["python3", "/app/server.py"]
