# Build from the repository root so the workspace package moche-common is in context:
#   docker build -f backend/lambdas/event_processor/Dockerfile -t moche-event-processor .
FROM public.ecr.aws/lambda/python:3.12

COPY backend/common /tmp/build/common
COPY backend/lambdas/event_processor /tmp/build/event_processor
RUN pip install --no-cache-dir /tmp/build/common /tmp/build/event_processor \
    && rm -rf /tmp/build

CMD ["moche_event_processor.handler.lambda_handler"]
