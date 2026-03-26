/**
 * puppetCheck — Shared library step for Puppet compliance validation
 * Runs puppet agent --noop to detect drift and enforces compliance.
 *
 * Usage:
 *   puppetCheck(node: 'web-01.internal', enforceOnDrift: true)
 */
def call(Map config = [:]) {
    def targetNode      = config.get('node')
    def enforceOnDrift  = config.get('enforceOnDrift', false)
    def environment     = config.get('env', 'production')
    def sshCredId       = config.get('sshCredId', 'puppet-ssh-key')

    echo "=== Puppet Compliance Check: ${targetNode ?: 'all nodes'} ==="

    stage('Puppet Noop Check') {
        if (targetNode) {
            withCredentials([sshUserPrivateKey(credentialsId: sshCredId, keyFileVariable: 'SSH_KEY')]) {
                def result = sh(
                    script: """
                        ssh -i \$SSH_KEY -o StrictHostKeyChecking=no ubuntu@${targetNode} \
                        'sudo /opt/puppetlabs/bin/puppet agent --test --noop --environment ${environment} 2>&1'
                    """,
                    returnStdout: true
                )
                def hasDrift = result.contains('Would have triggered') || result.contains('changed')
                if (hasDrift) {
                    echo "DRIFT DETECTED on ${targetNode}"
                    if (enforceOnDrift) {
                        sh """
                            ssh -i \$SSH_KEY -o StrictHostKeyChecking=no ubuntu@${targetNode} \
                            'sudo /opt/puppetlabs/bin/puppet agent --test --environment ${environment}'
                        """
                    } else {
                        unstable("Configuration drift detected on ${targetNode} — manual review required")
                    }
                } else {
                    echo "No drift detected on ${targetNode} — baseline enforced"
                }
            }
        } else {
            echo "No node specified — skipping SSH check (used in integration tests)"
        }
    }
}
