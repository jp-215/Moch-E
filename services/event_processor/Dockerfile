# Build from the repository root so the workspace package moche-common is in context:
#   docker build -f services/event_processor/Dockerfile -t moche-event-processor .
FROM public.ecr.aws/lambda/python:3.12

COPY services/common /tmp/build/services/common
COPY services/event_processor /tmp/build/services/event_processor
RUN pip install --no-cache-dir /tmp/build/services/common /tmp/build/services/event_processor \
    && rm -rf /tmp/build

CMD ["moche_event_processor.handler.lambda_handler"]
