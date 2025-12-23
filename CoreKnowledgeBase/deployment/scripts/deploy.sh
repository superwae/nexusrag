#!/bin/bash
set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo -e "${GREEN}========================================${NC}"
echo -e "${GREEN}RAG Application Deployment Script${NC}"
echo -e "${GREEN}========================================${NC}"

# Check if Azure CLI is installed
if ! command -v az &> /dev/null; then
    echo -e "${RED}Azure CLI is not installed. Please install it first.${NC}"
    exit 1
fi

# Check if kubectl is installed
if ! command -v kubectl &> /dev/null; then
    echo -e "${RED}kubectl is not installed. Please install it first.${NC}"
    exit 1
fi

# Check if helm is installed
if ! command -v helm &> /dev/null; then
    echo -e "${RED}Helm is not installed. Please install it first.${NC}"
    exit 1
fi

# Check if terraform is installed
if ! command -v terraform &> /dev/null; then
    echo -e "${RED}Terraform is not installed. Please install it first.${NC}"
    exit 1
fi

# Login to Azure
echo -e "\n${YELLOW}Step 1: Azure Login${NC}"
az login

# Set subscription (optional - uncomment and set your subscription ID)
# az account set --subscription "your-subscription-id"

# Deploy Infrastructure with Terraform
echo -e "\n${YELLOW}Step 2: Deploying Infrastructure with Terraform${NC}"
cd terraform

# Initialize Terraform
echo "Initializing Terraform..."
terraform init

# Plan
echo "Running Terraform plan..."
terraform plan -out=tfplan

# Apply
echo "Applying Terraform configuration..."
read -p "Do you want to apply these changes? (yes/no): " confirm
if [ "$confirm" == "yes" ]; then
    terraform apply tfplan
else
    echo -e "${RED}Deployment cancelled.${NC}"
    exit 1
fi

# Get outputs
echo "Getting Terraform outputs..."
ACR_LOGIN_SERVER=$(terraform output -raw acr_login_server)
AKS_CLUSTER_NAME=$(terraform output -raw aks_cluster_name)
RESOURCE_GROUP_NAME=$(terraform output -raw resource_group_name)
KEY_VAULT_NAME=$(terraform output -raw key_vault_name)

cd ..

# Build and push Docker image
echo -e "\n${YELLOW}Step 3: Building and Pushing Docker Image${NC}"
IMAGE_TAG="latest"
FULL_IMAGE_NAME="$ACR_LOGIN_SERVER/rag-app:$IMAGE_TAG"

echo "Logging into ACR..."
az acr login --name ${ACR_LOGIN_SERVER%%.*}

echo "Building Docker image..."
docker build -t $FULL_IMAGE_NAME .

echo "Pushing Docker image..."
docker push $FULL_IMAGE_NAME

# Get AKS credentials
echo -e "\n${YELLOW}Step 4: Configuring kubectl for AKS${NC}"
az aks get-credentials --resource-group $RESOURCE_GROUP_NAME --name $AKS_CLUSTER_NAME --overwrite-existing

# Create namespace
echo -e "\n${YELLOW}Step 5: Creating Kubernetes Namespace${NC}"
kubectl create namespace production --dry-run=client -o yaml | kubectl apply -f -

# Fetch secrets from Key Vault and create Kubernetes secret
echo -e "\n${YELLOW}Step 6: Setting up Secrets${NC}"
OPENAI_KEY=$(az keyvault secret show --vault-name $KEY_VAULT_NAME --name openai-api-key --query value -o tsv)
NOTION_KEY=$(az keyvault secret show --vault-name $KEY_VAULT_NAME --name notion-api-key --query value -o tsv 2>/dev/null || echo "")
QDRANT_URL=$(az keyvault secret show --vault-name $KEY_VAULT_NAME --name qdrant-url --query value -o tsv)

kubectl create secret generic rag-app-secrets \
  --from-literal=openai-api-key="$OPENAI_KEY" \
  --from-literal=notion-api-key="$NOTION_KEY" \
  --from-literal=qdrant-url="$QDRANT_URL" \
  --namespace=production \
  --dry-run=client -o yaml | kubectl apply -f -

# Deploy with Helm
echo -e "\n${YELLOW}Step 7: Deploying Application with Helm${NC}"
helm upgrade --install rag-app ./helm/rag-app \
  --namespace production \
  --set image.repository=$ACR_LOGIN_SERVER/rag-app \
  --set image.tag=$IMAGE_TAG \
  --wait \
  --timeout 10m

# Get service information
echo -e "\n${GREEN}========================================${NC}"
echo -e "${GREEN}Deployment Complete!${NC}"
echo -e "${GREEN}========================================${NC}"

echo -e "\nGetting service information..."
kubectl get svc -n production

echo -e "\n${YELLOW}Waiting for LoadBalancer IP...${NC}"
kubectl wait --for=condition=available --timeout=300s deployment/rag-app -n production

EXTERNAL_IP=$(kubectl get svc rag-app -n production -o jsonpath='{.status.loadBalancer.ingress[0].ip}')

if [ -z "$EXTERNAL_IP" ]; then
    echo -e "${YELLOW}LoadBalancer IP not yet assigned. Run the following command to get it:${NC}"
    echo "kubectl get svc rag-app -n production"
else
    echo -e "\n${GREEN}✅ Application deployed successfully!${NC}"
    echo -e "${GREEN}Access your application at: http://$EXTERNAL_IP${NC}"
    echo -e "${GREEN}Health check: http://$EXTERNAL_IP/health${NC}"
fi

echo -e "\n${YELLOW}Useful commands:${NC}"
echo "  kubectl get pods -n production"
echo "  kubectl logs -f deployment/rag-app -n production"
echo "  kubectl get svc -n production"
echo "  helm list -n production"
