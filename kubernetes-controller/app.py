import os
import json
from flask import Flask, jsonify, request
from kubernetes import client, config
from kubernetes.client.rest import ApiException
import logging
from datetime import datetime, timezone
from functools import wraps

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)

def require_api_key(f):
    """Decorator to require API key authentication"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        api_key = request.headers.get('X-API-Key')
        expected_key = os.getenv('API_KEY', 'dev')
        
        if not api_key or api_key != expected_key:
            return jsonify({
                'status': 'error',
                'message': 'Invalid or missing API key'
            }), 401
        
        return f(*args, **kwargs)
    return decorated_function

def get_k8s_client():
    """Initialize Kubernetes client using environment variables"""
    try:
        # Get API server and token from environment variables
        api_server = os.getenv('APISERVER')
        token = os.getenv('TOKEN')
        
        if not api_server or not token:
            raise ValueError("APISERVER and TOKEN environment variables are required")
        
        # Configure the Kubernetes client
        configuration = client.Configuration()
        configuration.host = api_server
        configuration.api_key_prefix['authorization'] = 'Bearer'
        configuration.api_key['authorization'] = token
        configuration.verify_ssl = False  # For development - set to True in production
        
        # Create API client
        api_client = client.ApiClient(configuration)
        apps_v1 = client.AppsV1Api(api_client)
        
        return apps_v1
    except Exception as e:
        logger.error(f"Failed to initialize Kubernetes client: {str(e)}")
        raise

@app.route('/restart/<namespace>/<deployment_name>', methods=['POST'])
@require_api_key
def restart_deployment(namespace, deployment_name):
    """Perform a rolling restart of a deployment"""
    try:
        apps_v1 = get_k8s_client()
        
        # Get the current deployment
        deployment = apps_v1.read_namespaced_deployment(
            name=deployment_name,
            namespace=namespace
        )
        
        # Add or update the restart annotation on the Pod template to trigger rollout
        if deployment.spec.template.metadata is None:
            deployment.spec.template.metadata = client.V1ObjectMeta()
        if deployment.spec.template.metadata.annotations is None:
            deployment.spec.template.metadata.annotations = {}

        deployment.spec.template.metadata.annotations['kubectl.kubernetes.io/restartedAt'] = (
            datetime.now(timezone.utc).isoformat()
        )
        
        # Update the deployment
        apps_v1.patch_namespaced_deployment(
            name=deployment_name,
            namespace=namespace,
            body=deployment
        )
        
        logger.info(f"Successfully restarted deployment {deployment_name} in namespace {namespace}")
        
        return jsonify({
            'status': 'success',
            'message': f'Deployment {deployment_name} in namespace {namespace} restarted successfully',
            'deployment': deployment_name,
            'namespace': namespace
        }), 200
        
    except ApiException as e:
        logger.error(f"Kubernetes API error: {str(e)}")
        return jsonify({
            'status': 'error',
            'message': f'Failed to restart deployment: {str(e)}',
            'deployment': deployment_name,
            'namespace': namespace
        }), e.status
        
    except Exception as e:
        logger.error(f"Unexpected error: {str(e)}")
        return jsonify({
            'status': 'error',
            'message': f'Unexpected error: {str(e)}',
            'deployment': deployment_name,
            'namespace': namespace
        }), 500

@app.route('/list', methods=['GET'])
@require_api_key
def list_deployments():
    """List all deployments across all namespaces"""
    try:
        apps_v1 = get_k8s_client()
        
        # Get all deployments across all namespaces
        deployments = apps_v1.list_deployment_for_all_namespaces()
        
        deployment_list = []
        for deployment in deployments.items:
            deployment_info = {
                'name': deployment.metadata.name,
                'namespace': deployment.metadata.namespace,
                'replicas': deployment.spec.replicas,
                'ready_replicas': deployment.status.ready_replicas or 0,
                'available_replicas': deployment.status.available_replicas or 0,
                'creation_timestamp': deployment.metadata.creation_timestamp.isoformat() if deployment.metadata.creation_timestamp else None,
                'labels': deployment.metadata.labels or {},
                'annotations': deployment.metadata.annotations or {}
            }
            deployment_list.append(deployment_info)
        
        logger.info(f"Successfully listed {len(deployment_list)} deployments")
        
        return jsonify({
            'status': 'success',
            'count': len(deployment_list),
            'deployments': deployment_list
        }), 200
        
    except ApiException as e:
        logger.error(f"Kubernetes API error: {str(e)}")
        return jsonify({
            'status': 'error',
            'message': f'Failed to list deployments: {str(e)}'
        }), e.status
        
    except Exception as e:
        logger.error(f"Unexpected error: {str(e)}")
        return jsonify({
            'status': 'error',
            'message': f'Unexpected error: {str(e)}'
        }), 500

@app.route('/unhealthy-pods', methods=['GET'])
@require_api_key
def list_deployments_with_unhealthy_pods():
    """List deployments that have pods not in running state"""
    try:
        apps_v1 = get_k8s_client()
        core_v1 = client.CoreV1Api()
        
        # Get all deployments across all namespaces
        deployments = apps_v1.list_deployment_for_all_namespaces()
        
        unhealthy_deployments = []
        
        for deployment in deployments.items:
            namespace = deployment.metadata.namespace
            deployment_name = deployment.metadata.name
            
            # Get pods for this deployment
            try:
                pods = core_v1.list_namespaced_pod(
                    namespace=namespace,
                    label_selector=f"app={deployment_name}"
                )
                
                # Check if any pods are not running
                non_running_pods = []
                for pod in pods.items:
                    if pod.status.phase != "Running":
                        non_running_pods.append({
                            'name': pod.metadata.name,
                            'phase': pod.status.phase,
                            'reason': pod.status.reason or "Unknown",
                            'message': pod.status.message or "No message",
                            'restart_count': sum(container.restart_count for container in pod.status.container_statuses or [])
                        })
                
                # If there are non-running pods, add this deployment to the list
                if non_running_pods:
                    unhealthy_deployments.append({
                        'deployment_name': deployment_name,
                        'namespace': namespace,
                        'replicas': deployment.spec.replicas,
                        'ready_replicas': deployment.status.ready_replicas or 0,
                        'available_replicas': deployment.status.available_replicas or 0,
                        'non_running_pods': non_running_pods,
                        'total_pods': len(pods.items),
                        'non_running_count': len(non_running_pods)
                    })
                    
            except ApiException as e:
                logger.warning(f"Could not fetch pods for deployment {deployment_name} in namespace {namespace}: {str(e)}")
                continue
        
        logger.info(f"Found {len(unhealthy_deployments)} deployments with unhealthy pods")
        
        return jsonify({
            'status': 'success',
            'count': len(unhealthy_deployments),
            'deployments_with_unhealthy_pods': unhealthy_deployments
        }), 200
        
    except ApiException as e:
        logger.error(f"Kubernetes API error: {str(e)}")
        return jsonify({
            'status': 'error',
            'message': f'Failed to list deployments with unhealthy pods: {str(e)}'
        }), e.status
        
    except Exception as e:
        logger.error(f"Unexpected error: {str(e)}")
        return jsonify({
            'status': 'error',
            'message': f'Unexpected error: {str(e)}'
        }), 500

@app.route('/health', methods=['GET'])
def health_check():
    """Health check endpoint"""
    return jsonify({
        'status': 'healthy',
        'message': 'Kubernetes Controller is running'
    }), 200

@app.route('/', methods=['GET'])
def root():
    """Root endpoint with API information"""
    return jsonify({
        'message': 'Kubernetes Deployment Controller API',
        'endpoints': {
            'POST /restart/<namespace>/<deployment_name>': 'Restart a deployment (requires X-API-Key header)',
            'GET /list': 'List all deployments (requires X-API-Key header)',
            'GET /unhealthy-pods': 'List deployments with non-running pods (requires X-API-Key header)',
            'GET /health': 'Health check'
        }
    }), 200

if __name__ == '__main__':
    # Validate required environment variables
    if not os.getenv('APISERVER') or not os.getenv('TOKEN'):
        logger.error("APISERVER and TOKEN environment variables are required")
        exit(1)
    
    app.run(host='0.0.0.0', port=5000, debug=False)


