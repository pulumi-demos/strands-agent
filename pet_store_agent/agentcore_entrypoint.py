# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

import logging
import sys
import os
from bedrock_agentcore.runtime import BedrockAgentCoreApp
import pet_store_agent

# Configure logging to stdout for CloudWatch
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    stream=sys.stdout
)
logger = logging.getLogger(__name__)

app = BedrockAgentCoreApp()

# Global agent instance (lazy initialization)
_agent = None

def get_agent():
    """Lazy initialization of agent"""
    global _agent
    if _agent is None:
        logger.info("Initializing Strands agent...")
        _agent = pet_store_agent.create_agent()
        logger.info("Strands agent initialized successfully")
    return _agent

@app.entrypoint
def handler(payload):
    """AgentCore handler function"""
    try:
        logger.info(f"Handler invoked with payload: {payload}")
        prompt = payload.get('prompt', 'A new user is asking about the price of Doggy Delights?')
        logger.info(f"Processing prompt: {prompt}")
        
        agent = get_agent()
        result = agent(prompt)
        
        logger.info(f"Agent returned result: {result}")
        return str(result)
    except Exception as e:
        logger.error(f"Error in handler: {e}", exc_info=True)
        return {
            "status": "Error",
            "message": "We are sorry for the technical difficulties we are currently facing."
        }

if __name__ == "__main__":
    logger.info("=== Starting AgentCore application ===")
    logger.info(f"Python version: {sys.version}")
    logger.info(f"Environment variables: KNOWLEDGE_BASE_1_ID={os.environ.get('KNOWLEDGE_BASE_1_ID')}")
    logger.info(f"Environment variables: KNOWLEDGE_BASE_2_ID={os.environ.get('KNOWLEDGE_BASE_2_ID')}")
    logger.info(f"Environment variables: SYSTEM_FUNCTION_1_NAME={os.environ.get('SYSTEM_FUNCTION_1_NAME')}")
    logger.info(f"Environment variables: SYSTEM_FUNCTION_2_NAME={os.environ.get('SYSTEM_FUNCTION_2_NAME')}")
    try:
        logger.info("Calling app.run()...")
        app.run()
    except Exception as e:
        logger.error(f"Failed to start app: {e}", exc_info=True)
        sys.exit(1)