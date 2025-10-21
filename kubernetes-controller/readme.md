# Kubernetes Deployment Controller

A Flask-based REST API application for managing Kubernetes deployments in EKS clusters. This application provides endpoints to perform rolling restarts and list deployments across your Kubernetes cluster.

## 🚀 Features

- **Rolling Restart**: Restart deployments using Kubernetes rolling update strategy
- **Deployment Listing**: List all deployments across all namespaces with detailed information
- **Health Monitoring**: Built-in health check endpoint
- **API Key Authentication**: Secure API endpoints with configurable API key authentication
- **Secure Authentication**: Uses Kubernetes API server and token-based authentication
- **Container Ready**: Dockerized application ready for Kubernetes deployment

## 📋 API Endpoints

### 1. Restart Deployment
```
POST /restart/<namespace>/<deployment_name>
```
Performs a rolling restart of the specified deployment by adding a restart annotation.

**Authentication:** Requires `X-API-Key` header

**Example:**
```bash
curl -X POST -H "X-API-Key: dev" http://localhost:5000/restart/default/my-app
```

**Response:**
```json
{
  "status": "success",
  "message": "Deployment my-app in namespace default restarted successfully",
  "deployment": "my-app",
  "namespace": "default"
}
```

### 2. List All Deployments
```
GET /list
```
Retrieves all deployments across all namespaces with detailed information.

**Authentication:** Requires `X-API-Key` header

**Example:**
```bash
curl -H "X-API-Key: dev" http://localhost:5000/list
```

**Response:**
```json
{
  "status": "success",
  "count": 5,
  "deployments": [
    {
      "name": "my-app",
      "namespace": "default",
      "replicas": 3,
      "ready_replicas": 3,
      "available_replicas": 3,
      "creation_timestamp": "2024-01-15T10:30:00Z",
      "labels": {"app": "my-app"},
      "annotations": {}
    }
  ]
}
```

### 3. List Deployments with Unhealthy Pods
```
GET /unhealthy-pods
```
Lists deployments that have pods not in running state, helping identify problematic deployments.

**Authentication:** Requires `X-API-Key` header

**Example:**
```bash
curl -H "X-API-Key: dev" http://localhost:5000/unhealthy-pods
```

**Response:**
```json
{
  "status": "success",
  "count": 2,
  "deployments_with_unhealthy_pods": [
    {
      "deployment_name": "my-app",
      "namespace": "default",
      "replicas": 3,
      "ready_replicas": 2,
      "available_replicas": 2,
      "total_pods": 3,
      "non_running_count": 1,
      "non_running_pods": [
        {
          "name": "my-app-7d4b8c9f6-x2yz",
          "phase": "Pending",
          "reason": "ContainerCreating",
          "message": "Container image pull failed",
          "restart_count": 0
        }
      ]
    }
  ]
}
```

### 4. Health Check
```
GET /health
```
Returns the health status of the application.

**Authentication:** No authentication required

**Example:**
```bash
curl http://localhost:5000/health
```

### 5. API Information
```
GET /
```
Returns information about available API endpoints.

**Authentication:** No authentication required

## 🛠️ Prerequisites

- Python 3.11+
- Docker (for containerization)
- Access to a Kubernetes/EKS cluster
- Valid Kubernetes API server endpoint and token

## 📦 Installation & Setup

### 1. Clone and Navigate
```bash
git clone <repository-url>
cd kubernetes-controller
```

### 2. Local Development

#### Install Dependencies
```bash
pip install -r requirements.txt
```

#### Set Environment Variables
```bash
export APISERVER="https://your-eks-cluster-endpoint"
export TOKEN="your-kubernetes-token"
export API_KEY="dev"  # Optional: defaults to "dev"
```

#### Run the Application
```bash
python app.py
```

The application will start on `http://localhost:5000`

### 3. Docker Deployment

#### Build the Docker Image
```bash
docker build -t k8s-controller .
```

#### Build and Push to ECR
```bash
# Set variables
REGION=us-west-2
REGISTRY=592754518446.dkr.ecr.$REGION.amazonaws.com
REPO=shipper-python
TAG=kubernetes-v1
IMAGE=$REGISTRY/$REPO:$TAG

# Ensure repository exists
aws ecr describe-repositories --repository-names "$REPO" --region "$REGION" --profile infrrd-polaris-shared \
  || aws ecr create-repository --repository-name "$REPO" --region "$REGION" --profile infrrd-polaris-shared

# Login to ECR (with sudo)
TOKEN=$(aws ecr get-login-password --region "$REGION" --profile infrrd-polaris-shared)
echo 'Nobita@0987654' | sudo -S bash -c "echo \"$TOKEN\" | docker login --username AWS --password-stdin $REGISTRY"

# Build and push
echo 'Nobita@0987654' | sudo -S docker build -t "$IMAGE" .
echo 'Nobita@0987654' | sudo -S docker push "$IMAGE"
```

#### Run the Container Locally
```bash
docker run -p 5000:5000 \
  -e APISERVER="https://your-eks-cluster-endpoint" \
  -e TOKEN="your-kubernetes-token" \
  -e API_KEY="dev" \
  k8s-controller
```

### 4. Kubernetes Deployment

#### Create Kubernetes Secret (for token)
```bash
kubectl create secret generic k8s-controller-secret \
  --from-literal=token="your-kubernetes-token"
```

#### Deploy to Kubernetes
```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: k8s-controller
spec:
  replicas: 1
  selector:
    matchLabels:
      app: k8s-controller
  template:
    metadata:
      labels:
        app: k8s-controller
    spec:
      containers:
      - name: k8s-controller
        image: k8s-controller:latest
        ports:
        - containerPort: 5000
        env:
        - name: APISERVER
          value: "https://your-eks-cluster-endpoint"
        - name: TOKEN
          valueFrom:
            secretKeyRef:
              name: k8s-controller-secret
              key: token
        - name: API_KEY
          value: "dev"
---
apiVersion: v1
kind: Service
metadata:
  name: k8s-controller-service
spec:
  selector:
    app: k8s-controller
  ports:
  - port: 80
    targetPort: 5000
  type: LoadBalancer
```

## 🔧 Environment Variables

| Variable | Description | Required |
|----------|-------------|----------|
| `APISERVER` | Kubernetes API server endpoint URL | Yes |
| `TOKEN` | Kubernetes authentication token | Yes |
| `API_KEY` | API key for endpoint authentication (defaults to "dev") | No |

## 🔒 Security Considerations

- The application uses token-based authentication with the Kubernetes API
- API endpoints are protected with configurable API key authentication
- SSL verification is disabled by default (set `verify_ssl=True` in production)
- Runs as non-root user in the Docker container
- Uses environment variables for sensitive configuration
- Health check endpoint remains unprotected for monitoring purposes

## 📝 Logging

The application provides structured logging for:
- API requests and responses
- Kubernetes API interactions
- Error conditions and debugging information

## 🐛 Troubleshooting

### Common Issues

1. **Authentication Errors**
   - Verify `APISERVER` and `TOKEN` environment variables are set correctly
   - Ensure the token has sufficient permissions for deployment operations
   - Check that `X-API-Key` header is included in requests to protected endpoints
   - Verify the API key matches the `API_KEY` environment variable (defaults to "dev")

2. **Connection Issues**
   - Check network connectivity to the Kubernetes API server
   - Verify the API server endpoint is accessible

3. **Permission Errors**
   - Ensure the token has `get`, `list`, and `patch` permissions for deployments
   - Check RBAC policies for the service account

### Debug Mode
To enable debug logging, modify `app.py`:
```python
logging.basicConfig(level=logging.DEBUG)
```

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Add tests if applicable
5. Submit a pull request

## 📄 License

This project is licensed under the MIT License.