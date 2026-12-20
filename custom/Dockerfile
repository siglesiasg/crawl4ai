# Official 0.9.6 image with only the files of the wait_for_challenge fix
# replaced (they are identical to v0.9.6 in the base image, apart from it).
ARG BASE_IMAGE
FROM ${BASE_IMAGE}
ARG SITE=/usr/local/lib/python3.12/site-packages/crawl4ai
COPY --chmod=644 crawl4ai/antibot_detector.py crawl4ai/async_configs.py crawl4ai/async_crawler_strategy.py ${SITE}/
COPY --chmod=444 deploy/docker/api.py deploy/docker/config.yml /app/
USER root
RUN python -m compileall -q ${SITE}/antibot_detector.py ${SITE}/async_configs.py ${SITE}/async_crawler_strategy.py
USER appuser
