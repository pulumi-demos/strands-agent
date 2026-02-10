"""Production-ready Strands Agents infrastructure on AWS Bedrock AgentCore"""

import json
import pulumi
import pulumi_aws as aws
import pulumi_docker_build as docker_build
import pulumi_command as command

# Get current AWS account and region
current = aws.get_caller_identity()
region = aws.get_region()

# Configuration
agent_dir = "pet_store_agent"
config = pulumi.Config()

# S3 Bucket for code artifacts
code_bucket = aws.s3.Bucket("code-bucket",
    tags={"Purpose": "strands-agent-artifacts"})

aws.s3.BucketPublicAccessBlock("code-bucket-pab",
    bucket=code_bucket.id,
    block_public_acls=True,
    block_public_policy=True,
    ignore_public_acls=True,
    restrict_public_buckets=True)

# IAM Role for Lambda functions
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

# Lambda: Inventory Management
inventory_lambda = aws.lambda_.Function("inventory-mgmt",
    runtime="python3.12",
    role=lambda_role.arn,
    handler="index.handler",
    timeout=30,
    code=pulumi.AssetArchive({
        "index.py": pulumi.StringAsset("""
import json
from datetime import datetime

INVENTORY = {
    "DD006": {"product_code": "DD006", "name": "Doggy Delights", "quantity": 200, "status": "in_stock", "reorder_level": 50, "last_updated": datetime.utcnow().isoformat()},
    "CM001": {"product_code": "CM001", "name": "Meow Munchies", "quantity": 150, "status": "in_stock", "reorder_level": 50, "last_updated": datetime.utcnow().isoformat()},
    "BP010": {"product_code": "BP010", "name": "Bark Park Buddy", "quantity": 75, "status": "in_stock", "reorder_level": 20, "last_updated": datetime.utcnow().isoformat()}
}

def handler(event, context):
    func = event.get("function")
    params = {p["name"]: p["value"] for p in event.get("parameters", [])}
    
    if func == "getInventory":
        code = params.get("product_code")
        data = INVENTORY.get(code, INVENTORY) if code else list(INVENTORY.values())
        return {
            "response": {
                "functionResponse": {
                    "responseBody": {
                        "TEXT": {"body": json.dumps(data)}
                    }
                }
            }
        }
    return {"error": "Unknown function"}
""")
    }))

# Lambda: User Management
user_lambda = aws.lambda_.Function("user-mgmt",
    runtime="python3.12",
    role=lambda_role.arn,
    handler="index.handler",
    timeout=30,
    code=pulumi.AssetArchive({
        "index.py": pulumi.StringAsset("""
import json

USERS = {
    "usr_001": {
        "id": "usr_001",
        "name": "John Doe",
        "email": "john.doe@virtualpetstore.com",
        "subscription_status": "active",
        "subscription_end_date": "2026-12-31T00:00:00Z",
        "transactions": [{"id": "txn_001", "amount": 29.99, "date": "2026-01-01T00:00:00Z", "description": "Monthly subscription"}]
    }
}

def handler(event, context):
    func = event.get("function")
    params = {p["name"]: p["value"] for p in event.get("parameters", [])}
    
    if func == "getUserById":
        user_id = params.get("user_id")
        data = USERS.get(user_id, {"error": "User not found"})
    elif func == "getUserByEmail":
        email = params.get("user_email")
        data = next((u for u in USERS.values() if u["email"] == email), {"error": "User not found"})
    else:
        data = {"error": "Unknown function"}
    
    return {
        "response": {
            "functionResponse": {
                "responseBody": {
                    "TEXT": {"body": json.dumps(data)}
                }
            }
        }
    }
""")
    }))

# CloudWatch Log Group for agent logs
log_group = aws.cloudwatch.LogGroup("agent-logs",
    name="agents/strands-agent-logs",
    retention_in_days=7)

# IAM Role for AgentCore Runtime
agentcore_role = aws.iam.Role("agentcore-role",
    assume_role_policy=pulumi.Output.all(current.account_id, region.name).apply(lambda args: json.dumps({
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Principal": {"Service": "bedrock-agentcore.amazonaws.com"},
                "Action": "sts:AssumeRole",
                "Condition": {
                    "StringEquals": {
                        "aws:SourceAccount": args[0]
                    },
                    "ArnLike": {
                        "aws:SourceArn": f"arn:aws:bedrock-agentcore:{args[1]}:{args[0]}:runtime/*"
                    }
                }
            },
            {
                "Effect": "Allow",
                "Principal": {"Service": "bedrock.amazonaws.com"},
                "Action": "sts:AssumeRole",
                "Condition": {
                    "StringEquals": {
                        "aws:SourceAccount": args[0]
                    }
                }
            }
        ]
    })))

# OpenSearch Serverless Security Policies (must be created first)
encryption_policy = aws.opensearch.ServerlessSecurityPolicy("encryption-policy",
    name="strands-pet-store-encryption",
    type="encryption",
    policy=json.dumps({
        "Rules": [{"ResourceType": "collection", "Resource": ["collection/strands-pet-store"]}],
        "AWSOwnedKey": True
    }))

network_policy = aws.opensearch.ServerlessSecurityPolicy("network-policy",
    name="strands-pet-store-network",
    type="network",
    policy=json.dumps([{
        "Rules": [
            {"ResourceType": "collection", "Resource": ["collection/strands-pet-store"]},
            {"ResourceType": "dashboard", "Resource": ["collection/strands-pet-store"]}
        ],
        "AllowFromPublic": True
    }]))

# OpenSearch Serverless Collection
collection = aws.opensearch.ServerlessCollection("aoss-collection",
    name="strands-pet-store",
    type="VECTORSEARCH",
    standby_replicas="DISABLED",
    opts=pulumi.ResourceOptions(depends_on=[encryption_policy, network_policy]))

# OpenSearch Serverless Data Access Policy
data_access_policy = aws.opensearch.ServerlessAccessPolicy("data-access-policy",
    name="strands-pet-store-access",
    type="data",
    policy=pulumi.Output.all(collection.name, agentcore_role.arn, current.arn).apply(lambda args: json.dumps([{
        "Rules": [
            {
                "ResourceType": "index",
                "Resource": [f"index/{args[0]}/*"],
                "Permission": ["aoss:CreateIndex", "aoss:UpdateIndex", "aoss:DescribeIndex", "aoss:ReadDocument", "aoss:WriteDocument"]
            },
            {
                "ResourceType": "collection",
                "Resource": [f"collection/{args[0]}"],
                "Permission": ["aoss:*"]
            }
        ],
        "Principal": [args[1], args[2]]
    }])))

# Create vector indices
create_indices = command.local.Command("create-indices-v2",
    create=collection.collection_endpoint.apply(lambda endpoint: f"""
uv run python -c '
import boto3, json, time
from opensearchpy import OpenSearch, RequestsHttpConnection, AWSV4SignerAuth

time.sleep(90)
host = "{endpoint}".replace("https://", "")
credentials = boto3.Session().get_credentials()
auth = AWSV4SignerAuth(credentials, "us-west-2", "aoss")
client = OpenSearch(
    hosts=[{{"host": host, "port": 443}}],
    http_auth=auth,
    use_ssl=True,
    verify_certs=True,
    connection_class=RequestsHttpConnection,
    pool_maxsize=20
)
index_body = {{
    "settings": {{"index.knn": True}},
    "mappings": {{
        "properties": {{
            "vector": {{"type": "knn_vector", "dimension": 1024, "method": {{"name": "hnsw", "space_type": "l2", "engine": "faiss"}}}},
            "text": {{"type": "text"}},
            "metadata": {{"type": "text"}}
        }}
    }}
}}
for idx in ["product_info_index", "pet_care_index"]:
    try:
        client.indices.create(index=idx, body=index_body)
        print(f"Created {{idx}}")
    except Exception as e:
        print(f"Index {{idx}}: {{e}}")
'
"""),
    opts=pulumi.ResourceOptions(depends_on=[collection, data_access_policy]))

# ECR Repository
ecr_repo = aws.ecr.Repository("strands-agent-repo",
    name="strands-agent-repo",
    image_scanning_configuration={"scan_on_push": True},
    image_tag_mutability="MUTABLE",
    force_delete=True)

aws.ecr.LifecyclePolicy("ecr-lifecycle",
    repository=ecr_repo.name,
    policy=json.dumps({
        "rules": [{
            "rulePriority": 1,
            "description": "Keep last 5 images",
            "selection": {
                "tagStatus": "any",
                "countType": "imageCountMoreThan",
                "countNumber": 5
            },
            "action": {"type": "expire"}
        }]
    }))

agentcore_policy = aws.iam.RolePolicy("agentcore-policy",
    role=agentcore_role.id,
    policy=pulumi.Output.all(
        inventory_lambda.arn,
        user_lambda.arn,
        region.name,
        current.account_id,
        collection.arn,
        ecr_repo.arn
    ).apply(lambda args: json.dumps({
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Action": ["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"],
                "Resource": f"arn:aws:bedrock:{args[2]}::foundation-model/*"
            },
            {
                "Effect": "Allow",
                "Action": ["bedrock:Retrieve"],
                "Resource": f"arn:aws:bedrock:{args[2]}:{args[3]}:knowledge-base/*"
            },
            {
                "Effect": "Allow",
                "Action": ["lambda:InvokeFunction"],
                "Resource": [args[0], args[1]]
            },
            {
                "Effect": "Allow",
                "Action": ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents"],
                "Resource": "arn:aws:logs:*:*:*"
            },
            {
                "Effect": "Allow",
                "Action": ["ecr:GetAuthorizationToken"],
                "Resource": "*"
            },
            {
                "Effect": "Allow",
                "Action": ["ecr:BatchCheckLayerAvailability", "ecr:GetDownloadUrlForLayer", "ecr:BatchGetImage"],
                "Resource": args[5]
            },
            {
                "Effect": "Allow",
                "Action": ["aoss:APIAccessAll"],
                "Resource": args[4]
            }
        ]
    })))

# ECR authentication token
ecr_token = aws.ecr.get_authorization_token_output(registry_id=current.account_id)

# Build and push Docker image
image = docker_build.Image("strands-agent-image",
    context=docker_build.BuildContextArgs(location="."),
    dockerfile=docker_build.DockerfileArgs(inline=pulumi.Output.all(region.name, current.account_id).apply(lambda args: f"""FROM --platform=linux/arm64 public.ecr.aws/lambda/python:3.11-arm64

WORKDIR /app

COPY {agent_dir}/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && \\
    pip install bedrock-agentcore && \\
    pip install aws-opentelemetry-distro

COPY {agent_dir}/*.py ./

ENV AWS_DEFAULT_REGION={args[0]}
ENV PYTHONUNBUFFERED=1

EXPOSE 8080

CMD ["python", "-u", "ultra_simple_test.py"]
""")),
    platforms=[docker_build.Platform.LINUX_ARM64],
    push=True,
    registries=[docker_build.RegistryArgs(
        address=ecr_repo.repository_url,
        username=ecr_token.user_name,
        password=ecr_token.password
    )],
    tags=[ecr_repo.repository_url.apply(lambda url: f"{url}:latest")])

# Knowledge Base: Product Information
product_kb = aws.bedrock.AgentKnowledgeBase("product-kb",
    name="ProductInformation",
    role_arn=agentcore_role.arn,
    knowledge_base_configuration=aws.bedrock.AgentKnowledgeBaseKnowledgeBaseConfigurationArgs(
        type="VECTOR",
        vector_knowledge_base_configuration=aws.bedrock.AgentKnowledgeBaseKnowledgeBaseConfigurationVectorKnowledgeBaseConfigurationArgs(
            embedding_model_arn=f"arn:aws:bedrock:{region.name}::foundation-model/amazon.titan-embed-text-v2:0"
        )
    ),
    storage_configuration=aws.bedrock.AgentKnowledgeBaseStorageConfigurationArgs(
        type="OPENSEARCH_SERVERLESS",
        opensearch_serverless_configuration=aws.bedrock.AgentKnowledgeBaseStorageConfigurationOpensearchServerlessConfigurationArgs(
            collection_arn=collection.arn,
            vector_index_name="product_info_index",
            field_mapping=aws.bedrock.AgentKnowledgeBaseStorageConfigurationOpensearchServerlessConfigurationFieldMappingArgs(
                vector_field="vector",
                text_field="text",
                metadata_field="metadata"
            )
        )
    ),
    opts=pulumi.ResourceOptions(depends_on=[collection, data_access_policy, create_indices]))

# Knowledge Base: Pet Care
pet_care_kb = aws.bedrock.AgentKnowledgeBase("pet-care-kb",
    name="PetCaringKnowledge",
    role_arn=agentcore_role.arn,
    knowledge_base_configuration=aws.bedrock.AgentKnowledgeBaseKnowledgeBaseConfigurationArgs(
        type="VECTOR",
        vector_knowledge_base_configuration=aws.bedrock.AgentKnowledgeBaseKnowledgeBaseConfigurationVectorKnowledgeBaseConfigurationArgs(
            embedding_model_arn=f"arn:aws:bedrock:{region.name}::foundation-model/amazon.titan-embed-text-v2:0"
        )
    ),
    storage_configuration=aws.bedrock.AgentKnowledgeBaseStorageConfigurationArgs(
        type="OPENSEARCH_SERVERLESS",
        opensearch_serverless_configuration=aws.bedrock.AgentKnowledgeBaseStorageConfigurationOpensearchServerlessConfigurationArgs(
            collection_arn=collection.arn,
            vector_index_name="pet_care_index",
            field_mapping=aws.bedrock.AgentKnowledgeBaseStorageConfigurationOpensearchServerlessConfigurationFieldMappingArgs(
                vector_field="vector",
                text_field="text",
                metadata_field="metadata"
            )
        )
    ),
    opts=pulumi.ResourceOptions(depends_on=[collection, data_access_policy, create_indices]))

agentcore_runtime = aws.bedrock.AgentcoreAgentRuntime("strands-runtime",
    agent_runtime_name="StrandsAgentCoreRuntime",
    role_arn=agentcore_role.arn,
    agent_runtime_artifact=aws.bedrock.AgentcoreAgentRuntimeAgentRuntimeArtifactArgs(
        container_configuration=aws.bedrock.AgentcoreAgentRuntimeAgentRuntimeArtifactContainerConfigurationArgs(
            container_uri=image.ref
        )
    ),
    network_configuration=aws.bedrock.AgentcoreAgentRuntimeNetworkConfigurationArgs(
        network_mode="PUBLIC"
    ),
    protocol_configuration=aws.bedrock.AgentcoreAgentRuntimeProtocolConfigurationArgs(
        server_protocol="HTTP"
    ),
    environment_variables=pulumi.Output.all(
        region.name,
        inventory_lambda.name,
        user_lambda.name,
        product_kb.id,
        pet_care_kb.id
    ).apply(lambda args: {
        "AWS_DEFAULT_REGION": args[0],
        "KNOWLEDGE_BASE_1_ID": args[3],
        "KNOWLEDGE_BASE_2_ID": args[4],
        "SYSTEM_FUNCTION_1_NAME": args[1],
        "SYSTEM_FUNCTION_2_NAME": args[2]
    }),
    lifecycle_configurations=[aws.bedrock.AgentcoreAgentRuntimeLifecycleConfigurationArgs(
        max_lifetime=3600,
        idle_runtime_session_timeout=600
    )],
    opts=pulumi.ResourceOptions(depends_on=[agentcore_role, agentcore_policy, image, log_group, product_kb, pet_care_kb]))

# Exports
pulumi.export("code_bucket_name", code_bucket.id)
pulumi.export("inventory_lambda_name", inventory_lambda.name)
pulumi.export("user_lambda_name", user_lambda.name)
pulumi.export("product_kb_id", product_kb.id)
pulumi.export("pet_care_kb_id", pet_care_kb.id)
pulumi.export("collection_endpoint", collection.collection_endpoint)
pulumi.export("agentcore_runtime_id", agentcore_runtime.agent_runtime_id)
pulumi.export("agentcore_runtime_arn", agentcore_runtime.agent_runtime_arn)
pulumi.export("agentcore_runtime_name", agentcore_runtime.agent_runtime_name)
pulumi.export("ecr_repository_url", ecr_repo.repository_url)
pulumi.export("solution_access_role_arn", agentcore_role.arn)
