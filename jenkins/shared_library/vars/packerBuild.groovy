/**
 * packerBuild — Shared library step for Packer golden AMI builds
 * Validates template, builds AMI, and runs post-build validation.
 *
 * Usage:
 *   packerBuild(env: 'prod', template: 'packer/linux_golden_ami.pkr.hcl')
 */
def call(Map config = [:]) {
    def environment   = config.get('env', 'dev')
    def template      = config.get('template', 'packer/linux_golden_ami.pkr.hcl')
    def awsRegion     = config.get('awsRegion', 'eu-west-2')
    def project       = config.get('project', env.PROJECT ?: 'govt-platform')
    def dryRun        = config.get('dryRun', false)

    echo "=== Packer Build: ${project} / ${environment} ==="

    stage('Packer Init') {
        sh "packer init ${template}"
    }

    stage('Packer Validate') {
        sh """
            packer validate \
                -var 'environment=${environment}' \
                -var 'project=${project}' \
                -var 'aws_region=${awsRegion}' \
                ${template}
        """
        echo "Packer template validated successfully"
    }

    if (!dryRun) {
        stage('Packer Build') {
            withCredentials([[$class: 'AmazonWebServicesCredentialsBinding', credentialsId: "aws-${environment}"]]) {
                sh """
                    packer build \
                        -var 'environment=${environment}' \
                        -var 'project=${project}' \
                        -var 'aws_region=${awsRegion}' \
                        -color=false \
                        ${template}
                """
            }
        }

        stage('Validate AMI Manifest') {
            sh "python3 packer/ami_validator.py packer/packer-manifest.json"
            archiveArtifacts artifacts: 'packer/packer-manifest.json', allowEmptyArchive: false

            // Extract AMI ID for downstream use
            def manifest = readJSON file: 'packer/packer-manifest.json'
            def amiId = manifest.builds[0].artifact_id.split(':')[1]
            echo "Golden AMI ID: ${amiId}"
            env.GOLDEN_AMI_ID = amiId
        }
    } else {
        echo "Dry run mode — skipping actual AMI build"
    }
}
