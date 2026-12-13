# Build from the repository root so the workspace package moche-common is in context:
#   docker build -f backend/lambdas/dev_api/Dockerfile -t moche-dev-api .
FROM public.ecr.aws/lambda/python:3.12

COPY backend/common /tmp/build/common
COPY backend/lambdas/dev_api /tmp/build/dev_api
RUN pip install --no-cache-dir /tmp/build/common /tmp/build/dev_api \
    && rm -rf /tmp/build

CMD ["moche_dev_api.handler.lambda_handler"]
