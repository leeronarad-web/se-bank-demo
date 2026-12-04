#!/usr/bin/env bash
# Builds both images for linux/amd64 and pushes them to ECR.
# Usage: AWS_REGION=us-east-1 TAG=1.0.0 ./scripts/build-push.sh
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
REGION="${AWS_REGION:-us-east-1}"
TAG="${TAG:-1.0.0}"
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
REGISTRY="$ACCOUNT.dkr.ecr.$REGION.amazonaws.com"

aws ecr get-login-password --region "$REGION" | docker login --username AWS --password-stdin "$REGISTRY"
for repo in kestrel-backend kestrel-frontend; do
  aws ecr describe-repositories --region "$REGION" --repository-names "$repo" >/dev/null 2>&1 \
    || aws ecr create-repository --region "$REGION" --repository-name "$repo" \
         --image-scanning-configuration scanOnPush=true >/dev/null
done

docker buildx build --platform linux/amd64 -t "$REGISTRY/kestrel-backend:$TAG" --push "$ROOT/services"
docker buildx build --platform linux/amd64 -t "$REGISTRY/kestrel-frontend:$TAG" --push "$ROOT/frontend"
echo "Pushed $REGISTRY/kestrel-backend:$TAG and $REGISTRY/kestrel-frontend:$TAG"
echo "Helm: --set image.registry=$REGISTRY --set image.tag=$TAG"
