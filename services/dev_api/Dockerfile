# Build from the repository root so the workspace package moche-common is in context:
#   docker build -f services/dev_api/Dockerfile -t moche-dev-api .
FROM public.ecr.aws/lambda/python:3.12

COPY services/common /tmp/build/services/common
COPY services/dev_api /tmp/build/services/dev_api
RUN pip install --no-cache-dir /tmp/build/services/common /tmp/build/services/dev_api \
    && rm -rf /tmp/build

CMD ["moche_dev_api.handler.lambda_handler"]
