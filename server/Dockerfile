FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1 WEBYARD_DATA=/data
WORKDIR /src
RUN pip install --no-cache-dir "fastapi>=0.115" "uvicorn[standard]>=0.30" "pydantic>=2.7" "python-multipart>=0.0.9" \
      "httpx>=0.27" "pillow>=11.3" "resvg-py>=0.3" "segno>=1.6" "mcp<2" "pytest>=8"
COPY pyproject.toml README.md LICENSE ./
COPY webyard ./webyard
COPY tests ./tests
RUN pip install --no-cache-dir --no-deps . \
 && useradd --uid 1000 --create-home webyard \
 && mkdir -p /data && chown webyard /data
USER webyard
EXPOSE 8780
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s \
  CMD python -c "import os,urllib.request;urllib.request.urlopen('http://127.0.0.1:%s/api/v1/health' % os.environ.get('WEBYARD_PORT','8780'))"
CMD ["webyard", "serve"]
