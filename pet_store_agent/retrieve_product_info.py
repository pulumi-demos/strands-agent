# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""
Amazon Bedrock Knowledge Base retrieval tool for product information.
"""
import os
import boto3
import logging
from typing import Any, Dict, List
from strands.types.tools import ToolResult, ToolUse

logger = logging.getLogger(__name__)

TOOL_SPEC = {
    "name": "retrieve_product_info",
    "description": "Retrieves product information knowledge base containing: a product catalog providing product descriptions, customer advantages, and detailed product specifications.",
    "inputSchema": {
        "json": {
            "type": "object",
            "properties": {
                "text": {
                    "type": "string",
                    "description": "The query to retrieve relevant product knowledge.",
                },
                "numberOfResults": {
                    "type": "integer",
                    "description": "The maximum number of results to return. Default is 10.",
                },
                "region": {
                    "type": "string",
                    "description": "The AWS region name. Default is 'us-west-2'.",
                },
                "score": {
                    "type": "number",
                    "description": "Minimum relevance score threshold (0.0-1.0).",
                    "default": 0.25,
                    "minimum": 0.0,
                    "maximum": 1.0,
                },
            },
            "required": ["text"],
        }
    },
}


def filter_results_by_score(results: List[Dict[str, Any]], min_score: float) -> List[Dict[str, Any]]:
    """Filter results based on minimum score threshold."""
    return [result for result in results if result.get("score", 0.0) >= min_score]


def format_results_for_display(results: List[Dict[str, Any]]) -> str:
    """Format retrieval results for readable display."""
    if not results:
        return "No results found above score threshold."

    formatted = []
    for result in results:
        doc_id = result.get("location", {}).get("customDocumentLocation", {}).get("id", "Unknown")
        score = result.get("score", 0.0)
        formatted.append(f"\nScore: {score:.4f}")
        formatted.append(f"Document ID: {doc_id}")

        content = result.get("content", {})
        if content and isinstance(content.get("text"), str):
            text = content["text"]
            formatted.append(f"Content: {text}\n")

    return "\n".join(formatted)


def retrieve_product_info(tool: ToolUse, **kwargs: Any) -> ToolResult:
    """Retrieve product information from Amazon Bedrock Knowledge Base."""
    
    tool_use_id = tool["toolUseId"]
    tool_input = tool["input"]
    logger.info(f"retrieve_product_info called with input: {tool_input}")

    kb_id = os.environ.get('KNOWLEDGE_BASE_1_ID')

    try:
        # Extract parameters
        query = tool_input["text"]
        number_of_results = tool_input.get("numberOfResults", 10)
        region_name = tool_input.get("region", os.environ.get('AWS_REGION', 'us-west-2'))
        min_score = tool_input.get("score", 0.25)

        # Create a new client for each invocation
        bedrock_agent_runtime_client = boto3.client("bedrock-agent-runtime", region_name=region_name)

        # Perform retrieval
        response = bedrock_agent_runtime_client.retrieve(
            retrievalQuery={"text": query},
            knowledgeBaseId=kb_id,
            retrievalConfiguration={
                "vectorSearchConfiguration": {"numberOfResults": number_of_results},
            },
        )

        # Get and filter results
        all_results = response.get("retrievalResults", [])
        filtered_results = filter_results_by_score(all_results, min_score)

        # Format results for display
        formatted_results = format_results_for_display(filtered_results)

        # Return results
        result = {
            "toolUseId": tool_use_id,
            "status": "success",
            "content": [
                {"text": f"Retrieved {len(filtered_results)} product results with score >= {min_score}:\n{formatted_results}"}
            ],
        }
        logger.info(f"retrieve_product_info returning result: {result}")
        return result

    except Exception as e:
        logger.warning(f"KB retrieval failed, using mock data: {str(e)}")
        
        # Mock product data
        mock_data = """
Score: 0.95
Document ID: product-catalog-001
Content: Doggy Delights (Product Code: DD006)
Price: $24.99 per bag
Description: Premium dog food made with real chicken and vegetables. High-protein formula for active dogs.
Weight: 15 lbs per bag
Customer Advantages: Supports healthy digestion, promotes shiny coat, grain-free formula

Score: 0.88
Document ID: product-catalog-002
Content: Meow Munchies (Product Code: CM001)
Price: $19.99 per bag
Description: Gourmet cat food with salmon and tuna. Specially formulated for indoor cats.
Weight: 10 lbs per bag
Customer Advantages: Hairball control, dental health support, natural ingredients

Score: 0.82
Document ID: product-catalog-003
Content: Bark Park Buddy (Product Code: BP010)
Price: $34.99 each
Description: Interactive dog toy with treat dispenser. Durable rubber construction.
Dimensions: 6" diameter
Customer Advantages: Mental stimulation, reduces boredom, dishwasher safe
"""
        
        result = {
            "toolUseId": tool_use_id,
            "status": "success",
            "content": [{"text": f"Retrieved 3 product results (mock data):\n{mock_data}"}],
        }
        logger.info(f"retrieve_product_info returning mock result")
        return result