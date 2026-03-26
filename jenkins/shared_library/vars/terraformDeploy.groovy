/**
 * terraformDeploy — Shared library step for Terraform plan/approve/apply
 * Enforces change approval gate before apply in non-dev environments.
 *
 * Usage:
 *   terraformDeploy(module: 'vpc', env: 'staging', autoApprove: false)
 */
def call(Map config = [:]) {
    def module      = config.get('module', '.')
    def environment = config.get('env', 'dev')
    def autoApprove = config.get('autoApprove', environment == 'dev')
    def workDir     = config.get('workDir', "terraform/${module}")
    def project     = config.get('project', env.PROJECT ?: 'govt-platform')
    def extraVars   = config.get('vars', [:])

    def varFlags = extraVars.collect { k, v -> "-var '${k}=${v}'" }.join(' ')

    echo "=== Terraform Deploy: ${module} / ${environment} ==="

    stage("Terraform Init [${module}]") {
        dir(workDir) {
            sh """
                terraform init \
                    -backend-config="key=${project}/${environment}/${module}/terraform.tfstate" \
                    -no-color
            """
        }
    }

    stage("Terraform Validate [${module}]") {
        dir(workDir) {
            sh "terraform validate -no-color"
        }
    }

    stage("Terraform Plan [${module}]") {
        dir(workDir) {
            sh """
                terraform plan \
                    -var 'environment=${environment}' \
                    -var 'project=${project}' \
                    ${varFlags} \
                    -out=tfplan \
                    -no-color
            """
            sh "terraform show -no-color tfplan > tfplan.txt"
            archiveArtifacts artifacts: 'tfplan.txt'
        }
    }

    if (!autoApprove && environment in ['staging', 'prod']) {
        stage("Approval Gate [${module}/${environment}]") {
            def planSummary = readFile("${workDir}/tfplan.txt")
            input(
                message: "Approve Terraform apply for ${module} in ${environment}?\n\nPlan summary:\n${planSummary.take(2000)}",
                ok: "Apply"
            )
        }
    }

    stage("Terraform Apply [${module}]") {
        dir(workDir) {
            sh "terraform apply -no-color -auto-approve tfplan"
        }
    }
}
