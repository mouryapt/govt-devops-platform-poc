output "eks_cluster_role_arn" { value = aws_iam_role.eks_cluster.arn }
output "eks_nodes_role_arn" { value = aws_iam_role.eks_nodes.arn }
output "platform_irsa_role_arn" { value = aws_iam_role.platform_irsa.arn }
