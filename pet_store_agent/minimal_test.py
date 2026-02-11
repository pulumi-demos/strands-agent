#!/usr/bin/env python3
"""Minimal test entrypoint"""
import logging
import sys
from bedrock_agentcore.runtime import BedrockAgentCoreApp

logging.basicConfig(level=logging.INFO, stream=sys.stdout)
logger = logging.getLogger(__name__)

app = BedrockAgentCoreApp()

@app.entrypoint
def handler(payload):
    logger.info(f"Received: {payload}")
    return {"status": "success", "message": "Hello from minimal agent!"}

if __name__ == "__main__":
    logger.info("Starting minimal agent...")
    app.run()
