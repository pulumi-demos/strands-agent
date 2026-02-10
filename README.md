# Strands Agents on AWS Bedrock AgentCore - Pulumi Infrastructure

## Overview

This Pulumi program provisions production-ready infrastructure for deploying Strands Agents to AWS Bedrock AgentCore. It adapts the notebook example and creates all necessary AWS resources using infrastructure as code.

## Getting Started

### Prerequisites
- AWS CLI configured with appropriate credentials
- Docker installed and running
- Pulumi CLI installed
- Python 3.13+
- UV package manager ([installation guide](https://docs.astral.sh/uv/getting-started/installation/))

### Setup

1. **Install dependencies**:
```bash
uv sync
```

2. **Configure AWS credentials**:
```bash
aws configure
```

3. **Login to Pulumi**:
```bash
pulumi login
```

4. **Initialize stack** (if needed):
```bash
pulumi stack init dev
```

5. **Preview infrastructure**:
```bash
pulumi preview
```

6. **Deploy infrastructure**:
```bash
pulumi up
```

## Architecture

The infrastructure includes:

### Core Components
- **AWS Bedrock AgentCore Runtime**: Containerized execution environment for the Strands Agent
- **ECR Repository**: Stores the ARM64 Docker image for the agent
- **Knowledge Bases (2)**: 
  - Product Information KB (OpenSearch Serverless)
  - Pet Care KB (OpenSearch Serverless)
- **Lambda Functions (2)**:
  - Inventory Management System
  - User Management System
- **S3 Bucket**: Code artifacts storage
- **IAM Roles & Policies**: Secure access control for all components

### Key Features
- **ARM64 Architecture**: Optimized for AWS Graviton processors
- **OpenTelemetry Integration**: Full observability with CloudWatch GenAI dashboard
- **Automated Docker Build**: Uses Pulumi Command provider for image building
- **Production Security**: Proper IAM roles, policies, and S3 bucket protection
- **UV Package Manager**: Maintains existing toolchain

## Resources Created

1. **IAM Roles**:
   - Lambda execution role
   - Knowledge Base access role
   - AgentCore runtime role

2. **Lambda Functions**:
   - `inventory-mgmt`: Manages product inventory (DD006, CM001, BP010)
   - `user-mgmt`: Handles user lookups by ID and email

3. **Bedrock Knowledge Bases**:
   - `product-info-kb`: Product catalog and specifications
   - `pet-care-kb`: Pet care advice and information

4. **Container Infrastructure**:
   - ECR repository with lifecycle policy (keeps last 5 images)
   - Docker Build provider for ARM64 image building
   - Inline Dockerfile with automatic ECR authentication
   - Multi-platform build support

5. **AgentCore Runtime**:
   - Container-based agent execution
   - Environment variables for KB and Lambda integration
   - 60-minute session lifetime
   - Public network mode

## Deployment

### Prerequisites
- AWS CLI configured with appropriate credentials
- Docker installed and running
- Pulumi CLI installed
- UV package manager (already configured)

### Deploy
```bash
# Preview changes
pulumi preview

# Deploy infrastructure
pulumi up

# Get outputs
pulumi stack output
```

### Key Outputs
- `agentcore_runtime_id`: Runtime ID for evaluation
- `agentcore_runtime_arn`: Full ARN of the runtime
- `agentcore_runtime_name`: "StrandsAgentCoreRuntime"
- `product_kb_id`: Product knowledge base ID
- `pet_care_kb_id`: Pet care knowledge base ID
- `inventory_lambda_name`: Inventory function name
- `user_lambda_name`: User function name
- `ecr_repository_url`: Container image repository
- `solution_access_role_arn`: AgentCore IAM role ARN

## Agent Capabilities

The deployed agent handles:
- **Product Queries**: Retrieves product info from knowledge base
- **Inventory Checks**: Real-time inventory via Lambda
- **User Management**: Customer lookup and subscription status
- **Pet Care Advice**: Provides advice to subscribed customers
- **Order Processing**: Calculates pricing, discounts, and shipping
- **Business Rules**:
  - 15% discount on orders over $300
  - 10% multi-unit discount
  - Free shipping on orders $75+
  - Inventory replenishment flagging

## Observability

The agent includes full OpenTelemetry instrumentation:
- **Log Group**: `agents/strands-agent-logs`
- **Metric Namespace**: `agents`
- **Service Name**: `strands-agent`
- **Dashboard**: CloudWatch GenAI Observability

## Next Steps

### Before Testing
1. **OpenSearch Serverless Collection**:
   - Collection name: `strands-pet-store` (automatically created)
   - Indices: `product_info_index` and `pet_care_index` (automatically created)
   
2. **Sync Knowledge Bases**:
   - Upload product data to Product KB
   - Upload pet care data to Pet Care KB
   - Trigger ingestion in AWS Console

3. **Test Lambda Functions**:
   ```bash
   aws lambda invoke --function-name $(pulumi stack output inventory_lambda_name) \
     --payload '{"function":"getInventory","parameters":[]}' response.json
   ```

### Enhancements for Competition
- **Add Guardrails**: Implement Bedrock Guardrails for responsible AI
- **Optimize Prompts**: Refine system prompt for better reasoning
- **Parallel Processing**: Implement concurrent tool calls
- **Model Tuning**: Test different foundation models (Nova Pro, Claude, etc.)
- **Retrieval Optimization**: Tune KB parameters for better relevance
- **Multi-Agent Architecture**: Consider agent collaboration patterns

## Testing

Invoke the agent runtime:
```python
import boto3
import json
import uuid

client = boto3.client('bedrock-agentcore')
response = client.invoke_agent_runtime(
    agentRuntimeArn='<runtime-arn>',
    qualifier='DEFAULT',
    traceId=str(uuid.uuid4()),
    contentType='application/json',
    payload=json.dumps({
        "prompt": "A new user is asking about the price of Doggy Delights"
    })
)
```

## Cleanup

```bash
pulumi destroy
```

## Notes

- The single OpenSearch Serverless collection `strands-pet-store` hosts both knowledge base indices
- The agent code is located in the `pet_store_agent` directory
- Docker build uses ARM64 platform for optimal AgentCore performance
- All resources are tagged and follow AWS best practices
