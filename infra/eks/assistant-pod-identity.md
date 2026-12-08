# Bedrock access for assistant-svc (EKS Pod Identity)

`assistant-svc` calls Claude on Amazon Bedrock (Converse API, region `us-east-2`) with credentials from
EKS Pod Identity. There are no access keys in the chart, the image or any Secret. Only the
`assistant-svc` service account gets this role: `kestrel-mcp` and the other services have no AWS access.

The cluster (`infra/eks/cluster.yaml`) already runs the `eks-pod-identity-agent` add-on.

## 1. Pick the model

In the Bedrock console (region `us-east-2`), open **Model catalog**, pick the Claude model, and make sure
the account has access to it (Anthropic models need a one-time use-case form per account). Copy the
**inference profile ID** shown there, for example `us.anthropic.claude-opus-5-5` for Claude Opus 5.5.
Copy the exact value from the console: it is what `assistant.bedrockModelId` must be.

```bash
export AWS_REGION=us-east-2                      # Bedrock region
export CLUSTER_REGION=us-east-1                  # region in infra/eks/cluster.yaml
export ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
export MODEL_ID=us.anthropic.claude-opus-5-5     # the inference profile ID from the console
export FOUNDATION_MODEL=${MODEL_ID#*.}           # the same ID without the geography prefix
```

## 2. IAM policy: invoke that model only

A cross-region inference profile routes to the foundation model in several US regions, so the policy
covers the profile in `us-east-2` and the foundation model in any region.

```bash
cat > /tmp/kestrel-assistant-bedrock.json <<EOF
{
  "Version": "2012-10-17",
  "Statement": [{
    "Sid": "InvokeClaudeForKestrelAssistant",
    "Effect": "Allow",
    "Action": ["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"],
    "Resource": [
      "arn:aws:bedrock:${AWS_REGION}:${ACCOUNT}:inference-profile/${MODEL_ID}",
      "arn:aws:bedrock:*::foundation-model/${FOUNDATION_MODEL}"
    ]
  }]
}
EOF
aws iam create-policy --policy-name kestrel-assistant-bedrock \
  --policy-document file:///tmp/kestrel-assistant-bedrock.json
```

`Converse` is authorized as `bedrock:InvokeModel` and `ConverseStream` as
`bedrock:InvokeModelWithResponseStream`; the assistant streams, so both are needed.

## 3. Pod identity association

```bash
eksctl create podidentityassociation \
  --cluster kestrel --region "$CLUSTER_REGION" \
  --namespace kestrel --service-account-name assistant-svc \
  --role-name kestrel-assistant-bedrock \
  --permission-policy-arns "arn:aws:iam::${ACCOUNT}:policy/kestrel-assistant-bedrock"

eksctl get podidentityassociation --cluster kestrel --region "$CLUSTER_REGION" --namespace kestrel
```

The Helm chart creates the `assistant-svc` service account; the association can exist before or after
it. Pods pick up credentials at start: after creating the association on a running release, restart
them with `kubectl -n kestrel rollout restart deploy/assistant-svc`.

## Check

```bash
kubectl -n kestrel exec deploy/assistant-svc -c app -- \
  python -c "import boto3; print(boto3.client('sts').get_caller_identity()['Arn'])"
```

The ARN should name the `kestrel-assistant-bedrock` role. If a chat answers "The model is unavailable
(AccessDeniedException)", check the model ID, model access in the console, and the policy resources.
