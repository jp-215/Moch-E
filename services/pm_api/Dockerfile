# Build from the repository root so the workspace package moche-common is in context:
#   docker build -f services/pm_api/Dockerfile -t moche-pm-api .
FROM public.ecr.aws/lambda/python:3.12

COPY services/common /tmp/build/services/common
COPY services/pm_api /tmp/build/services/pm_api
RUN pip install --no-cache-dir /tmp/build/services/common /tmp/build/services/pm_api \
    && rm -rf /tmp/build

CMD ["moche_pm_api.handler.lambda_handler"]
