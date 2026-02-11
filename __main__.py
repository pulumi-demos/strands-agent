"""Strands Pet Store Agent on AWS Bedrock Agents"""

from typing import Any
import json
import pulumi
import pulumi_aws as aws
import pulumi_aws_native as aws_native

current = aws.get_caller_identity()
region = aws.get_region()

# S3 Bucket
code_bucket = aws.s3.Bucket("code-bucket")

# IAM Role for Bedrock Agent
agent_role = aws.iam.Role("agent-role",
    assume_role_policy=pulumi.Output.all(region.name, current.account_id).apply(lambda args: json.dumps({
        "Version": "2012-10-17",
        "Statement": [{
            "Effect": "Allow",
            "Principal": {"Service": "bedrock.amazonaws.com"},
            "Action": "sts:AssumeRole",
            "Condition": {
                "StringEquals": {"aws:SourceAccount": args[1]},
                "ArnLike": {"aws:SourceArn": f"arn:aws:bedrock:{args[0]}:{args[1]}:agent/*"}
            }
        }]
    })))

aws.iam.RolePolicy("agent-policy",
    role=agent_role.id,
    policy=pulumi.Output.all(region.name, current.account_id).apply(lambda args: json.dumps({
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Action": ["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"],
                "Resource": [
                    f"arn:aws:bedrock:{args[0]}::foundation-model/anthropic.claude-3-sonnet-20240229-v1:0",
                    f"arn:aws:bedrock:{args[0]}::foundation-model/*"
                ]
            },
            {
                "Effect": "Allow",
                "Action": ["bedrock:Retrieve"],
                "Resource": f"arn:aws:bedrock:{args[0]}:{args[1]}:knowledge-base/*"
            }
        ]
    })))

# Lambda Role
lambda_role = aws.iam.Role("lambda-role",
    assume_role_policy=json.dumps({
        "Version": "2012-10-17",
        "Statement": [{
            "Effect": "Allow",
            "Principal": {"Service": "lambda.amazonaws.com"},
            "Action": "sts:AssumeRole"
        }]
    }))

aws.iam.RolePolicyAttachment("lambda-basic",
    role=lambda_role.name,
    policy_arn="arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole")

# Inventory Lambda
inventory_lambda = aws.lambda_.Function("inventory-mgmt",
    runtime="python3.12",
    role=lambda_role.arn,
    handler="index.handler",
    code=pulumi.AssetArchive({
        "index.py": pulumi.StringAsset("""
import json
from datetime import datetime

INVENTORY = {
    "DD006": {"product_code": "DD006", "name": "Doggy Delights", "quantity": 200, "status": "in_stock", "reorder_level": 50},
    "CM001": {"product_code": "CM001", "name": "Meow Munchies", "quantity": 150, "status": "in_stock", "reorder_level": 50},
    "BP010": {"product_code": "BP010", "name": "Bark Park Buddy", "quantity": 75, "status": "in_stock", "reorder_level": 20}
}

def handler(event, context):
    action = event.get("actionGroup", "")
    api_path = event.get("apiPath", "")
    params = {p["name"]: p["value"] for p in event.get("parameters", [])}
    
    if api_path == "/inventory":
        code = params.get("product_code")
        result = INVENTORY.get(code) if code else list(INVENTORY.values())
        return {
            "messageVersion": "1.0",
            "response": {
                "actionGroup": action,
                "apiPath": api_path,
                "httpMethod": "GET",
                "httpStatusCode": 200,
                "responseBody": {"application/json": {"body": json.dumps(result)}}
            }
        }
    
    return {"messageVersion": "1.0", "response": {"httpStatusCode": 404}}
""")
    }))

aws.lambda_.Permission("inventory-bedrock-invoke",
    action="lambda:InvokeFunction",
    function=inventory_lambda.name,
    principal="bedrock.amazonaws.com",
    source_arn=pulumi.Output.all(region.name, current.account_id).apply(
        lambda args: f"arn:aws:bedrock:{args[0]}:{args[1]}:agent/*"))

# User Lambda
user_lambda = aws.lambda_.Function("user-mgmt",
    runtime="python3.12",
    role=lambda_role.arn,
    handler="index.handler",
    code=pulumi.AssetArchive({
        "index.py": pulumi.StringAsset("""
import json

USERS = {
    "U001": {"id": "U001", "name": "John Doe", "email": "john@example.com", "subscription": "active"},
    "U002": {"id": "U002", "name": "Jane Smith", "email": "jane@example.com", "subscription": "inactive"}
}

def handler(event, context):
    action = event.get("actionGroup", "")
    api_path = event.get("apiPath", "")
    params = {p["name"]: p["value"] for p in event.get("parameters", [])}
    
    if api_path == "/user":
        user_id = params.get("user_id")
        result = USERS.get(user_id, {"error": "User not found"})
        return {
            "messageVersion": "1.0",
            "response": {
                "actionGroup": action,
                "apiPath": api_path,
                "httpMethod": "GET",
                "httpStatusCode": 200,
                "responseBody": {"application/json": {"body": json.dumps(result)}}
            }
        }
    
    return {"messageVersion": "1.0", "response": {"httpStatusCode": 404}}
""")
    }))

aws.lambda_.Permission("user-bedrock-invoke",
    action="lambda:InvokeFunction",
    function=user_lambda.name,
    principal="bedrock.amazonaws.com",
    source_arn=pulumi.Output.all(region.name, current.account_id).apply(
        lambda args: f"arn:aws:bedrock:{args[0]}:{args[1]}:agent/*"))

# OpenSearch Serverless Collection
encryption_policy = aws_native.opensearchserverless.SecurityPolicy("encryption-policy",
    name="strandspetstore-encryption",
    type=aws_native.opensearchserverless.SecurityPolicyType.ENCRYPTION,
    policy=json.dumps({
        "Rules": [{"ResourceType": "collection", "Resource": ["collection/strandspetstore"]}],
        "AWSOwnedKey": True
    }))

network_policy = aws_native.opensearchserverless.SecurityPolicy("network-policy",
    name="strandspetstore-network",
    type=aws_native.opensearchserverless.SecurityPolicyType.NETWORK,
    policy=json.dumps([{
        "Rules": [
            {"ResourceType": "collection", "Resource": ["collection/strandspetstore"]},
            {"ResourceType": "dashboard", "Resource": ["collection/strandspetstore"]}
        ],
        "AllowFromPublic": True
    }]))

collection = aws_native.opensearchserverless.Collection("pet-store-collection",
    name="strandspetstore",
    type=aws_native.opensearchserverless.CollectionType.VECTORSEARCH,
    opts=pulumi.ResourceOptions(depends_on=[encryption_policy]))

# Access Policy
data_access_policy = aws_native.opensearchserverless.AccessPolicy("data-access",
    name="strandspetstore-access",
    type=aws_native.opensearchserverless.AccessPolicyType.DATA,
    policy=pulumi.Output.all(agent_role.arn).apply(lambda args: json.dumps([{
        "Rules": [
            {"ResourceType": "index", "Resource": ["index/strandspetstore/*"], "Permission": ["aoss:*"]},
            {"ResourceType": "collection", "Resource": ["collection/strandspetstore"], "Permission": ["aoss:*"]}
        ],
        "Principal": [args[0]]
    }])))

# Use existing OpenSearch collection and Knowledge Bases
product_kb_id = "YCNBOXYOIB"
pet_care_kb_id = "3OJ7HTVT81"

# Bedrock Agent
inventory_action_group: Any = {
    "actionGroupName": "InventoryActions",
    "actionGroupExecutor": {"lambda": inventory_lambda.arn},
    "apiSchema": {"payload": json.dumps({
        "openapi": "3.0.0",
        "info": {"title": "Inventory API", "version": "1.0.0"},
        "paths": {
            "/inventory": {
                "get": {
                    "summary": "Get product inventory",
                    "description": "Returns inventory for a product or all products",
                    "operationId": "getInventory",
                    "parameters": [{
                        "name": "product_code",
                        "in": "query",
                        "description": "Product code (optional)",
                        "required": False,
                        "schema": {"type": "string"}
                    }],
                    "responses": {
                        "200": {
                            "description": "Successful response",
                            "content": {
                                "application/json": {
                                    "schema": {"type": "object"}
                                }
                            }
                        }
                    }
                }
            }
        }
    })}
}

user_action_group: Any = {
    "actionGroupName": "UserActions",
    "actionGroupExecutor": {"lambda": user_lambda.arn},
    "apiSchema": {"payload": json.dumps({
        "openapi": "3.0.0",
        "info": {"title": "User API", "version": "1.0.0"},
        "paths": {
            "/user": {
                "get": {
                    "summary": "Get user information",
                    "description": "Returns user details by ID",
                    "operationId": "getUser",
                    "parameters": [{
                        "name": "user_id",
                        "in": "query",
                        "description": "User ID",
                        "required": True,
                        "schema": {"type": "string"}
                    }],
                    "responses": {
                        "200": {
                            "description": "Successful response",
                            "content": {
                                "application/json": {
                                    "schema": {"type": "object"}
                                }
                            }
                        }
                    }
                }
            }
        }
    })}
}

agent = aws_native.bedrock.Agent("pet-store-agent",
    agent_name="PetStoreAgent",
    agent_resource_role_arn=agent_role.arn,
    foundation_model="anthropic.claude-3-5-sonnet-20240620-v1:0",
    instruction="""You are a pet store assistant. Help customers with:
- Product information and pricing (use inventory action)
- Inventory checks (use inventory action)
- User account lookups (use user action)

Always be helpful and friendly.""",
    action_groups=[inventory_action_group, user_action_group])

# Agent Alias
agent_alias = aws_native.bedrock.AgentAlias("agent-alias",
    agent_id=agent.agent_id,
    agent_alias_name="prod",
    opts=pulumi.ResourceOptions(depends_on=[agent]))

# Exports
pulumi.export("agent_id", agent.agent_id)
pulumi.export("agent_alias_id", agent_alias.agent_alias_id)
pulumi.export("product_kb_id", product_kb_id)
pulumi.export("pet_care_kb_id", pet_care_kb_id)
pulumi.export("inventory_lambda_name", inventory_lambda.name)
pulumi.export("user_lambda_name", user_lambda.name)
