import boto3
import json
import uuid

runtime_arn = "arn:aws:bedrock-agentcore:us-west-2:052848974346:runtime/StrandsAgentCoreRuntime-mCcUfED5HX"

client = boto3.client('bedrock-agentcore', region_name='us-west-2')

print("Testing AgentCore Runtime...")
print(f"Runtime ARN: {runtime_arn}\n")

try:
    response = client.invoke_agent_runtime(
        agentRuntimeArn=runtime_arn,
        qualifier='DEFAULT',
        traceId=str(uuid.uuid4()),
        contentType='application/json',
        payload=json.dumps({
            "prompt": "A new user is asking about the price of Doggy Delights"
        })
    )
    
    print("✅ Runtime invoked successfully!")
    print(f"\nResponse Status: {response['ResponseMetadata']['HTTPStatusCode']}")
    
    # Read the streaming response
    if 'body' in response:
        result = response['body'].read()
        print(f"\nResponse Body:\n{result.decode('utf-8')}")
    
except Exception as e:
    print(f"❌ Error invoking runtime: {e}")
    import traceback
    traceback.print_exc()
