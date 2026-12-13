# Build from the repository root so the workspace package moche-common is in context:
#   docker build -f backend/lambdas/pm_api/Dockerfile -t moche-pm-api .
FROM public.ecr.aws/lambda/python:3.12

COPY backend/common /tmp/build/common
COPY backend/lambdas/pm_api /tmp/build/pm_api
RUN pip install --no-cache-dir /tmp/build/common /tmp/build/pm_api \
    && rm -rf /tmp/build

CMD ["moche_pm_api.handler.lambda_handler"]
