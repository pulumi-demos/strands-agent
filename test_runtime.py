import boto3
import json
import uuid

client = boto3.client('bedrock-agentcore', region_name='us-west-2')

try:
    response = client.invoke_agent_runtime(
        agentRuntimeArn='arn:aws:bedrock-agentcore:us-west-2:052848974346:runtime/StrandsAgentCoreRuntime-R58nMTAP5Z',
        qualifier='DEFAULT',
        traceId=str(uuid.uuid4()),
        contentType='application/json',
        payload=json.dumps({"prompt": "A new user is asking about the price of Doggy Delights"})
    )
    
    # Process the response based on content type
    if "text/event-stream" in response.get("contentType", ""):
        content = []
        for line in response["response"].iter_lines(chunk_size=1):
            if line:
                line = line.decode("utf-8")
                if line.startswith("data: "):
                    line = line[6:]
                    content.append(line)
        response_text = "\n".join(content)
    else:
        events = []
        for event in response.get("response", []):
            events.append(event)
        
        # Combine all events
        combined_content = ""
        for event in events:
            combined_content += event.decode("utf-8")
        
        response_text = json.loads(combined_content)
    
    print("StrandsAgentCoreRuntime response:")
    print(response_text)
except Exception as e:
    print(f"Error invoking AgentCore Runtime: {str(e)}")
