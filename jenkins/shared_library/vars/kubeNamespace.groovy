/**
 * kubeNamespace — Shared library step for Kubernetes namespace provisioning
 * Creates isolated namespace with RBAC, NetworkPolicy, and ResourceQuotas.
 *
 * Usage:
 *   kubeNamespace(project: 'my-service', team: 'backend', env: 'dev')
 */
def call(Map config = [:]) {
    def project     = config.get('project')
    def team        = config.get('team')
    def environment = config.get('env', 'dev')
    def kubeContext = config.get('kubeContext', "govt-platform-${environment}")

    if (!project || !team) {
        error("kubeNamespace requires 'project' and 'team' parameters")
    }

    echo "=== Kubernetes Namespace Provision: ${project}-${environment} for team ${team} ==="

    stage("Generate Namespace Manifests [${project}/${environment}]") {
        sh """
            python3 kubernetes/namespace_provisioner.py \
                --project ${project} \
                --team ${team} \
                --environment ${environment} \
                --output namespace-bundle.yaml
        """
        archiveArtifacts artifacts: 'namespace-bundle.yaml'
    }

    stage("Apply Namespace [${project}/${environment}]") {
        withKubeConfig(credentialsId: "kubeconfig-${environment}", contextName: kubeContext) {
            sh "kubectl apply -f namespace-bundle.yaml --dry-run=server"
            sh "kubectl apply -f namespace-bundle.yaml"
        }
    }

    stage("Verify Namespace [${project}/${environment}]") {
        withKubeConfig(credentialsId: "kubeconfig-${environment}", contextName: kubeContext) {
            sh "kubectl get namespace ${project}-${environment} -o json | python3 -c \"import sys,json; ns=json.load(sys.stdin); assert ns['status']['phase']=='Active'\""
            sh "kubectl get resourcequota -n ${project}-${environment}"
            sh "kubectl get networkpolicy -n ${project}-${environment}"
            sh "kubectl get role,rolebinding -n ${project}-${environment}"
        }
        echo "Namespace ${project}-${environment} successfully provisioned and verified"
    }
}
